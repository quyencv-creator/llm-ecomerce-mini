from app.tools import actions, external, inventory, orders, policy, sql_query
from app.tools.base import Registry


def default_registry() -> Registry:
    return Registry([*orders.TOOLS, *inventory.TOOLS, *policy.TOOLS, *sql_query.TOOLS, *external.TOOLS, *actions.TOOLS])
