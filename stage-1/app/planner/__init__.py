"""Planner strategies behind one interface.

A strategy has `name` and `plan(state, day, slots)` returning
[(deployment_id, package, version_text)]. The reference strategy is the
default and the fallback; other strategies live in their own modules and are
registered here. Nothing in a strategy may depend on the clock or on
unseeded randomness.
"""
from .net_new import NetNewStrategy
from .reference import ReferenceStrategy

REFERENCE = ReferenceStrategy()

_REGISTRY = {REFERENCE.name: REFERENCE, NetNewStrategy.name: NetNewStrategy()}


def get_strategy(name):
    return _REGISTRY.get(name, REFERENCE)
