"""Write actions are PROPOSE-only for the assistant (ARCHITECTURE §5, PS-05).

The tools validate against business rules and insert a PENDING row in pending_actions; nothing is executed until a
human with the approve permission decides via the /actions API (app/actions/service.py).
"""

from __future__ import annotations

from psycopg import errors
from pydantic import BaseModel, Field

from app.tools.base import Tool, ToolContext, ToolError

OrderId = Field(pattern=r"^ORD-\d+$", description="Mã đơn hàng, ví dụ ORD-1023")
CANCELLABLE = ("pending", "paid", "packed")
OPEN = ("PENDING", "APPROVED")


class ProposeRefundIn(BaseModel):
    order_id: str = OrderId
    amount_vnd: int | None = Field(default=None, gt=0, description="Bỏ trống = hoàn toàn bộ số tiền còn hoàn được")
    reason: str = Field(min_length=3, max_length=500)


class ProposeCancelIn(BaseModel):
    order_id: str = OrderId
    reason: str = Field(min_length=3, max_length=500)


async def _insert(conn, kind: str, order_id: str, amount: int | None, reason: str, ctx: ToolContext) -> int:
    try:
        row = await (await conn.execute(
            "INSERT INTO pending_actions (kind, order_id, amount_vnd, reason, proposed_by) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING id", (kind, order_id, amount, reason, ctx.username))).fetchone()
    except errors.UniqueViolation:
        raise ToolError("duplicate_open_action", f"Đơn {order_id} đã có đề xuất {kind} đang chờ duyệt.") from None
    return row["id"]


async def propose_refund(args: ProposeRefundIn, ctx: ToolContext) -> dict:
    async with ctx.deps["db"].connection() as conn, conn.transaction():
        info = await (await conn.execute("""
            SELECT o.total_vnd, o.status AS order_status, p.status AS payment_status, p.method
            FROM orders o JOIN payments p ON p.order_id = o.id WHERE o.id = %s FOR UPDATE OF o""",
            (args.order_id,))).fetchone()
        if info is None:
            raise ToolError("not_found", f"Không tìm thấy đơn {args.order_id}.")
        if info["payment_status"] not in ("succeeded", "refunded"):      # refunded = partially/fully refunded
            raise ToolError("not_refundable", f"Thanh toán đang ở trạng thái '{info['payment_status']}', "
                                              "chỉ hoàn tiền cho giao dịch đã thu tiền thành công.")
        committed = (await (await conn.execute(
            "SELECT coalesce(sum(amount_vnd), 0) AS s FROM pending_actions "
            "WHERE order_id = %s AND kind = 'refund' AND status IN ('PENDING','APPROVED','EXECUTED')",
            (args.order_id,))).fetchone())["s"]
        remaining = info["total_vnd"] - committed
        amount = args.amount_vnd or remaining
        if remaining <= 0 or amount > remaining:
            raise ToolError("amount_exceeds_refundable",
                            f"Số tiền còn có thể hoàn là {remaining:,}đ.", refundable_vnd=remaining)
        action_id = await _insert(conn, "refund", args.order_id, amount, args.reason, ctx)
    return {"action_id": action_id, "status": "PENDING", "kind": "refund", "order_id": args.order_id,
            "amount_vnd": amount, "needs": "refund:approve" + (" (admin, > 5.000.000đ)" if amount > 5_000_000 else ""),
            "message": "Đã tạo đề xuất hoàn tiền, chờ bộ phận Tài chính duyệt. Chưa có tiền nào được hoàn."}


async def propose_cancel(args: ProposeCancelIn, ctx: ToolContext) -> dict:
    async with ctx.deps["db"].connection() as conn, conn.transaction():
        order = await (await conn.execute("SELECT status FROM orders WHERE id = %s FOR UPDATE",
                                          (args.order_id,))).fetchone()
        if order is None:
            raise ToolError("not_found", f"Không tìm thấy đơn {args.order_id}.")
        if order["status"] not in CANCELLABLE:
            raise ToolError("not_cancellable", f"Đơn đang '{order['status']}'; chỉ hủy được khi "
                                               f"{', '.join(CANCELLABLE)} (xem huy-don.md).")
        action_id = await _insert(conn, "cancel", args.order_id, None, args.reason, ctx)
    return {"action_id": action_id, "status": "PENDING", "kind": "cancel", "order_id": args.order_id,
            "message": "Đã tạo đề xuất hủy đơn, chờ người có quyền duyệt. Đơn chưa bị hủy."}


TOOLS = [
    Tool("propose_refund", "ĐỀ XUẤT hoàn tiền cho một đơn (không thực hiện ngay; cần Tài chính duyệt).",
         ProposeRefundIn, propose_refund, "refund:propose"),
    Tool("propose_cancel", "ĐỀ XUẤT hủy một đơn chưa giao cho vận chuyển (cần người có quyền duyệt).",
         ProposeCancelIn, propose_cancel, "cancel:propose"),
]
