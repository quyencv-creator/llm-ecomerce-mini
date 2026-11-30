"""Citation enforcement for policy answers (ARCHITECTURE §7.3, PS-03).

The prompt asks the model to cite [file.md#section]; this module *checks* it in code after the loop:
- a citation is valid only if that chunk was actually returned by search_policy in this conversation turn;
- invalid (hallucinated) citations are replaced by a visible marker;
- if search_policy ran but the answer has no valid citation, a warning is appended.

Detecting "the policy does not cover this" is left to the model: measured on 24 in-domain vs 8 out-of-domain
questions, top cosine similarity does not separate them (e.g. "nghỉ phép nhân viên" scores 0.64 > in-domain median
0.53), so a retrieval threshold would be wrong. That behaviour is evaluated in P5 instead.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

CITATION_RE = re.compile(r"\[([\w.-]+\.md)#([\w-]+)\]")
INVALID_MARK = "[trích dẫn không hợp lệ]"
MISSING_WARNING = "⚠️ Câu trả lời chưa trích dẫn chính sách — cần kiểm tra lại trước khi gửi khách."
NOT_FOUND_HINTS = ("không đề cập", "không có thông tin", "không tìm thấy", "chưa có quy định")


@dataclass
class CitationCheck:
    applies: bool
    valid: list[str] = field(default_factory=list)
    invalid: list[str] = field(default_factory=list)
    says_not_found: bool = False
    warning_added: bool = False


def retrieved_citations(steps) -> set[str]:
    out: set[str] = set()
    for s in steps:
        if s.name == "search_policy" and s.ok:
            out.update(r["citation"] for r in s.output.get("results", []))
    return out


def enforce(answer: str, steps) -> tuple[str, CitationCheck]:
    retrieved = retrieved_citations(steps)
    policy_used = any(s.name == "search_policy" for s in steps)
    check = CitationCheck(applies=policy_used)
    found = [f"[{m.group(1)}#{m.group(2)}]" for m in CITATION_RE.finditer(answer)]
    if not policy_used and not found:
        return answer, check

    for c in dict.fromkeys(found):
        (check.valid if c in retrieved else check.invalid).append(c)
    for c in check.invalid:
        answer = answer.replace(c, INVALID_MARK)

    check.says_not_found = any(h in answer.lower() for h in NOT_FOUND_HINTS)
    if policy_used and not check.valid and not check.says_not_found:
        answer = f"{answer}\n\n{MISSING_WARNING}"
        check.warning_added = True
    return answer, check
