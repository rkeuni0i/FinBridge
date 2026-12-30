"""모듈 B 상위 판단 + 상태: 고객 말 한 마디 → 담당 카테고리, 긴급도, 되묻기, 상담원 연결 요청.

Decision 호출 한 번에 여러 질문을 함께 묻고(judge), 담당을 정하는 약속은 코드로 지킨다(decide).
1. 사기 의심이 있으면 담당이 누구든 사기로 간다. 모르는 출금·대출이라고만 했으면 사기로 단정하지 않고 본인 거래인지 확인한다(checking, fraud_check.py).
   피해가 아니라 사기 위험·예방을 묻는 말이면 사기 담당이 그 질문만 답하고(visit) 담당은 바꾸지 않는다.
2. 담당이 있고 이어지는 말이면 담당을 바꾸지 않는다. 새 용건이면 다시 분류한다. 용건을 모른 채 일반이 됐으면 용건이 드러날 때 다시 분류한다.
3. 용건이 드러나지 않았거나 카테고리가 애매하면 상담 전체에서 한 번만 되묻는다. 그래도 모르면 일반으로 간다.
4. Decision이 실패하면: 담당이 있으면 유지하고, 없으면 judge.py의 대체 모델(Gemini)로 분류한다. 긴급도는 '확인 필요'가 된다.
상태에는 가린 말만 들어간다(protect.py).
"""

import json
import sys
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
import decision_top4  # noqa: E402
import judge as judge_mod  # noqa: E402
import top4_kb  # noqa: E402

KB = Path(__file__).resolve().parents[1] / "kb"


@dataclass
class State:
    current: str | None = None                       # 지금 담당 카테고리
    history: list[dict] = field(default_factory=list)  # {"role": "고객"|"상담", "text": 가린 말}
    asked: bool = False                              # 되묻기를 이미 썼는가(상담 전체에서 한 번)
    urgency: str = "일반"                             # 상담에서 나온 가장 급한 값
    visiting: str | None = None                      # 바로 앞 답을 잠깐 맡은 담당(담당은 current 그대로)
    visited: list[str] = field(default_factory=list)   # 지나온 담당
    vague: bool = False                              # 용건을 모른 채 일반으로 보냈는가. 용건이 드러나면 '이어지는 말'이어도 다시 분류한다
    checking: dict | None = None                     # 사기인지 본인 거래인지 확인하는 중. {"back": 돌아갈 담당, "urgency": 확인하기 전 긴급도}

    def to_dict(self) -> dict:
        return asdict(self)


@lru_cache
def cfg() -> dict:
    c = yaml.safe_load((KB / "turn.yaml").read_text(encoding="utf-8"))
    bad = [k for q in c.values() if isinstance(q, dict) for k in q["options"] if not isinstance(k, str)]
    assert not bad, f"turn.yaml 선택지 이름이 글자가 아니다(yes·no는 참·거짓으로 읽힌다): {bad}"
    return c


@lru_cache
def urgency_cfg() -> dict:
    return yaml.safe_load((KB / "urgency.yaml").read_text(encoding="utf-8"))


URGENCY_ORDER = ["긴급", "오늘안에", "확인 필요", "일반"]


def _choice(name: str) -> dict:
    c = cfg()[name]
    return {"type": "choice", "instructions": c["question"], "criteria": c["options"]}


def request(state: State, text: str) -> tuple[str, dict]:
    """Decision에 보낼 입력과 질문들. 첫말이면 고객 말만 보낸다(102문장으로 잰 형식과 같다)."""
    u = urgency_cfg()
    common = {"fraud": _choice("fraud"), "human": _choice("human"), "advice": _choice("advice"),
              "urgency": {"type": "choice", "instructions": u["question"],
                          "criteria": {x["id"]: x["description"] for x in u["levels"]}}}
    category = top4_kb.decision_question()
    if not state.history:
        return text, {"category": category, "stated": _choice("stated"), **common}
    shared = {"앞 대화": [f"{h['role']}: {h['text']}" for h in state.history[-cfg()["history_turns"]:]], "지금 고객 말": text}
    if state.current:
        shared = {"지금 담당": state.current, **shared}
    where = " `지금 고객 말`을 판단한다. `앞 대화`는 뜻을 이해하는 데만 쓴다."
    for q in common.values():
        q["instructions"] += where
    category = {**category, "instructions": category["instructions"].replace("고객이 처음 한 말이다", "고객과의 대화다")
                + " `지금 고객 말`의 용건을 고르고, 그 말만으로 알 수 없으면 `앞 대화`의 용건을 따른다."}
    third = {"relation": _choice("relation")} if state.current else {"stated": _choice("stated")}
    if state.visiting:
        third["after_visit"] = _choice("after_visit")
    if not state.current:
        third["stated"]["instructions"] += " `앞 대화`와 `지금 고객 말`을 함께 본다."
    return json.dumps(shared, ensure_ascii=False, indent=1), {"category": category, **third, **common}


def judge(state: State, text: str, waits: tuple = judge_mod.LIVE_WAITS) -> dict:
    """모델 호출. 돌려주는 것: {질문: {choice, probabilities, confidence}}와 호출 정보. 실패하면 '대체 이유'가 있다."""
    m = judge_mod.models()["judge"]
    inp, questions = request(state, text)
    body = {"model": m["model"], "input": inp, "questions": questions}
    try:
        r = decision_top4.send(body, api=m["api"], waits=waits)
        ans = r["response"].get("answers") or {}
        if any(q not in ans for q in questions):
            raise RuntimeError("Decision 응답에 빠진 답이 있다")
        usage = r["response"].get("usage") or {}
        return {"answers": ans, "모델": m["model"], "초": r["초"], "입력": usage.get("total_input_tokens"), "출력": 0, "request": body}
    except (RuntimeError, OSError) as e:
        out = {"answers": None, "대체 이유": str(e)[:200], "request": body}
        if state.current:
            return {**out, "모델": "없음(담당 유지)", "초": 0.0, "입력": 0, "출력": 0, "답": state.current}
        f = judge_mod._fallback(text)
        return {**out, **{k: f[k] for k in ("모델", "초", "입력", "출력", "답")}}


CATCH = "제가 잘 못 들었을 수 있습니다. 어떤 일을 도와드릴지 다시 한 번 말씀해 주시겠어요?"


def unclear(state: State, text: str) -> dict | None:
    """무엇을 원하는지 알 수 없는 말인가. 상담원에게 넘기기 직전에만 부른다. 실패하면 None(그대로 넘긴다)."""
    m = judge_mod.models()["judge"]
    said = {"앞 대화": [f"{h['role']}: {h['text']}" for h in state.history[-cfg()["history_turns"]:]], "지금 고객 말": text}
    try:
        r = decision_top4.send({"model": m["model"], "input": json.dumps(said, ensure_ascii=False, indent=1), "questions": {"clear": _choice("clear")}}, api=m["api"], waits=judge_mod.LIVE_WAITS)
        p = _p(r["response"]["answers"], "clear", "unclear")
        return {"되묻기": p >= cfg()["clear"]["threshold"], "확률": p, "모델": m["model"], "초": r["초"], "입력": (r["response"].get("usage") or {}).get("total_input_tokens"), "출력": 0}
    except (RuntimeError, OSError, KeyError) as e:
        print("되물을지 판단하지 못함:", f"{type(e).__name__}: {e}"[:200], flush=True)
        return None


def _p(ans: dict, q: str, option: str) -> float:
    return float((ans[q].get("probabilities") or {}).get(option, 0.0))


def decide(state: State, j: dict) -> dict:
    """모델의 답과 상태로 다음 담당을 정한다. 모델을 부르지 않는 순수한 규칙이라 따로 시험할 수 있다.
    action: 담당(그 카테고리가 응대) | 되묻기 | 상담원"""
    c = cfg()
    if j["answers"] is None:
        return {"action": "담당", "category": j["답"], "reason": "판단 모델 실패", "urgency": "확인 필요", "확신도": None, "확률": {}}
    a, names = j["answers"], top4_kb.name_of()
    levels = {x["id"]: x["name"] for x in urgency_cfg()["levels"]}
    probs = {names[k]: v for k, v in (a["category"].get("probabilities") or {}).items()}
    cat, conf = names[a["category"]["choice"]], a["category"].get("confidence")
    out = {"action": "담당", "urgency": levels[a["urgency"]["choice"]], "확신도": conf, "확률": probs,
           "신호": {"사기 의심": _p(a, "fraud", "suspected"), "상담원 요청": _p(a, "human", "asks"), "사기 예방 질문": _p(a, "advice", "asks"),
                  **({"새 용건": _p(a, "relation", "new")} if "relation" in a else {"용건 드러남": _p(a, "stated", "said")})}}
    if "after_visit" in a:
        out["신호"]["예방 안내에 이어짐"] = _p(a, "after_visit", "follow")
    advice = _p(a, "advice", "asks") >= c["advice"]["threshold" if state.current else "threshold_first"]
    if _p(a, "fraud", "suspected") >= c["fraud"]["threshold"]:
        out.update(category="사기", reason="사기 의심")
    elif advice or ("after_visit" in a and _p(a, "after_visit", "follow") >= c["after_visit"]["threshold"]):
        out.update(category="사기", reason="사기 위험·예방 질문")
        if state.current not in (None, "사기"):
            out.update(visit=True, urgency="일반", reason=out["reason"] + f"(답한 뒤 {state.current}로 돌아감)")
    elif state.vague and "relation" in a and cat != state.current and (conf is None or conf >= c["ask_below"]):
        out.update(category=cat, reason="용건이 이제 드러남")
    elif "relation" in a and _p(a, "relation", "new") < c["relation"]["threshold"]:
        out.update(category=state.current, reason="이어지는 말")
    elif "relation" in a:
        out.update(category=cat, reason="새 용건" if cat != state.current else "새 용건(같은 담당)")
    elif _p(a, "stated", "said") < c["stated"]["threshold"]:
        out.update(category=None if not state.asked else "일반", reason="용건이 드러나지 않음")
    else:
        out.update(category=cat, reason="첫 분류")
        if conf is not None and conf < c["ask_below"] and not state.asked:
            out.update(category=None, reason="카테고리가 애매함", 후보=sorted(probs, key=probs.get, reverse=True)[:2])
    if out["category"] is None:
        out["action"] = "되묻기"
    if _p(a, "human", "asks") >= c["human"]["threshold"]:
        out.update(action="상담원", category=out["category"] or "일반", reason=out["reason"] + ", 상담원 요청")
    return out


def ask_text(d: dict) -> str:
    """되묻는 말. 정해진 문장만 쓴다."""
    if d.get("후보"):
        a, b = d["후보"]
        return f"{a} 관련 문의이신가요, 아니면 {b} 관련 문의이신가요? 다른 일이면 편하게 말씀해 주세요."
    return "네, 고객님. 어떤 일로 전화하셨는지 편하게 말씀해 주세요."


def apply(state: State, text: str, d: dict) -> None:
    """고객 말과 판단 결과를 상태에 적는다. 상담 쪽 답은 부르는 쪽에서 add_reply로 적는다."""
    state.history.append({"role": "고객", "text": text})
    state.visiting = d["category"] if d.get("visit") and d["action"] == "담당" else None
    if d["action"] == "되묻기":
        state.asked = True
    elif d.get("visit"):
        state.visited.append(f"{d['category']}(잠깐)")
    elif d.get("check") == "확인 중":
        if not state.checking:
            state.checking = {"back": d["back"], "urgency": state.urgency}
            state.visited.append("사기(확인 중)")
        state.current = "사기"
    elif d.get("check") == "본인 거래":   # 사기 표시를 풀고 확인하기 전으로 돌아간다
        state.urgency, state.checking = state.checking["urgency"], None
        state.current = d["category"]
        state.visited.append(d["category"])
    elif d["category"] == "사기" and state.checking:
        confirm(state)
    elif d["category"] != state.current:
        state.current = d["category"]
        state.visited.append(d["category"])
    if d["action"] != "되묻기" and not d.get("visit"):
        why = d.get("reason", "")
        state.vague = why.startswith("용건이 드러나지 않음") or state.vague and why.startswith(("이어지는 말", "마무리"))
    state.urgency = min(state.urgency, d["urgency"], key=URGENCY_ORDER.index)


def confirm(state: State) -> None:
    """본인 거래로 확인되지 않음. 이 상담에서는 끝까지 사기 의심으로 다룬다."""
    state.current, state.checking, state.urgency = "사기", None, "긴급"
    state.visited.append("사기")


def add_reply(state: State, text: str) -> None:
    state.history.append({"role": "상담", "text": text})
