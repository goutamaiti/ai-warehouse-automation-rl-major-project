"""Dijkstra, the third classical planner: same routes, same search order as BFS."""

from __future__ import annotations

import numpy as np
import pytest

from baselines.astar import astar
from baselines.bfs import bfs
from baselines.controller import PLANNERS, PlannerPolicy
from baselines.dijkstra import dijkstra


def random_grid(seed: int, size: int = 15, density: float = 0.25) -> np.ndarray:
    rng = np.random.default_rng(seed)
    grid = rng.random((size, size)) < density
    grid[0, 0] = grid[-1, -1] = False
    return grid


@pytest.mark.parametrize("seed", range(40))
def test_dijkstra_finds_routes_as_short_as_astar_and_bfs(seed):
    grid = random_grid(seed)
    start, goal = (0, 0), (14, 14)
    found = {name: plan(grid, start, goal) for name, plan in (("a", astar), ("b", bfs), ("d", dijkstra))}
    assert found["d"].found == found["a"].found == found["b"].found
    assert found["d"].length == found["a"].length == found["b"].length
    if found["d"].found:
        path = found["d"].path
        assert path[0] == start and path[-1] == goal
        assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(path, path[1:]))
        assert not any(grid[cell] for cell in path)
        # A* is guided towards the goal, so it never needs to expand more.
        assert found["a"].nodes_expanded <= found["d"].nodes_expanded


def test_dijkstra_refuses_a_blocked_goal_and_handles_a_start_on_the_goal():
    grid = np.zeros((5, 5), dtype=bool)
    grid[4, 4] = True
    assert not dijkstra(grid, (0, 0), (4, 4)).found
    assert dijkstra(grid, (2, 2), (2, 2)).path == ((2, 2),)


def test_dijkstra_is_offered_as_a_controller():
    assert PLANNERS["dijkstra"] is dijkstra
    assert PlannerPolicy(planner="dijkstra").name == "dijkstra"
