"""Protocol-compatible virtual Arduino Mega simulator, maze generator, and in-memory transport."""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import struct
import time
import zlib

from .codec import Frame, FrameParser, decode_frame, encode_frame
from .protocol_gen import MessageType, PROTOCOL_VERSION
from .world_map import Floor, Heading, Pose, Position, Victim, Wall, WorldMap


class QueueTransport:
    def __init__(self):
        self.incoming = asyncio.Queue()
        self.peer = None
        self.closed = False
        self.fragment_size = 11
        self.drop_next = 0
        self.drop_by_type = {}
        self.corrupt_next = False

    async def read(self) -> bytes:
        if self.closed:
            raise OSError("Transport closed")
        try:
            return await asyncio.wait_for(self.incoming.get(), 0.05)
        except asyncio.TimeoutError:
            return b""

    async def write(self, data: bytes) -> None:
        if self.closed or self.peer.closed:
            raise OSError("Transport closed")
        kind = decode_frame(data).message_type
        if self.drop_by_type.get(kind, 0):
            self.drop_by_type[kind] -= 1
            return
        if self.drop_next:
            self.drop_next -= 1
            return
        if self.corrupt_next and len(data) > 3:
            mutated = bytearray(data)
            mutated[2] ^= 0x10
            data = bytes(mutated)
            self.corrupt_next = False
        for offset in range(0, len(data), self.fragment_size):
            await self.peer.incoming.put(data[offset:offset + self.fragment_size])

    async def close(self) -> None:
        self.closed = True


def transport_pair():
    first, second = QueueTransport(), QueueTransport()
    first.peer, second.peer = second, first
    return first, second


def generate_maze(width: int = 6, height: int = 6, seed: int = 1, levels: int = 1) -> tuple[WorldMap, Pose]:
    rng = random.Random(seed)
    world = WorldMap(width, height, levels)
    start = Position(width // 2, height // 2, 0)
    for z in range(levels):
        for y in range(height):
            for x in range(width):
                cell = world.cell(Position(x, y, z))
                cell.floor = Floor.NORMAL
                cell.walls = [1, 1, 1, 1]
        root = Position(start.x, start.y, z)
        seen = {root}
        stack = [root]
        while stack:
            source = stack[-1]
            options = [
                (h, source.neighbor(h))
                for h in Heading
                if world.contains(source.neighbor(h)) and source.neighbor(h) not in seen
            ]
            if not options:
                stack.pop()
                continue
            heading, target = rng.choice(options)
            world.observe_wall(source, heading, Wall.OPEN)
            seen.add(target)
            stack.append(target)
    leaves = [p for p, c in world.cells.items() if p != start and c.walls.count(0) == 1]
    rng.shuffle(leaves)
    if leaves:
        world.cell(leaves[0]).floor = Floor.BLACK
    suitable = [p for p in world.cells if p != start and world.cell(p).floor == Floor.NORMAL]
    rng.shuffle(suitable)
    for position, floor in zip(suitable[:3], (Floor.SILVER, Floor.BLUE, Floor.RED)):
        world.cell(position).floor = floor
    for i, position in enumerate(suitable[3:8]):
        cell = world.cell(position)
        side = next((h for h in Heading if cell.walls[int(h)] == Wall.WALL), Heading.EAST)
        health = ["harmed", "stable", "unharmed"][i % 3]
        kind = "smiley" if i % 2 else "cognitive"
        cell.victims[str(int(side))] = Victim(kind, health, int(side))
    for z in range(levels - 1):
        connections = []
        for source, cell in list(world.cells.items()):
            if source.z != z or cell.floor == Floor.BLACK:
                continue
            for direction in Heading:
                adjacent = source.neighbor(direction)
                target = Position(adjacent.x, adjacent.y, z + 1)
                if (
                    world.contains(target)
                    and cell.walls[int(direction)] == Wall.WALL
                    and world.cell(target).walls[int(direction.turn(2))] == Wall.WALL
                    and world.cell(target).floor != Floor.BLACK
                ):
                    connections.append((source, direction, target))
        if connections:
            source, direction, target = rng.choice(connections)
            world.connect_levels(source, direction, target)
            for position in (source, target):
                world.cell(position).ramp = True
                world.cell(position).floor = Floor.NORMAL
                world.cell(position).victims.clear()
    return world, Pose(start, Heading.NORTH)


# Telemetry status_flags of a ready Mega: hardware on, motion calibrated, IMU ok, 6 sensors.
STATUS_VIRTUAL_READY = 0x01 | 0x02 | 0x04 | 0x10


class VirtualMega:
    def __init__(
        self, transport, field: WorldMap, pose: Pose,
        time_scale: float = 0.01, seed: int = 1, auto_button: bool = False,
        rear_tof: bool = False,
    ):
        self.transport, self.field = transport, field
        self.pose = Pose.from_dict(pose.to_dict())
        self.checkpoint = pose.position
        self.parser = FrameParser()
        self.time_scale = time_scale
        self.rng = random.Random(seed)
        self.auto_button = auto_button
        # The real robot has no rear ToF: by default the virtual one reports -1 behind.
        self.rear_tof = rear_tof
        self.boot_counter = 1
        self.ready = False
        self.started = False
        self.running = True
        self.kits = 8
        self.visited_black = False
        self.black_avoided = 0
        self.blue_waits = []
        self.actions = []
        self._sequence = 0
        self._last_request = None
        self._last_result = None
        self._stream = bytearray()
        self._expected = (0, 0)
        self.restore_session = None
        self._motion_task = None
        self._tasks = []
        self._last_pi = time.monotonic()
        self.restart_at_chunk = None
        self._chunks = 0
        self.mirror = None
        self.logical_light_seconds = 0
        self._outbox = asyncio.Queue()
        self._event_ack = None
        self._event_sequence = None
        self._delivery_task = None

    async def send(self, kind: MessageType, payload: bytes = b""):
        self._sequence = self._sequence % 255 + 1
        reliable = kind in (
            MessageType.BOOT, MessageType.BUTTON_PRESSED, MessageType.EVENT,
            MessageType.CMD_DONE, MessageType.CMD_FAIL, MessageType.READY,
        )
        encoded = encode_frame(Frame(kind, self._sequence, payload, int(reliable)))
        if reliable:
            await self._outbox.put((self._sequence, encoded))
        else:
            await self.transport.write(encoded)

    async def done(self, sequence: int):
        self._last_result = (MessageType.CMD_DONE, bytes([sequence]))
        await self.send(*self._last_result)

    async def fail(self, sequence: int, reason: int = 1):
        self._last_result = (MessageType.CMD_FAIL, bytes([sequence, reason]))
        await self.send(*self._last_result)

    async def button(self):
        if self.ready:
            self.started = True
        await self.send(MessageType.BUTTON_PRESSED)

    async def reboot(self, heading: Heading | None = None):
        self.boot_counter += 1
        self.ready = self.started = False
        if self._motion_task:
            self._motion_task.cancel()
            await asyncio.gather(self._motion_task, return_exceptions=True)
        self.pose = Pose(self.checkpoint, self.rng.choice(list(Heading)) if heading is None else heading)
        self._stream.clear()
        self.restore_session = None
        self._last_request = self._last_result = None
        if self._delivery_task:
            await self._outbox.put((0, b""))
            self._delivery_task.cancel()
            await asyncio.gather(self._delivery_task, return_exceptions=True)
        self._outbox = asyncio.Queue()
        self._delivery_task = asyncio.create_task(self._delivery_loop())
        self._tasks.append(self._delivery_task)
        await self.send(MessageType.BOOT, struct.pack("<BHI", 8, PROTOCOL_VERSION, self.boot_counter))

    async def run(self):
        await self.send(MessageType.BOOT, struct.pack("<BHI", 1, PROTOCOL_VERSION, self.boot_counter))
        self._delivery_task = asyncio.create_task(self._delivery_loop())
        self._tasks = [asyncio.create_task(self._telemetry_loop()), self._delivery_task]
        try:
            while self.running:
                for frame in self.parser.feed(await self.transport.read()):
                    await self._handle(frame)
        finally:
            for task in self._tasks:
                task.cancel()
            if self._motion_task:
                self._motion_task.cancel()
            tasks = [*self._tasks, *([self._motion_task] if self._motion_task else [])]
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _handle_restore(self, frame: Frame) -> bool:
        """Handle RESTORE_BEGIN, RESTORE_CHUNK, and RESTORE_END frames."""
        kind = frame.message_type
        if kind == MessageType.RESTORE_BEGIN:
            self.started = self.ready = False
            if len(frame.payload) != 12:
                await self.fail(frame.sequence)
                return True
            self.restore_session, size, crc = struct.unpack("<III", frame.payload)
            self._expected = (size, crc)
            self._stream.clear()
            self._chunks = 0
            await self.done(frame.sequence)
            return True
        if kind == MessageType.RESTORE_CHUNK:
            self._chunks += 1
            if self.restart_at_chunk == self._chunks:
                self.restart_at_chunk = None
                await self.reboot()
                return True
            bad_chunk = (
                len(frame.payload) < 8
                or struct.unpack("<I", frame.payload[:4])[0] != self.restore_session
                or struct.unpack("<I", frame.payload[4:8])[0] != len(self._stream)
            )
            if bad_chunk:
                await self.fail(frame.sequence)
                return True
            self._stream.extend(frame.payload[8:])
            if len(self._stream) > self._expected[0]:
                await self.fail(frame.sequence)
                return True
            await self.done(frame.sequence)
            return True
        if kind != MessageType.RESTORE_END:
            return False
        checksum = zlib.crc32(self._stream) & 0xFFFFFFFF
        invalid_end = (
            len(frame.payload) != 8
            or struct.unpack("<I", frame.payload[:4])[0] != self.restore_session
            or len(self._stream) != self._expected[0]
            or checksum != self._expected[1]
            or checksum != struct.unpack("<I", frame.payload[4:])[0]
            or len(self._stream) < 20
        )
        if invalid_end:
            await self.fail(frame.sequence, 8)
            return True
        magic, w, h, levels, _, x, y, z, kits, bitmap_size = struct.unpack("<4sHHBBhhhHH", self._stream[:20])
        if magic != b"RSM1" or bitmap_size != (w * h * levels + 3) // 4 or bitmap_size > 512:
            await self.fail(frame.sequence, 8)
            return True
        self.mirror = bytes(self._stream[20:20 + bitmap_size])
        self.kits = min(self.kits, kits)
        self.restored_state = json.loads(self._stream[20 + bitmap_size:])
        self.pose.position = Position(x, y, z)
        self.ready = True
        await self.done(frame.sequence)
        await self.send(MessageType.READY)
        if self.auto_button:
            async def press_later():
                await asyncio.sleep(0.12)
                await self.button()
            self._tasks.append(asyncio.create_task(press_later()))
        return True

    async def _handle(self, frame: Frame):
        kind = frame.message_type
        self._last_pi = time.monotonic()
        if kind in (MessageType.PING, MessageType.HEARTBEAT):
            await self.send(MessageType.HEARTBEAT_ACK)
            return
        if kind == MessageType.ACK:
            if frame.payload == bytes([self._event_sequence or 0]) and self._event_ack:
                self._event_ack.set()
            return
        fingerprint = (frame.sequence, kind, frame.payload)
        await self.send(MessageType.ACK, bytes([frame.sequence]))
        if fingerprint == self._last_request:
            if self._last_result:
                await self.send(*self._last_result)
            return
        self._last_request = fingerprint
        self._last_result = None
        if kind == MessageType.STOP:
            if self._motion_task:
                self._motion_task.cancel()
            await self.done(frame.sequence)
        elif await self._handle_restore(frame):
            return
        elif kind == MessageType.CONFIG_SET:
            if len(frame.payload) != 2 or frame.payload[0] != 0 or frame.payload[1] > 3:
                await self.fail(frame.sequence)
            else:
                await self.done(frame.sequence)
        elif kind == MessageType.CALIBRATE:
            if self.started:
                await self.fail(frame.sequence, 9)
            else:
                await self.done(frame.sequence)
        elif kind in (MessageType.MOVE_TILE, MessageType.TURN, MessageType.LED, MessageType.DEPLOY_KIT):
            if not self.started or not self.ready or (self._motion_task and not self._motion_task.done()):
                await self.fail(frame.sequence)
                return
            self._motion_task = asyncio.create_task(self._perform(frame))
        else:
            await self.fail(frame.sequence, 7)

    async def _perform(self, frame: Frame):
        kind, payload = frame.message_type, frame.payload
        self.actions.append(kind.name)
        if kind == MessageType.MOVE_TILE:
            if len(payload) != 7 or payload[0] != 1:
                await self.fail(frame.sequence, 7)
                return
            heading = self.pose.heading
            target = self.field.destination(self.pose.position, heading)
            if self.field.cell(self.pose.position).walls[int(heading)] != Wall.OPEN or not self.field.contains(target):
                await self.fail(frame.sequence)
                return
            if self.field.cell(target).floor == Floor.BLACK:
                self.black_avoided += 1
                await self.send(MessageType.EVENT, bytes([6, 0]))
                await self.fail(frame.sequence, 10)
                return
            old = self.pose.position
            await asyncio.sleep(self.time_scale)
            self.pose.position = target
            cell = self.field.cell(target)
            if cell.floor == Floor.SILVER:
                self.checkpoint = target
            if target.z != old.z:
                await self.send(MessageType.EVENT, bytes([2 if target.z > old.z else 3, 1]))
            if cell.speedbump:
                await self.send(MessageType.EVENT, bytes([5, 0]))
            if cell.stairs:
                await self.send(MessageType.EVENT, bytes([4, 0]))
            await self.send(MessageType.EVENT, bytes([1, int(cell.floor)]))
            if cell.floor == Floor.BLUE:
                self.blue_waits.append(5.2)
                await asyncio.sleep(5.2 * self.time_scale)
                await self.send(MessageType.EVENT, bytes([7, 0]))
        elif kind == MessageType.TURN:
            if len(payload) != 2 or struct.unpack("<h", payload)[0] not in (-180, -90, 90, 180):
                await self.fail(frame.sequence, 7)
                return
            self.pose.heading = self.pose.heading.turn(struct.unpack("<h", payload)[0] // 90)
            await asyncio.sleep(self.time_scale * 0.5)
        elif kind == MessageType.LED:
            if len(payload) != 1 or payload[0] > 2:
                await self.fail(frame.sequence, 7)
                return
            if payload[0]:
                self.logical_light_seconds += 5
                await asyncio.sleep(5 * self.time_scale)
        elif kind == MessageType.DEPLOY_KIT:
            if len(payload) != 2 or payload[0] == 0 or payload[0] > self.kits:
                await self.fail(frame.sequence, 7)
                return
            for _ in range(payload[0]):
                await asyncio.sleep(self.time_scale)
                self.kits -= 1
                await self.send(MessageType.EVENT, bytes([9, 1]))
        await self.done(frame.sequence)

    async def _delivery_loop(self):
        generation = self.boot_counter
        queue = self._outbox
        while self.running and generation == self.boot_counter:
            sequence, encoded = await queue.get()
            if generation != self.boot_counter:
                queue.task_done()
                return
            self._event_sequence = sequence
            self._event_ack = asyncio.Event()
            for _ in range(5):
                if generation != self.boot_counter:
                    break
                await self.transport.write(encoded)
                try:
                    await asyncio.wait_for(self._event_ack.wait(), 0.25)
                    break
                except asyncio.TimeoutError:
                    continue
            else:
                self.started = False
                if self._motion_task:
                    self._motion_task.cancel()
            queue.task_done()

    async def _telemetry_loop(self):
        while self.running:
            cell = self.field.cell(self.pose.position)
            distances = []
            for relative in range(4):
                direction = self.pose.heading.turn(relative)
                wall = cell.walls[int(direction)]
                if relative == 2 and not self.rear_tof:
                    distances.append(-1)
                    continue
                distances.append((110 if wall == Wall.WALL else 500) + self.rng.randint(-3, 3))
            payload = struct.pack("<4hhhhBH", *distances, 0, 0, 0, int(cell.floor), 0)
            stopped_flag = int(not self._motion_task or self._motion_task.done())
            payload += struct.pack(
                # validity 0xFF: IMU, floor and all six mux sensors (bits 2..7) fresh.
                "<BHBBBB", 0xFF, 4096, int(self.pose.heading), int(self.started), stopped_flag,
                STATUS_VIRTUAL_READY,
            )
            payload += struct.pack("<4H", 100, 100, 100, 300)
            await self.send(MessageType.TELEMETRY, payload)
            if time.monotonic() - self._last_pi > 1 and self.started:
                self.started = False
                if self._motion_task:
                    self._motion_task.cancel()
            await asyncio.sleep(0.03)


def main():
    parser = argparse.ArgumentParser(
        description="Protocol-compatible virtual Mega; use rescue simulate for a complete run"
    )
    parser.add_argument("--seed", type=int, default=1)
    arguments = parser.parse_args()
    field, start = generate_maze(seed=arguments.seed)
    summary = {
        "seed": arguments.seed, "start": start.to_dict(),
        "tiles": len(field.cells), "levels": field.levels,
    }
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
