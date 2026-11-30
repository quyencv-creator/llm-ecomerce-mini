from app.tools import inventory, orders, policy
from app.tools.base import Registry


def default_registry() -> Registry:
    return Registry([*orders.TOOLS, *inventory.TOOLS, *policy.TOOLS])
