"""The ways of driving a robot to its goal: learned, dynamic window and A*."""

from .astar import AStarDriver
from .classical import ClassicalDriver
from .learned import LearnedDriver

DRIVERS = {"learned": LearnedDriver, "classical": ClassicalDriver, "astar": AStarDriver}
