"""Planner strategies behind one interface.

A strategy has `name` and `plan(state, day, slots)` returning
[(deployment_id, ecosystem, package, version_text)]. The reference strategy is
the fallback of every other strategy (and is selected by PLANNER_STRATEGY=reference); other strategies live in their own modules and
are registered here. Nothing in a strategy may depend on the clock or on
unseeded randomness.
"""
from .net import NetStrategy
from .reference import ReferenceStrategy
from .setrank import set_phase

REFERENCE = ReferenceStrategy()

NET = NetStrategy()

SETRANK = NetStrategy("setrank", sets=set_phase)

_REGISTRY = {REFERENCE.name: REFERENCE, NET.name: NET, SETRANK.name: SETRANK}


def get_strategy(name):
    return _REGISTRY.get(name, REFERENCE)
