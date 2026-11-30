"""Static guard for LLM-written SQL (ARCHITECTURE §7.2, PS-01). Pure: no DB access.

Layer 2 of 4 (layer 1 = read-only DB role, 3 = LIMIT injection here, 4 = statement_timeout + READ ONLY txn):
- exactly one statement, and it is a SELECT (UNION of SELECTs allowed);
- no DML/DDL/command nodes anywhere in the tree (catches writable CTEs, SELECT INTO, ...);
- only whitelisted relations (role-dependent) — CTE names are allowed as references;
- no dangerous / side-effect functions (pg_sleep, pg_read_file, dblink, set_config, lo_*, ...).
"""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp

MAX_ROWS = 200

BASE_VIEWS = frozenset({"v_orders", "v_order_items", "v_products", "v_inventory", "v_payments", "v_returns"})
PII_VIEWS = frozenset({"v_customers_pii"})

VIEW_DOCS = """v_orders(id, customer_id, status, total_vnd, created_at, updated_at, city)
v_order_items(order_id, sku, qty, unit_price_vnd)
v_products(sku, name, category, price_vnd)
v_inventory(sku, warehouse, on_hand, reserved, available)
v_payments(id, order_id, method, status, amount_vnd, created_at)
v_returns(id, order_id, reason, status, created_at)"""
PII_DOCS = "v_customers_pii(id, full_name, phone, email, city)  -- chỉ khi có quyền pii:read"

FORBIDDEN_NODES = (exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter, exp.Command,
                   exp.Into, exp.Copy, exp.Set, exp.Transaction, exp.Commit, exp.Rollback, exp.Grant, exp.TruncateTable,
                   exp.Lock)
FORBIDDEN_FUNC_PREFIXES = ("pg_", "lo_", "dblink", "set_config", "current_setting", "query_to_xml", "txid_",
                           "nextval", "setval", "version")


class SqlRejected(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass
class CheckedSql:
    sql: str
    tables: list[str]
    limit_applied: int


def allowed_views(permissions: frozenset[str]) -> frozenset[str]:
    return BASE_VIEWS | (PII_VIEWS if "pii:read" in permissions else frozenset())


def check_sql(sql: str, allowed: frozenset[str], max_rows: int = MAX_ROWS) -> CheckedSql:
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except sqlglot.errors.ParseError as e:
        raise SqlRejected(f"parse_error: {str(e).splitlines()[0][:200]}") from None
    if len(statements) != 1:
        raise SqlRejected("exactly one statement is allowed")
    tree = statements[0]
    if not isinstance(tree, exp.Select | exp.Union):
        raise SqlRejected(f"only SELECT is allowed (got {type(tree).__name__.upper()})")

    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise SqlRejected(f"forbidden construct: {type(node).__name__.upper()}")
        if isinstance(node, exp.Func):
            name = (node.sql_name() if not isinstance(node, exp.Anonymous) else node.name).lower()
            if name.startswith(FORBIDDEN_FUNC_PREFIXES):
                raise SqlRejected(f"forbidden function: {name}")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    tables = []
    for t in tree.find_all(exp.Table):
        name = t.name.lower()
        if name in cte_names and not t.db:
            continue
        if t.db and t.db.lower() != "public" or name not in allowed:
            raise SqlRejected(f"relation not allowed: {t.sql()}. Allowed: {', '.join(sorted(allowed))}")
        tables.append(name)

    limit = tree.args.get("limit")
    current = None
    if limit is not None:
        try:
            current = int(limit.expression.this)
        except (AttributeError, TypeError, ValueError):
            raise SqlRejected("LIMIT must be an integer literal") from None
    applied = min(current, max_rows) if current is not None else max_rows
    tree = tree.limit(applied, copy=False) if isinstance(tree, exp.Select) else \
        exp.select("*").from_(tree.subquery("u")).limit(applied)
    return CheckedSql(tree.sql(dialect="postgres"), sorted(set(tables)), applied)
