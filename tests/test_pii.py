import pytest

from finbridge.security.pii import mask_pii


# 모두 만들어 낸 번호다.
@pytest.mark.parametrize("text,kind", [
    ("제 번호는010-1234-5678이에요", "전화번호"),
    ("01012345678로 연락 주세요", "전화번호"),
    ("０１０－１２３４－５６７８", "전화번호"),
    ("010​-1234-5678", "전화번호"),
    ("02-123-4567이요", "전화번호"),
    ("900101-1234567입니다", "주민번호"),
    ("9001011234567", "주민번호"),
    ("외국인등록번호 900101-5234567", "주민번호"),
    ("카드 1234-5678-9012-3456", "카드번호"),
    ("카드 1234567890123456", "카드번호"),
    ("계좌는 123-456789-01234", "계좌번호"),
    ("계좌 12345678901234요", "계좌번호"),
    ("면허 11-12-123456-12", "운전면허"),
    ("여권 M12345678", "여권번호"),
    ("test.user@example.com이요", "이메일"),
    ("공일공 일이삼사 오육칠팔이요", "번호(말)"),
])
def test_pii_is_masked(text, kind):
    result = mask_pii(text)
    assert result.counts == {kind: 1}
    assert f"[{kind}]" in result.text
    assert not any(c.isdigit() for c in result.text)


@pytest.mark.parametrize("text", [
    "2026-12-16에 만기예요",
    "10000000000원 이체하려고요",
    "1588-0000으로 전화했어요",
    "이자가 0.5%라고 들었어요",
    "이십사년 십이월 십육일에 가입했어요",
    "대출 3억 5천만 원이요",
])
def test_non_pii_is_kept(text):
    assert mask_pii(text).counts == {}
