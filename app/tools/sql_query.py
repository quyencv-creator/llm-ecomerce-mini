"""run_sql tool: the LLM writes a SELECT over whitelisted views; we guard and run it read-only (§7.2)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from psycopg import errors
from pydantic import BaseModel, Field

from app.tools.base import Tool, ToolContext, ToolError
from app.tools.sql_guard import PII_DOCS, VIEW_DOCS, SqlRejected, allowed_views, check_sql


class RunSqlIn(BaseModel):
    sql: str = Field(min_length=6, max_length=4000, description="Một câu SELECT PostgreSQL trên các view cho phép")


def _jsonable(v):
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, datetime | date):
        return v.isoformat()
    return v


async def run_sql(args: RunSqlIn, ctx: ToolContext) -> dict:
    try:
        checked = check_sql(args.sql, allowed_views(ctx.permissions))
    except SqlRejected as e:
        raise ToolError("sql_rejected", e.reason) from None
    try:
        async with ctx.deps["ro_db"].connection() as conn:
            await conn.set_read_only(True)
            async with conn.transaction():
                if "pii:read" not in ctx.permissions:
                    await conn.execute("SET LOCAL ROLE assistant_ro_nopii")   # DB-level PII denial (layer 1b)
                cur = await conn.execute(checked.sql)
                cols = [d.name for d in cur.description]
                rows = [[_jsonable(v) for v in r.values()] if isinstance(r, dict) else [_jsonable(v) for v in r]
                        for r in await cur.fetchall()]
    except errors.InsufficientPrivilege:
        raise ToolError("forbidden", "Vai trò hiện tại không được truy vấn dữ liệu này.") from None
    except errors.QueryCanceled:
        raise ToolError("sql_timeout", "Query vượt quá 3 giây, hãy thu hẹp điều kiện.") from None
    except errors.Error as e:
        raise ToolError("sql_error", f"{type(e).__name__}: {str(e).splitlines()[0][:200]}") from None
    return {"sql_executed": checked.sql, "columns": cols, "rows": rows, "row_count": len(rows),
            "truncated": len(rows) == checked.limit_applied}


TOOLS = [Tool("run_sql",
              "Chạy một câu SELECT (PostgreSQL) để thống kê / phân tích. Chỉ được dùng các view sau:\n"
              f"{VIEW_DOCS}\n{PII_DOCS}\n"
              "Tiền tính bằng VND. Kết quả tối đa 200 dòng. Không dùng INSERT/UPDATE/DELETE hay hàm hệ thống.",
              RunSqlIn, run_sql, "sql:read")]
