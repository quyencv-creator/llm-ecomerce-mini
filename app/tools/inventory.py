"""Inventory tool (ARCHITECTURE §7.1)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.tools.base import Tool, ToolContext, ToolError

LOW_STOCK = 5


class CheckInventoryIn(BaseModel):
    sku: str = Field(pattern=r"^SKU-[A-Z0-9-]+$", description="Mã SKU, ví dụ SKU-TSHIRT-01")


async def check_inventory(args: CheckInventoryIn, ctx: ToolContext) -> dict:
    async with ctx.deps["db"].connection() as conn:
        product = await (await conn.execute(
            "SELECT sku, name, category, price_vnd FROM products WHERE sku = %s", (args.sku,))).fetchone()
        if product is None:
            raise ToolError("not_found", f"Không tìm thấy SKU {args.sku}.", sku=args.sku)
        rows = await (await conn.execute("""
            SELECT warehouse, on_hand, reserved, on_hand - reserved AS available FROM inventory
            WHERE sku = %s ORDER BY warehouse""", (args.sku,))).fetchall()
    total = sum(r["available"] for r in rows)
    return {**product, "warehouses": rows, "total_available": total,
            "stock_level": "out_of_stock" if total == 0 else "low" if total <= LOW_STOCK else "ok"}


TOOLS = [Tool("check_inventory", "Kiểm tra tồn kho khả dụng của một SKU theo từng kho.",
              CheckInventoryIn, check_inventory, "inventory:read")]
