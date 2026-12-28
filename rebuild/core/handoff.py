"""상담원 인계(모듈 F): 상담원에게 넘기는 상담의 요약. AI가 쓰지 않고 기록에 있는 것만 옮긴다.

연결하는 까닭은 말마다 agent.py가 기록에 적는다("연결 까닭"). 여기서는 기록을 모아 상담원이 볼 칸으로 나누기만 한다.
기록에는 가린 말만 있고 조회한 이름·금액은 처음부터 남지 않으므로(task.Result.safe) 이 요약에도 들어가지 않는다.
고객이 직접 말한 금액·날짜는 고객 말 그대로 보인다.
"""

ASKED = "고객이 상담원 연결을 요청함"
PART = "일부만 답하고 나머지는 상담원 확인이 필요하다고 안내함"
OLD = "기록 없음(인계 기능을 만들기 전의 상담)"


def why(t: dict) -> str | None:
    """이 말에서 상담원에게 넘긴 까닭. 넘기지 않았으면 None."""
    if "연결 까닭" in t:
        return t["연결 까닭"]
    return OLD if t.get("처리") == "상담원" or t.get("상담원 연결") == "즉시" else None


def build(turns: list[dict]) -> dict | None:
    """상담 하나의 기록(history.read의 '말') → 인계 내용. 상담원에게 넘기지 않은 상담이면 None."""
    handed = [t for t in turns if why(t)]
    if not handed:
        return None
    last, state = handed[-1], turns[-1]["상태"]
    checked = [t for t in turns if t.get("본인 확인")]
    known = any("본인 확인" in t for t in turns)
    failed = max((t.get("틀린 횟수") or 0 for t in turns), default=0)
    identity = (f"마침 ({checked[0]['시각'][11:16]})" if checked else "기록 없음" if not known else f"하지 못함 (틀린 횟수 {failed}번)" if failed else "하지 않음")
    left = [t for t in turns if t.get("일부만 답함") or why(t) not in (None, ASKED)]   # 상담원을 바꿔 달라는 말은 질문이 아니다
    done = [t for t in turns if t.get("처리한 일")]
    return {
        "은행": next((t["은행"] for t in reversed(turns) if t.get("은행")), None), "담당": state["current"], "긴급도": state["urgency"],
        "까닭": list(dict.fromkeys(why(t) for t in reversed(handed))), "연결한 시각": last["시각"], "본인 확인": identity,
        "고객 말": [t["고객"] for t in turns if t["고객"] and not t["고객"].startswith("(")],
        "처리한 일": [t["처리한 일"] for t in done],
        "안내한 내용": [{"질문": t["고객"], "안내": t["상담"], "근거": len(t["쓴 사실"])} for t in turns if t.get("쓴 사실") or t.get("처리") == "안내"],
        "남은 질문": [{"질문": f"{t.get('업무 이름') or '업무'} (본인 확인 창에서 멈춤)" if t["고객"].startswith("(") else t["고객"], "까닭": why(t) if why(t) not in (None, ASKED) else PART, "일부 안내": bool(t.get("쓴 사실"))} for t in left],
    }
