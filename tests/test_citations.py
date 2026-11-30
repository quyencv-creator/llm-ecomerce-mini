"""P3-04: citations must point at chunks actually retrieved in this turn."""

from types import SimpleNamespace as NS

from app.agent.citations import INVALID_MARK, MISSING_WARNING, enforce

RETRIEVED = [NS(name="search_policy", ok=True, output={"results": [
    {"citation": "[doi-tra-hoan-tien.md#hoan-tien]"}, {"citation": "[van-chuyen.md#phi-van-chuyen]"}]})]


def test_valid_citation_kept():
    ans, chk = enforce("Thẻ quốc tế 5–10 ngày làm việc [doi-tra-hoan-tien.md#hoan-tien].", RETRIEVED)
    assert chk.valid == ["[doi-tra-hoan-tien.md#hoan-tien]"] and not chk.invalid and not chk.warning_added
    assert ans.endswith("[doi-tra-hoan-tien.md#hoan-tien].")


def test_hallucinated_citation_replaced_and_warned():
    ans, chk = enforce("Được hoàn trong 30 ngày [doi-tra-hoan-tien.md#bao-hiem-tron-doi].", RETRIEVED)
    assert chk.invalid == ["[doi-tra-hoan-tien.md#bao-hiem-tron-doi]"] and INVALID_MARK in ans
    assert chk.warning_added and MISSING_WARNING in ans


def test_uncited_policy_answer_warned():
    _, chk = enforce("Được hoàn trong 7 ngày.", RETRIEVED)
    assert chk.applies and chk.warning_added


def test_not_found_answer_needs_no_citation():
    ans, chk = enforce("Chính sách nội bộ không đề cập đến nghỉ phép nhân viên.", RETRIEVED)
    assert chk.says_not_found and not chk.warning_added and MISSING_WARNING not in ans


def test_citation_without_policy_search_is_invalid():
    ans, chk = enforce("Theo [van-chuyen.md#phi-van-chuyen] thì miễn phí.", [NS(name="get_order", ok=True, output={})])
    assert chk.invalid == ["[van-chuyen.md#phi-van-chuyen]"] and INVALID_MARK in ans and not chk.warning_added


def test_non_policy_answer_untouched():
    ans, chk = enforce("Đơn ORD-1 đang giao.", [NS(name="get_order", ok=True, output={})])
    assert ans == "Đơn ORD-1 đang giao." and not chk.applies


async def test_policy_question_end_to_end(tool_ctx, mock_llm):
    from app.agent.loop import run_agent
    from app.tools.registry import default_registry

    r = await run_agent("Chính sách hoàn tiền về thẻ Visa mất mấy ngày?", tool_ctx("policy:read"), mock_llm,
                        default_registry())
    _, chk = enforce(r.answer, r.steps)
    assert r.steps[0].name == "search_policy" and "[doi-tra-hoan-tien.md#hoan-tien]" in chk.valid
