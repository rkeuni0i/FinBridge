"""사기 담당의 '확인 필요' 단계: 모르는 출금·대출 → 본인 확인 → 조회 → 본인 거래인지 묻기 → 풀기 또는 상담원.

모델은 고객 말이 어느 경우인지 고를 때만 쓴다. 조회와 안내 문장은 정해진 규칙이고, 조회한 내용은 모델과 기록에 남기지 않는다(Result.safe).
확인하는 동안(turn.State.checking)에는 조회만 되고 변경은 막힌다(task.blocked).

    .venv/Scripts/python.exe rebuild/core/fraud_check.py     문장과 근거 검사
"""
import json
import sys
from functools import lru_cache
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_kb  # noqa: E402
import task  # noqa: E402
from task import SHOW, Result, Work  # noqa: E402

STAGE = "확인"   # 조회한 것을 읽어 주고 본인 것인지 답을 기다리는 단계


@lru_cache
def cfg() -> dict:
    return yaml.safe_load((task.ROOT / "kb" / "fraud_check.yaml").read_text(encoding="utf-8"))


@lru_cache
def _facts() -> dict:
    """사실 번호 → 화면에 근거로 보여 줄 사실."""
    return {f"{e['id']}.{i}": {"id": f"{e['id']}.{i}", "entry": e["id"], "title": e["title"], "handoff": e["handoff"], "from": "사기", **f}
            for e in agent_kb.load("사기")["entries"] for i, f in enumerate(e["facts"], 1) if not f.get("internal")}


def facts(ids: list[str]) -> list[dict]:
    return [_facts()[i] for i in ids]


def judge(which: str, text: str, history: list[dict]) -> dict:
    """which: start | progress. 확률이 기준보다 낮으면 start는 other, progress는 unclear. 모델이 실패하면 '실패'가 있다."""
    c = cfg()[which]
    inp = json.dumps({"앞 대화": [f"{h['role']}: {h['text']}" for h in history[-6:]], "지금 고객 말": text}, ensure_ascii=False, indent=1) if history else text
    body = {"model": task.judge_mod.models()["judge"]["model"], "input": inp, "questions": {"check": {
        "type": "choice", "instructions": c["question"] + (" `지금 고객 말`을 판단한다. `앞 대화`는 뜻을 이해하는 데만 쓴다." if history else ""), "criteria": c["options"]}}}
    none = "other" if which == "start" else "unclear"
    try:
        r = task.decision_top4.send(body, api=task.judge_mod.models()["judge"]["api"], waits=task.judge_mod.LIVE_WAITS)
        a = r["response"]["answers"]["check"]
    except (RuntimeError, OSError, KeyError) as e:
        return {"질문": which, "고름": none, "확률": {}, "모델": body["model"], "초": 0.0, "입력": 0, "출력": 0, "실패": str(e)[:200], "request": body}
    p = a.get("probabilities") or {}
    need = c["threshold_mine"] if a["choice"] == "mine" else c["threshold"]
    return {"질문": which, "고름": a["choice"] if p.get(a["choice"], 0.0) >= need else none, "확률": p, "모델": body["model"], "초": r["초"],
            "입력": (r["response"].get("usage") or {}).get("total_input_tokens"), "출력": 0, "request": body}


def working(work: Work) -> bool:
    return work.task in cfg()["kinds"]


def begin(work: Work, state, kind: str, text: str, bank) -> Result:
    """kind: withdrawal | loan"""
    work.stop()
    name = f"check_{kind}"
    k = cfg()["kinds"][name]
    lookup = {"check_withdrawal": "history", "check_loan": "loan_check"}[name]
    if task.case(work.bank, lookup)["how"] != "전화" or work.fails >= task.MAX_FAILS:   # 조회할 수 없으면 확인할 방법이 없다
        return hand_over(work, name)
    work.task, work.hint = name, task.read_hint(text)
    r = task._run(work, state, bank)
    r.reply, r.safe = f"{k['intro']}\n\n{r.reply}", f"{k['intro']} {r.record}"
    r.facts = [*facts(k.get("intro_facts", [])), *r.facts]
    return r


def hand_over(work: Work, name: str, head: str = "", safe: str = "") -> Result:
    """본인 것으로 확인되지 않음: 정해진 안내를 하고 상담원에게 넘긴다."""
    k = cfg()["kinds"][name]
    said = facts(k["facts"])
    work.stop()
    tail = f"{k['not_mine']} " + " ".join(f["say"] for f in said)
    return Result(f"{head} {tail}".strip(), safe=f"{safe} {tail}".strip(), action="상담원", facts=said, why=f"본인 거래로 확인되지 않음: {k['name']}")


def remind(work: Work) -> Result:
    return Result(cfg()["kinds"][work.task]["ask_again"]) if work.stage == STAGE else task.remind(work, "")


def follow(work: Work, state, picked: str, text: str, bank) -> tuple[str, Result | None]:
    """확인하는 동안 온 말. 돌려주는 것: (확인 중 | 본인 거래 | 상담원 | 위험 | 질문, 결과). 위험·질문은 사기 지식베이스가 답한다."""
    name, k = work.task, cfg()["kinds"][work.task]
    if picked == "danger":
        work.stop()
        return "위험", None
    if picked == "mine":
        work.stop()
        back = state.checking["back"]
        again = "" if state.visited[0].startswith("사기") else f"{back} 문의로 돌아가 도와드리겠습니다. "   # 하던 상담이 있었을 때만
        return "본인 거래", Result(f"{k['mine']} {again}더 필요하신 일이 있으면 말씀해 주세요.", facts=facts(k["mine_facts"]))
    if picked == "quit" or picked == "not_mine" and work.stage == STAGE:
        return "상담원", hand_over(work, name)
    if picked == "ask":
        return "질문", None
    if hint := task.read_hint(text):   # 날짜나 금액을 말했으면 그것으로 찾는다
        work.hint = hint if work.stage == STAGE else {**work.hint, **hint}
        if work.stage == STAGE:
            return "확인 중", task._run(work, state, bank)
    if work.stage == STAGE:
        work.unsure += 1
        if work.unsure > 1:   # 두 번 물어도 분명하지 않으면 확인되지 않은 것으로 본다
            return "상담원", hand_over(work, name)
    return "확인 중", remind(work)


# ---------------------------------------------------------------- 조회
def _withdrawal(work: Work, bank, head: str) -> Result:
    rows, hint = [r for r in bank.history(work.customer) if r["type"] != "입금"], work.hint
    if not rows:
        return hand_over(work, work.task, head + " 최근 출금 내역이 조회되지 않습니다.", "본인 확인을 마치고 출금 내역을 조회함.")
    hit = [r for r in rows if r["amount"] == hint.get("amount", r["amount"]) and r["date"] == hint.get("date", r["date"])]
    shown = (hit or rows)[:SHOW]
    more = len(hit or rows) - len(shown)
    head += " 말씀하신 날짜나 금액과 맞는 출금은 없어 최근 출금을 안내해 드립니다." if not hit else "" if hint else " 최근 출금 내역입니다."
    lines = [f"{r['date'].month}월 {r['date'].day}일 {r['time']}, {r['account']}에서 {r['type']} {r['amount']:,}원, {r['name']}." for r in shown]
    work.stage = STAGE
    return Result(head + "\n" + "\n".join(lines) + (f"\n그 밖에 {more}건이 더 있습니다. 날짜나 금액을 말씀해 주시면 찾아 드리겠습니다." if more else "")
                  + "\n말씀하신 출금이 이 가운데 있나요? 자동이체로 나갔거나 가족이 쓴 돈일 수도 있으니 천천히 보시고, 아는 거래인지 모르는 거래인지 말씀해 주세요.",
                  safe=f"본인 확인을 마치고 출금 내역 {len(shown)}건을 읽어 준 뒤, 고객이 아는 거래인지 모르는 거래인지 물음")


def _loan(work: Work, bank, head: str) -> Result:
    loans = bank.loans(work.customer)
    if not loans:
        return hand_over(work, work.task, head + " 이 은행에는 고객님 이름으로 된 대출이 조회되지 않습니다. 다만 다른 금융회사의 대출은 여기서 보이지 않아, 대출이 전혀 없다고 말씀드릴 수는 없습니다.",
                         "본인 확인을 마치고 대출을 조회함.")
    if len(loans) > task.MAX_LOANS:
        return hand_over(work, work.task, head + f" 대출이 {task.MAX_LOANS}건을 넘어 여기서 하나씩 확인해 드리기 어렵습니다.", "본인 확인을 마치고 대출을 조회함.")
    work.stage = STAGE
    return Result(f"{head} 이 은행에 고객님 이름으로 된 대출은 {len(loans)}건입니다.\n" + "\n".join(f"{i}번, {task.loan_name(x)}" for i, x in enumerate(loans, 1))
                  + "\n들으신 대출이 이 가운데 있나요? 본인이 받으신 대출인지, 모르는 대출인지 말씀해 주세요.",
                  safe="본인 확인을 마치고 이 은행의 대출 목록을 읽어 준 뒤, 본인이 받은 대출인지 모르는 대출인지 물음")


task.EXTRA.update({"check_withdrawal": (cfg()["kinds"]["check_withdrawal"], _withdrawal), "check_loan": (cfg()["kinds"]["check_loan"], _loan)})


def check() -> list[str]:
    c = cfg()
    return [f"{n}: 사기 지식베이스에 없는 사실 {i}" for n, k in c["kinds"].items() for i in [*k["facts"], *k["mine_facts"], *k.get("intro_facts", [])] if i not in _facts()]


if __name__ == "__main__":
    bad = [*check(), *agent_kb.check()]
    print("\n".join(bad) or "문제 없음")
    raise SystemExit(bool(bad))
