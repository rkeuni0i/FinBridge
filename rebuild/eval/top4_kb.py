"""상위 분류 지식베이스(rebuild/kb/top4.yaml)를 읽어 LLM 지시문과 Decision 질문을 만든다.

- LLM: 카테고리 설명 아래에 '판단 기준'으로 규칙을 붙인다.
- Decision: 시스템 지시문 칸이 없으므로 규칙을 (1) 질문(instructions) 끝과 (2) 규칙이 가리키는 카테고리의 설명 끝에 붙인다.
- 규칙이 없으면 12-18 처음 비교 때와 글자 하나 다르지 않은 지시문·질문이 나온다(check()로 확인).
"""

from functools import lru_cache
from pathlib import Path

import yaml

KB_FILE = Path(__file__).resolve().parents[1] / "kb" / "top4.yaml"


@lru_cache
def load() -> dict:
    kb = yaml.safe_load(KB_FILE.read_text(encoding="utf-8"))
    ids = {c["id"] for c in kb["categories"]}
    for r in kb.get("rules") or []:
        assert r["category"] in ids, f"규칙 {r['id']}의 category가 카테고리 id가 아니다: {r['category']}"
    return kb


def suffix(kb: dict | None = None) -> str:
    """원답·요약 파일 이름 꼬리표. version 1은 예전 파일 그대로 쓰려고 꼬리표가 없다."""
    v = (kb or load())["version"]
    return "" if v == 1 else f"_kb{v}"


def labels(kb: dict | None = None) -> list[str]:
    return [c["name"] for c in (kb or load())["categories"]]


def system_prompt(kb: dict | None = None) -> str:
    kb = kb or load()
    names = labels(kb)
    lines = ["당신은 은행 콜센터의 상위 분류기다. 고객이 처음 한 말을 보고, "
             f"전화한 목적을 아래 {len(names)}개 카테고리 중 하나로 고른다.", ""]
    lines += [f"- {c['name']}: {c['description']}" for c in kb["categories"]]
    if kb.get("rules"):
        lines += ["", "판단 기준:"] + [f"- {r['text']}" for r in kb["rules"]]
    lines += ["", f"카테고리 이름 하나만 답한다: {', '.join(names)}"]
    return "\n".join(lines)


def decision_question(kb: dict | None = None) -> dict:
    """Decision API의 questions.category."""
    kb = kb or load()
    rules = kb.get("rules") or []
    criteria = {}
    for c in kb["categories"]:
        extra = [r["text"] for r in rules if r["category"] == c["id"]]
        criteria[c["id"]] = " ".join([c["description"], *extra])
    instructions = kb["question"]
    if rules:
        instructions += " 판단 기준: " + " ".join(r["text"] for r in rules)
    return {"type": "choice", "instructions": instructions, "criteria": criteria}


def decision_batch(items: dict[str, str], kb: dict | None = None, context: str | None = None) -> tuple[str, dict]:
    """여러 발화를 Decision 한 번의 호출로 분류할 입력과 질문(다중 질문).

    공유 입력은 요청당 한 번만 세고, 질문마다 자기 지시문·선택지 설명이 더해진다(Decision API 문서).
    그래서 카테고리 설명·판단 기준·발화는 공유 입력(JSON)에 한 번만 넣고, 질문은 `발화.<id>`만 가리킨다.
    items: 질문 id(영문·숫자·_-) → 고객 발화.
    context: 있으면 공유 입력에 '고객 말 전체'로 넣는다. 한 고객 말을 여러 질문으로 나눴을 때 질문만으로는
             용건이 안 보이는 경우를 위해서다(multi_intent.py).
    """
    kb = kb or load()
    shared = {"카테고리": {c["name"]: c["description"] for c in kb["categories"]},
              "판단 기준": [r["text"] for r in kb.get("rules") or []],
              "발화": items}
    if context:
        shared = {"고객 말 전체": context, **shared}
    if not shared["판단 기준"]:
        del shared["판단 기준"]
    rule = " `판단 기준`을 따른다." if kb.get("rules") else ""
    if context:
        rule = " 이 말만으로 용건이 분명하지 않으면 `고객 말 전체`를 맥락으로 참고한다." + rule
    options = {c["id"]: c["name"] for c in kb["categories"]}
    questions = {k: {"type": "choice",
                     "instructions": f"`발화.{k}`은 은행 콜센터에 전화한 고객의 말이다. 이 고객이 전화한 목적은 "
                                     f"`카테고리`에 적힌 설명 중 어느 카테고리에 속하는가?{rule}",
                     "criteria": options} for k in items}
    import json
    return json.dumps(shared, ensure_ascii=False, indent=1), questions


def priority(kb: dict | None = None) -> list:
    """여러 질문을 처리할 카테고리 순서(앞이 먼저). 같은 순위는 안쪽 목록으로 묶인다. 없으면 카테고리 순서."""
    kb = kb or load()
    return kb.get("priority") or labels(kb)


def priority_rank(kb: dict | None = None) -> dict[str, int]:
    """카테고리 이름 → 순위(작을수록 먼저). 묶인 카테고리는 순위가 같다."""
    return {n: k for k, g in enumerate(priority(kb)) for n in (g if isinstance(g, list) else [g])}


def name_of(kb: dict | None = None) -> dict:
    """Decision 선택지 id → 카테고리 이름."""
    return {c["id"]: c["name"] for c in (kb or load())["categories"]}


# 12-18 처음 비교 때 쓴 문장(규칙 없음). 규칙을 뺀 지시문이 이것과 같아야 예전 결과와 비교가 공정하다.
_V1_SYSTEM = """당신은 은행 콜센터의 상위 분류기다. 고객이 처음 한 말을 보고, 전화한 목적을 아래 4개 카테고리 중 하나로 고른다.

- 일반: 대출·사기·카드가 아닌 은행 업무(예금·적금, 잔액·거래내역 조회, 이체, 환전 등). 용건이 아직 드러나지 않은 말도 일반이다.
- 대출: 대출 상품에 관한 문의(신청, 한도, 만기·연장, 상환, 이자·연체, 금리).
- 사기: 금융사기나 본인이 하지 않은 거래가 의심되는 경우(보이스피싱, 스미싱, 기관 사칭, 모르는 출금·결제). 다른 업무 낱말이 있어도 사기가 의심되면 사기다.
- 카드: 카드 발급·사용·결제·관리에 관한 문의.

카테고리 이름 하나만 답한다: 일반, 대출, 사기, 카드"""
_V1_QUESTION = "은행 콜센터에 전화한 고객이 처음 한 말이다. 고객이 전화한 목적은 어느 카테고리에 속하는가?"


def check() -> None:
    base = {**load(), "rules": [], "version": 1}
    assert system_prompt(base) == _V1_SYSTEM, "규칙을 뺀 LLM 지시문이 처음 비교 때와 다르다"
    q = decision_question(base)
    assert q["instructions"] == _V1_QUESTION, "규칙을 뺀 Decision 질문이 처음 비교 때와 다르다"


if __name__ == "__main__":
    check()
    print(system_prompt())
    print()
    import json
    print(json.dumps(decision_question(), ensure_ascii=False, indent=1))
