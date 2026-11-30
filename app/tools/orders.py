"""Order lookup tools (ARCHITECTURE §7.1). Customer phone/email are masked unless the caller has pii:read."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.auth.pii import apply_pii_policy
from app.tools.base import Tool, ToolContext, ToolError

OrderId = Field(pattern=r"^ORD-\d+$", description="Mã đơn hàng, ví dụ ORD-1023")
Status = Literal["pending", "paid", "packed", "shipped", "delivered", "cancelled", "returned"]


class GetOrderIn(BaseModel):
    order_id: str = OrderId


class SearchOrdersIn(BaseModel):
    status: Status | None = None
    customer_id: int | None = Field(default=None, ge=1)
    city: str | None = Field(default=None, max_length=50)
    date_from: date | None = Field(default=None, description="Ngày tạo đơn từ (YYYY-MM-DD)")
    date_to: date | None = Field(default=None, description="Ngày tạo đơn đến (YYYY-MM-DD), bao gồm")
    limit: int = Field(default=20, ge=1, le=50)


async def get_order(args: GetOrderIn, ctx: ToolContext) -> dict:
    async with ctx.deps["db"].connection() as conn:
        order = await (await conn.execute("""
            SELECT o.id, o.status, o.total_vnd, o.created_at, o.updated_at, o.shipping_address,
                   c.id AS customer_id, c.full_name AS customer_name, c.city,
                   c.phone AS customer_phone, c.email AS customer_email
            FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.id = %s""", (args.order_id,))).fetchone()
        if order is None:
            raise ToolError("not_found", f"Không tìm thấy đơn {args.order_id}.", order_id=args.order_id)
        order["items"] = await (await conn.execute("""
            SELECT i.sku, p.name, i.qty, i.unit_price_vnd FROM order_items i JOIN products p USING (sku)
            WHERE i.order_id = %s ORDER BY i.sku""", (args.order_id,))).fetchall()
        order["payment"] = await (await conn.execute(
            "SELECT method, status FROM payments WHERE order_id = %s", (args.order_id,))).fetchone()
        order["shipment"] = await (await conn.execute(
            "SELECT carrier, tracking_no, status FROM shipments WHERE order_id = %s", (args.order_id,))).fetchone()
        order["returns"] = await (await conn.execute(
            "SELECT reason, status, created_at FROM returns WHERE order_id = %s", (args.order_id,))).fetchall()
    return apply_pii_policy(order, ctx.permissions)


async def search_orders(args: SearchOrdersIn, ctx: ToolContext) -> dict:
    filters = [
        ("o.status = %s", args.status),
        ("o.customer_id = %s", args.customer_id),
        ("c.city ILIKE %s", f"%{args.city}%" if args.city else None),
        ("o.created_at >= %s", args.date_from),
        ("o.created_at < %s::date + 1", args.date_to),
    ]
    where = [clause for clause, value in filters if value is not None]
    params = [value for _, value in filters if value is not None]
    if not where:
        raise ToolError("too_broad", "Cần ít nhất một điều kiện lọc (status, customer_id, city, ngày).")
    cond = " AND ".join(where)
    async with ctx.deps["db"].connection() as conn:
        total = (await (await conn.execute(
            f"SELECT count(*) AS n FROM orders o JOIN customers c ON c.id = o.customer_id WHERE {cond}",
            params)).fetchone())["n"]
        rows = await (await conn.execute(f"""
            SELECT o.id, o.status, o.total_vnd, o.created_at, c.full_name AS customer_name, c.city
            FROM orders o JOIN customers c ON c.id = o.customer_id WHERE {cond}
            ORDER BY o.created_at DESC LIMIT %s""", [*params, args.limit])).fetchall()
    return {"total_matches": total, "returned": len(rows), "orders": rows}


TOOLS = [
    Tool("get_order", "Tra cứu chi tiết một đơn hàng theo mã (sản phẩm, thanh toán, vận chuyển, đổi trả).",
         GetOrderIn, get_order, "order:read"),
    Tool("search_orders", "Tìm danh sách đơn theo trạng thái, khách hàng, thành phố, khoảng ngày (tối đa 50).",
         SearchOrdersIn, search_orders, "order:read"),
]
