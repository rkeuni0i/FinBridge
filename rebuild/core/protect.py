"""모듈 A 입력 보호: 고객 말을 모델에 보내거나 기록하기 전에 개인정보를 가린다.

규칙은 src/finbridge/security/pii.py에 있다(시험: tests/test_pii.py, tests/test_pii_hard.py). 그 뒤 규칙이 놓친 이름만 이 PC에서 도는 작은 모델로 찾는다(names.py).
가리는 것은 누구인지 드러나거나 돈이 위험해지는 것(번호, 비밀번호, 생년월일, 이름, 번지나 동·호수가 있는 주소)이다. 지역·동네 이름은 가리지 않는다.
"""

import re
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[2] / "src"), str(Path(__file__).resolve().parent)]
from finbridge.security.pii import mask_pii  # noqa: E402
from names import mask_names  # noqa: E402

MAX_CHARS = 1000


def protect(text: str) -> tuple[str, dict[str, int]]:
    """돌려주는 것: (가린 말, 가린 종류별 개수). 원래 값은 돌려주지 않는다."""
    r = mask_pii(text.strip())
    text, names = mask_names(r.text[:MAX_CHARS])
    counts = dict(r.counts)
    if names:
        counts["이름"] = counts.get("이름", 0) + names
    return text, counts


# '010' / '1234' / '5678'처럼 번호를 여러 번에 나눠 보낸 말
PIECE = re.compile(r"\s*(?:네|아|음|어|그리고|다음은|다음)?[\s,]*(\d{2,8}|[공영일이삼사오육칠팔구]{3,8}|\[번호\])\s*(?:이요|요|이에요|예요|입니다|이고요|이고|하고요|하고|에)?[\s.,!]*")


def piece(text: str) -> bool:
    return bool(PIECE.fullmatch(text))


def protect_next(before: str, text: str) -> str:
    """바로 앞 고객 말도 번호 조각이면 이 조각을 가린다. text는 protect를 거친 말."""
    m = PIECE.fullmatch(text)
    if not m or m[1] == "[번호]" or not piece(before) or len(m[1]) < 3 or m[1].endswith("000"):
        return text
    return text[:m.start(1)] + "[번호]" + text[m.end(1):]
