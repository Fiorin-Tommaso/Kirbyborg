"""Asynchronous serial link with COBS/CRC framing, ACK/retry, and Mega state restore."""
from __future__ import annotations

import asyncio
import inspect
import secrets
import struct
import time
import zlib
from collections import deque
from typing import Protocol, Callable

from .diagnostics import MegaCommandError
from .codec import Frame, FrameParser, encode_frame
from .protocol_gen import (
    ACK_TIMEOUT_S, HEARTBEAT_INTERVAL_S, HEARTBEAT_TIMEOUT_S,
    MAX_PAYLOAD_SIZE, MAX_RETRIES, MessageType,
)


class AsyncTransport(Protocol):
    async def read(self) -> bytes: ...
    async def write(self, data: bytes) -> None: ...
    async def close(self) -> None: ...


class PySerialTransport:
    def __init__(self, port: str, baudrate: int):
        import serial
        self._serial = serial.Serial(port=port, baudrate=baudrate, timeout=0.05, write_timeout=1)

    async def read(self) -> bytes:
        return await asyncio.to_thread(self._serial.read, 256)

    async def write(self, data: bytes) -> None:
        count = await asyncio.to_thread(self._serial.write, data)
        if count != len(data):
            raise OSError("Incomplete serial write")

    async def close(self) -> None:
        await asyncio.to_thread(self._serial.close)


class LinkLostError(ConnectionError):
    pass


class SerialLink:
    def __init__(self, transport: AsyncTransport):
        self.transport = transport
        self.parser = FrameParser()
        self.connected = True
        self.last_received = time.monotonic()
        self._sequence = 0
        self._pending_acks: dict[int, asyncio.Future] = {}
        self._pending_done: dict[int, asyncio.Future] = {}
        self._callbacks: dict[MessageType | None, list[Callable]] = {}
        self._tasks: list[asyncio.Task] = []
        self._write_lock = asyncio.Lock()
        self._command_lock = asyncio.Lock()
        self._closed = False
        self._ready = asyncio.Event()
        self._recent_frames = deque(maxlen=64)

    def on(self, message_type: MessageType | None, callback: Callable) -> None:
        self._callbacks.setdefault(message_type, []).append(callback)

    async def start(self) -> None:
        self._tasks = [asyncio.create_task(self._reader_loop()), asyncio.create_task(self._heartbeat_loop())]

    async def close(self) -> None:
        self._closed = True
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._invalidate("Link closed")
        await self.transport.close()

    async def send(self, message_type: MessageType, payload: bytes = b"", sequence: int | None = None) -> int:
        if sequence is None:
            sequence = self._next_sequence()
        async with self._write_lock:
            await self.transport.write(encode_frame(Frame(message_type, sequence, payload)))
        return sequence

    async def command(self, message_type: MessageType, payload: bytes = b"") -> int:
        async with self._command_lock:
            sequence = self._next_sequence()
            loop = asyncio.get_running_loop()
            ack = loop.create_future()
            self._pending_acks[sequence] = ack
            self._pending_done[sequence] = loop.create_future()
            try:
                for attempt in range(MAX_RETRIES + 1):
                    await self.send(message_type, payload, sequence)
                    try:
                        await asyncio.wait_for(asyncio.shield(ack), ACK_TIMEOUT_S)
                        return sequence
                    except asyncio.TimeoutError:
                        if attempt == MAX_RETRIES:
                            raise LinkLostError(f"ACK timeout for {message_type.name}")
                raise LinkLostError("Retry exhausted")
            except BaseException:
                done = self._pending_done.pop(sequence, None)
                if done and done.done() and not done.cancelled():
                    done.exception()
                raise
            finally:
                self._pending_acks.pop(sequence, None)

    async def wait_done(self, sequence: int, timeout: float = 30.0) -> Frame:
        future = self._pending_done.get(sequence)
        if future is None:
            raise RuntimeError("Unknown command sequence")
        try:
            frame = await asyncio.wait_for(future, timeout)
            if frame.message_type == MessageType.CMD_FAIL:
                raise MegaCommandError(frame.payload)
            return frame
        finally:
            self._pending_done.pop(sequence, None)

    async def execute(self, kind: MessageType, payload: bytes = b"", timeout: float = 30) -> Frame:
        try:
            return await self.wait_done(await self.command(kind, payload), timeout)
        except MegaCommandError as error:
            raise MegaCommandError(error.payload, kind.name) from None

    async def restore(self, snapshot: bytes) -> None:
        checksum = zlib.crc32(snapshot) & 0xFFFFFFFF
        self._ready.clear()
        session = secrets.randbits(32)
        await self.execute(MessageType.RESTORE_BEGIN, struct.pack("<III", session, len(snapshot), checksum))
        chunk_size = MAX_PAYLOAD_SIZE - 8
        for offset in range(0, len(snapshot), chunk_size):
            chunk = struct.pack("<II", session, offset) + snapshot[offset:offset + chunk_size]
            await self.execute(MessageType.RESTORE_CHUNK, chunk)
        await self.execute(MessageType.RESTORE_END, struct.pack("<II", session, checksum))
        await asyncio.wait_for(self._ready.wait(), 3)

    def _next_sequence(self) -> int:
        for _ in range(255):
            self._sequence = self._sequence % 255 + 1
            if self._sequence not in self._pending_done and self._sequence not in self._pending_acks:
                return self._sequence
        raise LinkLostError("Command sequence space exhausted")

    def _invalidate(self, reason: str) -> None:
        for future in list(self._pending_acks.values()) + list(self._pending_done.values()):
            if not future.done():
                future.set_exception(LinkLostError(reason))
                future.exception()

    async def _dispatch(self, frame: Frame) -> None:
        fingerprint = (frame.message_type, frame.sequence, frame.payload)
        if frame.flags & 1:
            await self.send(MessageType.ACK, bytes([frame.sequence]))
            if fingerprint in self._recent_frames:
                return
        if frame.message_type == MessageType.BOOT:
            self._recent_frames.clear()
        self._recent_frames.append(fingerprint)
        if frame.message_type == MessageType.BOOT:
            self._ready.clear()
            self._invalidate("Mega rebooted during command")
        if frame.message_type == MessageType.READY:
            self._ready.set()
        if frame.message_type == MessageType.ACK and frame.payload:
            future = self._pending_acks.get(frame.payload[0])
            if future and not future.done():
                future.set_result(frame)
        if frame.message_type in (MessageType.CMD_DONE, MessageType.CMD_FAIL) and frame.payload:
            future = self._pending_done.get(frame.payload[0])
            if future and not future.done():
                future.set_result(frame)
        for callback in self._callbacks.get(frame.message_type, []) + self._callbacks.get(None, []):
            result = callback(frame)
            if inspect.isawaitable(result):
                await result

    async def _reader_loop(self) -> None:
        while not self._closed:
            try:
                data = await self.transport.read()
                if not data:
                    await asyncio.sleep(0.001)
                    continue
                frames = self.parser.feed(data)
                if frames:
                    self.last_received = time.monotonic()
                    self.connected = True
                for frame in frames:
                    await self._dispatch(frame)
            except OSError:
                self.connected = False
                self._invalidate("Serial transport failed")
                await asyncio.sleep(0.05)

    async def _heartbeat_loop(self) -> None:
        while not self._closed:
            await asyncio.sleep(HEARTBEAT_INTERVAL_S)
            if time.monotonic() - self.last_received > HEARTBEAT_TIMEOUT_S:
                self.connected = False
                self._invalidate("Heartbeat lost")
            try:
                await self.send(MessageType.HEARTBEAT)
            except OSError:
                self.connected = False
