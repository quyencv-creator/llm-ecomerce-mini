"""Role -> permission map (ARCHITECTURE §7.6). Pure module, no I/O."""

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "cs_agent": frozenset({"order:read", "shipment:read", "policy:read", "refund:propose"}),
    "ops": frozenset({"order:read", "shipment:read", "policy:read", "refund:propose",
                      "inventory:read", "sql:read", "cancel:propose", "cancel:approve"}),
    "finance": frozenset({"order:read", "payment:read", "sql:read", "refund:approve", "pii:read", "policy:read"}),
}
ROLE_PERMISSIONS["admin"] = frozenset().union(*ROLE_PERMISSIONS.values())


def permissions_for(role: str) -> frozenset[str]:
    if role not in ROLE_PERMISSIONS:
        raise KeyError(role)
    return ROLE_PERMISSIONS[role]
