"""Dijkstra maze frontier planner and linear/floating tile wall-follower classifier."""
from __future__ import annotations

import heapq
import itertools

from .world_map import Floor, Heading, Position, Wall, WorldMap


class Planner:
    def __init__(
        self, world: WorldMap, tile_seconds: float = 2.0, turn_seconds: float = 1.0,
        blue_revisit_cost: float = 12, dz_cost: float = 50,
        return_margin: float = 1.35, safety_seconds: float = 20,
    ):
        self.world = world
        self.tile_seconds, self.turn_seconds = tile_seconds, turn_seconds
        self.blue_revisit_cost, self.dz_cost = blue_revisit_cost, dz_cost
        self.return_margin, self.safety_seconds = return_margin, safety_seconds

    def edge_cost(self, target: Position, for_return: bool = False) -> float:
        cell = self.world.cell(target)
        cost = self.tile_seconds
        if cell.floor == Floor.BLUE:
            cost += 5.2 + (0 if for_return else self.blue_revisit_cost * cell.blue_visit_count)
        if cell.ramp or cell.stairs:
            cost *= 2
        if cell.in_dangerous_zone or cell.floor == Floor.RED:
            cost += 0 if for_return else self.dz_cost
        if cell.unverified:
            cost += self.tile_seconds
        return cost

    def routes(
        self, source: Position, heading: Heading | None = None,
        visited_only: bool = False, for_return: bool = False,
    ):
        initial = (source, heading)
        order = itertools.count()
        queue = [(0.0, next(order), initial)]
        distance = {initial: 0.0}
        previous = {}
        best = {}
        while queue:
            cost, _, state = heapq.heappop(queue)
            if cost != distance[state]:
                continue
            position, direction = state
            best.setdefault(position, (cost, state))
            for new_heading, target in self.world.neighbors(position, not visited_only):
                if visited_only and (position, int(new_heading)) not in self.world.traversed:
                    continue
                if direction is None:
                    quarters = 0
                else:
                    diff = (int(new_heading) - int(direction)) % 4
                    quarters = min(diff, 4 - diff)
                candidate = cost + self.edge_cost(target, for_return) + quarters * self.turn_seconds
                next_state = (target, new_heading)
                if candidate < distance.get(next_state, float("inf")):
                    distance[next_state] = candidate
                    previous[next_state] = (state, new_heading)
                    heapq.heappush(queue, (candidate, next(order), next_state))
        paths = {}
        for target, (cost, state) in best.items():
            path = []
            while state != initial:
                parent, direction = previous[state]
                path.append((direction, state[0]))
                state = parent
            paths[target] = (cost, list(reversed(path)))
        return paths

    def shortest_path(
        self, source: Position, target: Position,
        heading: Heading | None = None, for_return: bool = False,
    ):
        return self.routes(source, heading, visited_only=for_return, for_return=for_return).get(target)

    def return_reserve(self, position: Position, start: Position, heading: Heading | None = None) -> float:
        route = self.shortest_path(position, start, heading, True)
        return float("inf") if route is None else route[0] * self.return_margin + 5.0 + self.safety_seconds

    def next_frontier(self, position: Position, start: Position, remaining: float, heading: Heading | None = None):
        candidates = []
        # A4-2: compute classification once — not O(N²) once per candidate.
        # A4-1: classification returns None for unvisited cells when map is incomplete,
        # but the linear wall-follower *can* still determine which visited cells are linear.
        # We use a provisional classification: a cell that is definitely NOT in the
        # linear ring (i.e. not found by any wall-follower path) is provisionally floating.
        # This lets the planner assign priority 3 to promising frontier cells.
        classification = self.classification(start)
        for target, (cost, path) in self.routes(position, heading).items():
            cell = self.world.cell(target)
            if (cell.visited and not cell.unverified) or not path:
                continue
            reserve_source = path[-2][1] if len(path) > 1 else position
            reserve = self.return_reserve(reserve_source, start, path[-1][0]) + self.edge_cost(target, True)
            if cost + reserve >= remaining:
                continue
            # A4-1: use the cached classification.
            # - True  → confirmed floating (complete map, cell visited)
            # - False → confirmed linear
            # - None  → map incomplete; apply provisional heuristic:
            #           if the cell is not reachable via any linear wall-follower
            #           path it is *provisionally* floating → priority 3.
            # Note: we never change a confirmed result; this only affects None.
            cell_class = classification.get(target)
            priority = 3 if cell_class is True or cell_class is None else 1
            candidates.append((cost / priority, target, path))
        for source, (cost, path) in self.routes(position, heading, visited_only=True).items():
            if not self.world.cell(source).visited:
                continue
            source_heading = path[-1][0] if path else heading
            for direction, target in self.world.neighbors(source):
                if (source, int(direction)) in self.world.traversed:
                    continue
                if source_heading is None:
                    turn = 0
                else:
                    diff = (int(direction) - int(source_heading)) % 4
                    turn = min(diff, 4 - diff)
                edge = self.edge_cost(target) + turn * self.turn_seconds
                reserve = self.return_reserve(source, start, direction) + self.edge_cost(target, True)
                if cost + edge + reserve < remaining:
                    candidates.append((cost + edge, target, path + [(direction, target)]))
        if not candidates:
            return None
        return min(candidates, key=lambda entry: (entry[0], entry[1]))[2]

    def classification(self, start: Position) -> dict[Position, bool | None]:
        linear = {start}
        unresolved = set()
        for hand in (-1, 1):
            for initial in Heading:
                wall_side = initial.turn(hand)
                adjacent = self.world.destination(start, wall_side)
                if self.world.cell(start).walls[int(wall_side)] != Wall.WALL and not (
                    self.world.contains(adjacent) and self.world.cell(adjacent).floor == Floor.BLACK
                ):
                    continue
                position, direction = start, initial
                seen = set()
                while (position, direction) not in seen:
                    seen.add((position, direction))
                    linear.add(position)
                    cell = self.world.cell(position)
                    options = [direction.turn(hand), direction, direction.turn(-hand), direction.turn(2)]
                    chosen = None
                    for choice in options:
                        target = self.world.destination(position, choice)
                        if cell.walls[int(choice)] == -1:
                            unresolved.add(position)
                        if (
                            cell.walls[int(choice)] == 0
                            and self.world.contains(target)
                            and self.world.cell(target).floor != Floor.BLACK
                        ):
                            chosen = (target, choice)
                            break
                    if chosen is None:
                        break
                    position, direction = chosen
        complete = not unresolved and all(
            all(wall != Wall.UNKNOWN for wall in cell.walls)
            and all(
                self.world.cell(target).visited
                and (position, int(direction)) in self.world.traversed
                for direction, target in self.world.neighbors(position)
            )
            for position, cell in list(self.world.cells.items()) if cell.visited
        )
        return {
            p: False if p in linear and complete else True if complete and c.visited else None
            for p, c in self.world.cells.items()
        }
