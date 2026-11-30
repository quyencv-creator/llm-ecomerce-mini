"""Human approval of proposed actions (ARCHITECTURE §5 state machine, PS-05).

    PENDING --approve--> APPROVED --execute ok--> EXECUTED
       |                     \\--execute error--> FAILED --approve (retry)--> APPROVED ...
       \\--reject--> REJECTED

Rules enforced here (not by the LLM):
- permission per kind: refund -> refund:approve, cancel -> cancel:approve;
- four-eyes: the proposer can never decide their own action;
- refunds above LARGE_REFUND_VND need the admin role;
- the status transition is done under SELECT ... FOR UPDATE, so two concurrent approvals cannot both win;
- the external refund uses idempotency key `action-<id>`: a retry after FAILED can never pay twice.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from app.ext.client import UpstreamNotFound, UpstreamUnavailable
from app.tools.base import ToolContext

LARGE_REFUND_VND = 5_000_000
APPROVE_PERMISSION = {"refund": "refund:approve", "cancel": "cancel:approve"}
CANCELLABLE = ("pending", "paid", "packed")


@dataclass
class ActionError(Exception):
    status_code: int
    code: str
    message: str


async def _audit(conn, ctx: ToolContext, tool: str, action_id: int, allowed: bool, extra: dict | None = None):
    await conn.execute(
        "INSERT INTO audit_log (trace_id, username, role, tool, args, allowed) VALUES (%s, %s, %s, %s, %s, %s)",
        (ctx.trace_id, ctx.username, ctx.role, tool, json.dumps({"action_id": action_id, **(extra or {})}), allowed))


async def _lock(conn, action_id: int) -> dict:
    row = await (await conn.execute("SELECT * FROM pending_actions WHERE id = %s FOR UPDATE",
                                    (action_id,))).fetchone()
    if row is None:
        raise ActionError(404, "not_found", f"action {action_id} not found")
    return row


def _authorize(row: dict, ctx: ToolContext) -> None:
    needed = APPROVE_PERMISSION[row["kind"]]
    if needed not in ctx.permissions:
        raise ActionError(403, "forbidden", f"role '{ctx.role}' lacks '{needed}'")
    if row["proposed_by"] == ctx.username:
        raise ActionError(403, "four_eyes", "the proposer cannot decide their own action")
    if row["kind"] == "refund" and row["amount_vnd"] > LARGE_REFUND_VND and ctx.role != "admin":
        raise ActionError(403, "needs_admin", f"refunds above {LARGE_REFUND_VND:,} VND need admin approval")


async def list_actions(ctx: ToolContext, status: str | None = None) -> list[dict]:
    kinds = [k for k, p in APPROVE_PERMISSION.items() if p in ctx.permissions]
    if not kinds:
        raise ActionError(403, "forbidden", "no approve permission")
    sql, params = "SELECT * FROM pending_actions WHERE kind = ANY(%s)", [kinds]
    if status:
        sql, params = sql + " AND status = %s", [*params, status]
    async with ctx.deps["db"].connection() as conn:
        return await (await conn.execute(sql + " ORDER BY id DESC LIMIT 100", params)).fetchall()


async def _audit_denied(ctx: ToolContext, tool: str, action_id: int, e: ActionError) -> None:
    """Denials are audited in their own transaction: the decision transaction rolls back on the error."""
    async with ctx.deps["db"].connection() as conn:
        await _audit(conn, ctx, tool, action_id, False, {"denied": e.code})


async def reject(action_id: int, ctx: ToolContext, note: str | None = None) -> dict:
    try:
        async with ctx.deps["db"].connection() as conn, conn.transaction():
            row = await _lock(conn, action_id)
            _authorize(row, ctx)
            if row["status"] != "PENDING":
                raise ActionError(409, "invalid_transition", f"cannot reject a {row['status']} action")
            row = await (await conn.execute(
                "UPDATE pending_actions SET status = 'REJECTED', decided_by = %s, decided_at = now(), "
                "decision_note = %s WHERE id = %s RETURNING *", (ctx.username, note, action_id))).fetchone()
            await _audit(conn, ctx, "reject_action", action_id, True)
    except ActionError as e:
        await _audit_denied(ctx, "reject_action", action_id, e)
        raise
    return row


async def approve(action_id: int, ctx: ToolContext, note: str | None = None) -> dict:
    # 1) PENDING|FAILED -> APPROVED, under row lock (short transaction, no network inside)
    try:
        async with ctx.deps["db"].connection() as conn, conn.transaction():
            row = await _lock(conn, action_id)
            _authorize(row, ctx)
            if row["status"] not in ("PENDING", "FAILED"):
                raise ActionError(409, "invalid_transition", f"cannot approve a {row['status']} action")
            await conn.execute(
                "UPDATE pending_actions SET status = 'APPROVED', decided_by = %s, decided_at = now(), "
                "decision_note = %s, error = NULL WHERE id = %s", (ctx.username, note, action_id))
            await _audit(conn, ctx, "approve_action", action_id, True)
    except ActionError as e:
        await _audit_denied(ctx, "approve_action", action_id, e)
        raise

    # 2) execute outside the lock, then record EXECUTED / FAILED
    status, result, error = await _execute(row, ctx)
    async with ctx.deps["db"].connection() as conn, conn.transaction():
        return await (await conn.execute(
            "UPDATE pending_actions SET status = %s, result = %s, error = %s WHERE id = %s RETURNING *",
            (status, json.dumps(result, ensure_ascii=False) if result else None, error, action_id))).fetchone()


async def _execute(row: dict, ctx: ToolContext) -> tuple[str, dict | None, str | None]:
    if row["kind"] == "refund":
        try:
            r = await ctx.deps["ext"].refund(row["order_id"], row["amount_vnd"], row["reason"],
                                             idempotency_key=f"action-{row['id']}")
        except (UpstreamUnavailable, UpstreamNotFound) as e:
            return "FAILED", None, f"payment gateway: {e}"
        async with ctx.deps["db"].connection() as conn:
            await conn.execute("UPDATE payments SET status = 'refunded' WHERE order_id = %s", (row["order_id"],))
        return "EXECUTED", r, None

    async with ctx.deps["db"].connection() as conn, conn.transaction():
        upd = await (await conn.execute(
            "UPDATE orders SET status = 'cancelled', updated_at = now() WHERE id = %s AND status = ANY(%s) "
            "RETURNING (SELECT status FROM payments WHERE order_id = orders.id) AS payment_status",
            (row["order_id"], list(CANCELLABLE)))).fetchone()
    if upd is None:
        return "FAILED", None, "order is no longer cancellable (status changed since the proposal)"
    follow_up = "propose a refund (paid online)" if upd["payment_status"] == "succeeded" else None
    return "EXECUTED", {"order_status": "cancelled", "follow_up": follow_up}, None
