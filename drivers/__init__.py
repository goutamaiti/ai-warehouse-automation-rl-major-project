"""The two ways of driving a robot to its goal: learned and classical."""

from .classical import ClassicalDriver
from .learned import LearnedDriver

DRIVERS = {"learned": LearnedDriver, "classical": ClassicalDriver}
