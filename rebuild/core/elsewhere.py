"""고른 은행 것이 아닌 대출 상품을 물으면 상품 이름을 다시 묻는다(2026-12-30 사용자 의견). 규칙만 쓰고 모델은 부르지 않는다.

상품 이름은 은행 공식 문서 제목(docs/loan_sources/index.json)과 신용대출 상품표(loan_products.yaml)에서 읽는다.
어느 은행 자료에도 없는 이름은 가려내지 못한다. 자료에 모든 상품이 있는 것이 아니어서 '없는 상품'이라고 할 수 없다.
"""
import json
import re
from functools import lru_cache

import cases
import docs
import task

# 말에 나오는 은행 이름과, 그 은행 상품에만 붙는 이름
BANKS = {"hana": r"하나은행", "kookmin": r"국민은행|kb국민|케이비국민", "woori": r"우리은행", "shinhan": r"신한은행", "nonghyup": r"농협은행|농협", "im": r"아이엠뱅크|im뱅크|대구은행"}
BRANDS = {"hana": r"하나원큐", "kookmin": r"kb|케이비", "woori": r"우리원(?!래|하|금|리|본)|우리원하는직장인|우리스마트", "shinhan": r"쏠편한|슈퍼쏠|신한", "nonghyup": r"nh|엔에이치", "im": r"im|아이엠"}
OTHERS = r"카카오뱅크|토스뱅크|케이뱅크|기업은행|제일은행|씨티은행|수협은행|산업은행|부산은행|경남은행|광주은행|전북은행|제주은행|새마을금고|신협"
COMPARE = re.compile(r"갈아타|갈아탈|대환|옮기|옮길|비교|다른은행|타행|보다")   # 다른 은행 대출을 이 은행으로 옮기거나 견주는 말은 이 은행 일이다
_LOAN = r"(?:에서(?:받은|빌린|한)|의)?(?:(?!계좌|통장|카드|이체|송금)[가-힣a-z0-9]){0,10}?(?:대출|론(?![가-힣])|론(?=을|이|은|는|도))"
_COMMON = re.compile(r"설명서|안내|공시|수수료|서류|보증|디딤돌|버팀목|보금자리|현금서비스|카드론|금리|유의|제도|질문|월세|css|이용|연장|^(?:주택|전세|예금|공무원|원하는)")


def flat(s: str) -> str:
    return docs.flat(s).lower().replace("won", "원").replace("sol", "쏠").replace("ⅱ", "2")


@lru_cache
def names() -> dict[str, str]:
    """{상품 이름: 은행}. 여러 은행이 함께 쓰거나 흔한 이름은 뺀다."""
    rows = json.loads((docs.ROOT / "docs/loan_sources/index.json").read_text(encoding="utf-8"))
    rows = rows if isinstance(rows, list) else next(v for v in rows.values() if isinstance(v, list))
    got: dict[str, set] = {}
    for bank, title in [(r["bank"], re.sub(r"\(.*?\)", "", r["title"])) for r in rows] + [(b, p["name"]) for b in BANKS for p in cases.products(b)]:
        n = flat(title)
        if bank in BANKS and len(n) >= 6 and not _COMMON.search(n):
            got.setdefault(n, set()).add(bank)
    return {n: next(iter(b)) for n, b in got.items() if len(b) == 1}


def owner(bank: str, text: str) -> str | None:
    """말한 대출이 다른 은행 것이면 그 은행의 이름."""
    t = flat(text)
    if COMPARE.search(t) or re.search(BANKS[bank], t) or any(b == bank and n in t for n, b in names().items()):
        return None
    for n, b in names().items():
        if n in t:
            return task.banks()["banks"][b]["name"]
    for b in BANKS:
        if b != bank and re.search(rf"(?:{BANKS[b]}){_LOAN}|(?<![가-힣a-z])(?:{BRANDS[b]}){_LOAN}", t):
            return task.banks()["banks"][b]["name"]
    m = re.search(rf"({OTHERS}){_LOAN}", t)
    return m[1] if m else None


def reply(bank: str, text: str, last: str) -> str | None:
    """다른 은행 상품이면 할 말, 아니면 None. last: 바로 앞 상담 쪽의 말. 이미 되물었으면 그 은행의 번호를 알려 준다."""
    other = owner(bank, text)
    if not other:
        return None
    me = task.banks()["banks"][bank]["name"]
    if last.endswith(AGAIN):
        tel = next((b.get("tel") for b in task.banks()["banks"].values() if b["name"] == other), None)
        return f"{other} 상품은 {me}에서 확인해 드릴 수 없습니다. {other}에 문의해 주세요." + (f" 대표번호는 {tel}입니다." if tel else "") + f" {me} 대출이시면 상품 이름을 말씀해 주세요."
    return f"말씀하신 상품은 {me} 상품이 아니라 {other} 상품인 것 같습니다. 제가 잘못 들었을 수 있으니, {me}에서 받으신 대출이 맞으시면 {AGAIN}"


AGAIN = "상품 이름을 다시 말씀해 주시겠어요?"
