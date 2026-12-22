"""모듈 A 입력 보호: 고객 말을 모델에 보내거나 기록하기 전에 개인정보를 가린다.

정규식은 기존 src/finbridge/security/pii.py를 그대로 쓴다(시험: tests/test_pii.py).
이름과 주소는 정규식으로 안정적으로 찾을 수 없어 가리지 못한다.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from finbridge.security.pii import mask_pii  # noqa: E402

MAX_CHARS = 1000


def protect(text: str) -> tuple[str, dict[str, int]]:
    """돌려주는 것: (가린 말, 가린 종류별 개수). 원래 값은 돌려주지 않는다."""
    r = mask_pii(text.strip())
    return r.text[:MAX_CHARS], r.counts
