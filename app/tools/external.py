"""Payment + shipment tools backed by external APIs, with the local DB copy as a labelled stale fallback (§6, §7.4)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.ext.client import UpstreamNotFound, UpstreamUnavailable
from app.tools.base import Tool, ToolContext, ToolError


class OrderIdIn(BaseModel):
    order_id: str = Field(pattern=r"^ORD-\d+$", description="Mã đơn hàng, ví dụ ORD-1023")


async def _cached(ctx: ToolContext, sql: str, order_id: str) -> dict | None:
    async with ctx.deps["db"].connection() as conn:
        return await (await conn.execute(sql, (order_id,))).fetchone()


async def get_payment_status(args: OrderIdIn, ctx: ToolContext) -> dict:
    cached = await _cached(ctx, "SELECT p.method, p.status, p.amount_vnd, o.total_vnd FROM payments p "
                                "JOIN orders o ON o.id = p.order_id WHERE p.order_id = %s", args.order_id)
    if cached is None:
        raise ToolError("not_found", f"Không tìm thấy đơn {args.order_id}.")
    try:
        gw = await ctx.deps["ext"].payment(args.order_id)
    except UpstreamNotFound:
        raise ToolError("not_found", f"Cổng thanh toán không có giao dịch cho {args.order_id}.") from None
    except UpstreamUnavailable as e:
        raise ToolError("upstream_unavailable",
                        f"Cổng thanh toán đang lỗi (đã thử {e.attempts} lần). Không xác nhận trạng thái với khách.",
                        stale_cached_status=cached["status"], stale_note="Bản sao nội bộ, có thể chưa cập nhật.") \
            from None
    return {
        "order_id": args.order_id,
        "source": "payment_gateway",
        "status": gw["status"],
        "method": gw["method"],
        "gateway_txn_id": gw["gateway_txn_id"],
        "captured_at": gw["captured_at"],
        "refunds": gw["refunds"],
        # amount comes from our order record: the mock gateway's amounts are synthetic (P1-04 note)
        "order_total_vnd": cached["total_vnd"],
        "internal_copy_status": cached["status"],
        "in_sync": gw["status"] == cached["status"],
    }


async def track_shipment(args: OrderIdIn, ctx: ToolContext) -> dict:
    cached = await _cached(ctx, "SELECT o.status AS order_status, s.carrier, s.tracking_no, s.status "
                                "FROM orders o LEFT JOIN shipments s ON s.order_id = o.id WHERE o.id = %s",
                           args.order_id)
    if cached is None:
        raise ToolError("not_found", f"Không tìm thấy đơn {args.order_id}.")
    if cached["tracking_no"] is None:
        return {"order_id": args.order_id, "order_status": cached["order_status"],
                "message": "Đơn chưa bàn giao cho đơn vị vận chuyển."}
    try:
        t = await ctx.deps["ext"].tracking(args.order_id)
    except UpstreamUnavailable as e:
        raise ToolError("upstream_unavailable", f"Hệ thống vận chuyển đang lỗi (đã thử {e.attempts} lần).",
                        stale_cached_status=cached["status"], carrier=cached["carrier"]) from None
    except UpstreamNotFound:
        raise ToolError("not_found", "Đơn vị vận chuyển không có hành trình cho đơn này.") from None
    return {"order_id": args.order_id, "source": "carrier", "carrier": t["carrier"], "status": t["status"],
            "events": t["events"]}


TOOLS = [
    Tool("get_payment_status", "Trạng thái thanh toán thời gian thực từ cổng thanh toán (kèm lịch sử hoàn tiền).",
         OrderIdIn, get_payment_status, "payment:read"),
    Tool("track_shipment", "Hành trình vận chuyển thời gian thực từ đơn vị vận chuyển.",
         OrderIdIn, track_shipment, "shipment:read"),
]
