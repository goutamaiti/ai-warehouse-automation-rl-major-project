"""Dijkstra's shortest-path planning: the third classical baseline.

Dijkstra expands cells in order of the cost spent to reach them. A* does the same
but adds a guess of the cost still to go, and BFS ignores cost entirely and
expands in rings. On this grid every move costs one, so all three return paths
of exactly the same length, and Dijkstra expands cells in the same order as BFS.
It is kept as a baseline because the project plan names it, and because measuring
that equality is the evidence that the comparison with PPO does not depend on
which shortest-path planner is chosen.
"""

from __future__ import annotations

import heapq

import numpy as np

from simulation.navigation import DIRECTIONS, Position, in_bounds

from .astar import PlanResult, _reconstruct

#: Every move costs the same on this grid. Kept explicit so a weighted floor
#: would only need this changed to a lookup.
MOVE_COST = 1


def dijkstra(blocked: np.ndarray, start: Position, goal: Position) -> PlanResult:
    """Plan a shortest path with Dijkstra's algorithm."""
    if not in_bounds(start, blocked.shape) or not in_bounds(goal, blocked.shape):
        raise ValueError("start and goal must lie inside the grid")
    if blocked[goal]:
        return PlanResult(path=(), nodes_expanded=0, found=False)
    if start == goal:
        return PlanResult(path=(start,), nodes_expanded=0, found=True)

    counter = 0  # tie-breaker keeping the heap comparison total and stable
    frontier: list[tuple[int, int, Position]] = [(0, counter, start)]
    cost: dict[Position, int] = {start: 0}
    came_from: dict[Position, Position] = {}
    done: set[Position] = set()
    nodes_expanded = 0

    while frontier:
        spent, _, current = heapq.heappop(frontier)
        if current in done:
            continue
        done.add(current)
        nodes_expanded += 1
        if current == goal:
            return PlanResult(
                path=_reconstruct(came_from, current),
                nodes_expanded=nodes_expanded,
                found=True,
            )
        for d_row, d_col in DIRECTIONS:
            neighbour = (current[0] + d_row, current[1] + d_col)
            if not in_bounds(neighbour, blocked.shape) or blocked[neighbour]:
                continue
            reached = spent + MOVE_COST
            if reached < cost.get(neighbour, reached + 1):
                cost[neighbour] = reached
                came_from[neighbour] = current
                counter += 1
                heapq.heappush(frontier, (reached, counter, neighbour))

    return PlanResult(path=(), nodes_expanded=nodes_expanded, found=False)
