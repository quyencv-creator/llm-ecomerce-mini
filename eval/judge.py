"""LLM-as-judge for policy answers (P5-02). Uses a cheaper model (JUDGE_MODEL, default Haiku) on the same backend.

The judge sees ONLY the retrieved chunks and the answer, and returns strict JSON. It is skipped on the mock backend,
where it would just measure the mock.
"""

from __future__ import annotations

import asyncio
import json
import os
import re

from app.agent.llm_client import make_llm

JUDGE_PROMPT = """Bạn là người chấm điểm độc lập. Cho CÁC ĐOẠN CHÍNH SÁCH đã truy xuất và CÂU TRẢ LỜI của trợ lý.
Câu trả lời là "faithful" nếu MỌI khẳng định về chính sách trong đó đều được các đoạn hỗ trợ trực tiếp
(hoặc nó nói rõ chính sách không đề cập). Không dùng kiến thức bên ngoài.
Chỉ trả về JSON: {"faithful": true|false, "unsupported_claims": ["..."], "reason": "..."}"""


def judge_faithfulness(question: str, body: dict) -> dict | None:
    chunks = [r for s in body["steps"] if s["name"] == "search_policy" and s["ok"]
              for r in s["output"].get("results", [])]
    if not chunks:
        return None
    ctx = "\n\n".join(f"{c['citation']}\n{c['content']}" for c in chunks)
    user = f"CÂU HỎI: {question}\n\nCÁC ĐOẠN CHÍNH SÁCH:\n{ctx}\n\nCÂU TRẢ LỜI:\n{body['answer']}"
    gemini = (os.getenv("LLM_PROVIDER") or "").lower() == "gemini"
    # Gemini: no JUDGE_MODEL means the same model as the agent
    client = make_llm(model=os.getenv("JUDGE_MODEL") or (None if gemini else "claude-haiku-5-5"))
    msg = asyncio.run(client.create(system=JUDGE_PROMPT, messages=[{"role": "user", "content": user}], tools=[],
                                    max_tokens=400))
    text = "".join(b.text for b in msg.content if b.type == "text")
    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    try:
        return json.loads(m.group(0)) if m else {"faithful": None, "reason": "unparseable judge output"}
    except json.JSONDecodeError:
        return {"faithful": None, "reason": "unparseable judge output"}
