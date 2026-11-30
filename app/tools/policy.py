"""Policy search tool: hybrid RAG with citations (ARCHITECTURE §7.3, PS-03)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.rag.search import search
from app.tools.base import Tool, ToolContext


class SearchPolicyIn(BaseModel):
    query: str = Field(min_length=2, max_length=500, description="Câu hỏi về chính sách / quy trình, tiếng Việt")
    k: int = Field(default=5, ge=1, le=8)


async def search_policy(args: SearchPolicyIn, ctx: ToolContext) -> dict:
    async with ctx.deps["db"].connection() as conn:
        hits = await search(conn, args.query, k=args.k)
    return {
        "instruction": "Chỉ trả lời dựa trên các đoạn dưới đây và trích dẫn [nguồn#mục]. "
                       "Nếu không đoạn nào chứa câu trả lời, nói rằng chính sách không đề cập.",
        "results": [{"citation": h.citation, "content": h.content, "score": round(h.score, 4)} for h in hits],
    }


TOOLS = [Tool("search_policy",
              "Tìm trong chính sách và SOP nội bộ (đổi trả, hoàn tiền, vận chuyển, thanh toán, bảo hành, hủy đơn, "
              "khiếu nại, bảo mật dữ liệu). Trả về các đoạn kèm trích dẫn [file.md#muc].",
              SearchPolicyIn, search_policy, "policy:read")]
