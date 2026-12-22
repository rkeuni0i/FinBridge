"""고유식별정보·개인(신용)정보 탐지와 마스킹. (보안 안내서 점검항목 ⑦)

LLM 호출, 로그, 저장보다 앞에서 실행한다. 정규식은 1차 필터다. 이름·주소는 정규식으로
안정적으로 잡을 수 없어 여기서 다루지 않는다(NER은 4주차에 추가 검토).
"""

import re
import unicodedata
from dataclasses import dataclass

ZERO_WIDTH_RE = re.compile(r"[​-‏⁠﻿­]")
HYPHEN_RE = re.compile(r"[‐-―−]")


def normalize(text: str) -> str:
    """전각 숫자, 보이지 않는 문자, 변형 하이픈으로 필터를 피하는 입력을 되돌린다."""
    text = ZERO_WIDTH_RE.sub("", unicodedata.normalize("NFKC", text))
    return HYPHEN_RE.sub("-", text)


# 한글은 \\w라서 \\b가 "번호는010..."을 못 잡는다. 숫자 기준으로 경계를 본다.
_B, _E = r"(?<![\d-])", r"(?![\d-])"
_KO_DIGIT = "공영일이삼사오육륙칠팔구"

# 순서가 중요하다. 구체적인 패턴부터 지운다.
PATTERNS: list[tuple[str, re.Pattern]] = [
    ("이메일", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")),
    # 검증번호(체크섬)는 쓰지 않는다. 2020년 10월 이후 발급된 번호에는 맞지 않아 놓치게 된다.
    # 뒷자리 첫 숫자는 외국인등록번호(5~8)까지 포함한다.
    ("주민번호", re.compile(_B + r"\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\s?-?\s?[1-8]\d{6}" + _E)),
    ("운전면허", re.compile(_B + r"\d{2}-\d{2}-\d{6}-\d{2}" + _E)),
    ("카드번호", re.compile(_B + r"\d{4}[- ]\d{4}[- ]\d{4}[- ]\d{4}" + _E)),
    ("카드번호", re.compile(_B + r"\d{15,16}" + _E)),
    ("전화번호", re.compile(_B + r"01[016-9][-. ]?\d{3,4}[-. ]?\d{4}" + _E)),
    ("전화번호", re.compile(_B + r"0(?:2|[3-6]\d|70)[-. )]\s?\d{3,4}[-. ]\d{4}" + _E)),
    ("여권번호", re.compile(r"(?<![A-Za-z0-9])[MSRODGmsrodg](?:\d{8}|\d{3}[A-Za-z]\d{4})(?![A-Za-z0-9])")),
    ("계좌번호", re.compile(_B + r"(?=(?:\d-?){10,16}(?![\d-]))\d{2,6}-\d{2,6}-\d{2,8}(?:-\d{1,3})?" + _E)),
    ("계좌번호", re.compile(_B + r"\d{10,14}" + _E + r"(?!\s*(?:원|달러|엔|유로))")),
    # 음성 인식 결과: "공일공 일이삼사 오육칠팔"
    ("번호(말)", re.compile(rf"(?<![가-힣])[{_KO_DIGIT}](?:[\s,-]*[{_KO_DIGIT}]){{6,}}(?![가-힣]*(?:원|년|월|퍼센트|프로))")),
]


@dataclass(frozen=True)
class PiiResult:
    text: str
    counts: dict[str, int]

    @property
    def found(self) -> bool:
        return bool(self.counts)


def mask_pii(text: str) -> PiiResult:
    """개인정보를 [종류]로 바꾼다. 찾은 원래 값은 결과에 남기지 않는다."""
    text = normalize(text)
    counts: dict[str, int] = {}
    for kind, pattern in PATTERNS:
        text, n = pattern.subn(f"[{kind}]", text)
        if n:
            counts[kind] = counts.get(kind, 0) + n
    return PiiResult(text, counts)
