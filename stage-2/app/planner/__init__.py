"""Planner strategies behind one interface.

A strategy has `name` and `plan(state, day, slots)` returning
[(deployment_id, ecosystem, package, version_text)]. The reference strategy is
the fallback (net_new is the default, see config); other strategies live in their own modules and
are registered here. Nothing in a strategy may depend on the clock or on
unseeded randomness.
"""
from .net_new import NetNewStrategy
from .reference import ReferenceStrategy

REFERENCE = ReferenceStrategy()
NET_NEW = NetNewStrategy()

_REGISTRY = {REFERENCE.name: REFERENCE, NET_NEW.name: NET_NEW}


def get_strategy(name):
    return _REGISTRY.get(name, REFERENCE)
