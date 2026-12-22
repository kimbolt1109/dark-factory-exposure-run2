"""Planner strategies behind one interface.

A strategy has `name` and `plan(state, day, slots)` returning
[(deployment_id, ecosystem, package, version_text)]. The reference strategy is
the fallback of every other strategy (and is selected by PLANNER_STRATEGY=reference); the default is set in config.py; other strategies live in their own modules and
are registered here. Nothing in a strategy may depend on the clock or on
unseeded randomness.
"""
from .net import NetStrategy
from .reference import ReferenceStrategy

REFERENCE = ReferenceStrategy()

NET = NetStrategy()

_REGISTRY = {REFERENCE.name: REFERENCE, NET.name: NET}


def get_strategy(name):
    return _REGISTRY.get(name, REFERENCE)
