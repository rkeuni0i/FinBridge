"""연체 기준은 대출 종류마다 다르므로 어느 대출인지 말한 문장만 내보낸다."""
import sys
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "rebuild" / d) for d in ("app", "core")]
import doc_answer  # noqa: E402
import fixed  # noqa: E402


@pytest.mark.parametrize("sentence, missing", [
    ("연체가 1개월이 지나면 대출원금에 연체이자가 붙습니다.", True),
    ("가계대출은 1개월 연체하면 기한의 이익을 상실합니다.", True),
    ("신용대출은 1개월이 지나면 대출원금에 연체이자가 붙습니다.", False),
    ("주택담보대출은 연체가 2개월이 지나면 기한의 이익을 상실합니다.", False),
    ("연체이자율은 대출금리에 연 3%를 더합니다.", False),
    ("대출 만기는 12개월이고 원금은 만기에 갚습니다.", False)])
def test_kind(sentence, missing):
    assert doc_answer.kind_missing(sentence) is missing


def test_kind_from_previous_sentence():
    assert not doc_answer.kind_missing("연체가 1개월이 지나면 대출원금에 연체이자가 붙습니다.", "신용대출 기준으로 말씀드립니다.")


@pytest.mark.parametrize("bank", ["hana", "kookmin", "woori", "shinhan", "nonghyup", "im"])
def test_fixed_overdue_names_loan(bank):
    says = [x["문장"] for x in fixed.answer(bank, "overdue", "2026-12-23")]
    assert says and not any(doc_answer.kind_missing(s) for s in says)
    assert any(("대출거래약정서" if bank == "kookmin" else "2개월") in s for s in says)   # 국민은행 문서는 1개월과 2개월이 엇갈려 약정서 확인을 안내한다
