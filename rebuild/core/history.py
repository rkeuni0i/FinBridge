"""대화 기록. DB의 talks(상담 하나에 한 줄)와 turns(말 한 번에 한 줄)에 둔다. 가린 말만 저장한다."""
import json
import re
from datetime import datetime

import db
import handoff


def _id(sid: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9-]{8,64}", sid):
        raise ValueError("상담 번호가 잘못됨")
    return sid


def _clean(x):
    """PostgreSQL이 받지 않는 글자(NUL, 짝이 없는 대리 문자)를 뺀다."""
    if isinstance(x, str):
        return x.replace("\0", "").encode("utf-8", "replace").decode("utf-8")
    if isinstance(x, dict):
        return {_clean(k): _clean(v) for k, v in x.items()}
    return [_clean(v) for v in x] if isinstance(x, (list, tuple)) else x


def put(c, sid: str, turn: dict) -> None:
    turn = _clean({"시각": datetime.now().isoformat(timespec="seconds"), **turn})
    c.execute("insert into talks values (%s, %s, %s, %s) on conflict (id) do update set last = excluded.last, bank = coalesce(excluded.bank, talks.bank)",
              (_id(sid), turn.get("은행"), turn["시각"], turn["시각"]))
    c.execute("insert into turns (talk_id, at, customer, agent, category, handoff, data) values (%s, %s, %s, %s, %s, %s, %s)",
              (sid, turn["시각"], turn.get("고객"), turn.get("상담"), turn.get("담당"), turn.get("연결 까닭"), json.dumps(turn, ensure_ascii=False)))


def save(sid: str, turn: dict) -> None:
    with db.conn() as c:
        put(c, sid, turn)


def read(sid: str) -> dict:
    with db.conn() as c:
        rows = c.execute("select data from turns where talk_id = %s order by id", (_id(sid),)).fetchall()
    if not rows:
        raise KeyError(sid)
    return {"id": sid, "말": [r[0] for r in rows]}


def listing() -> list[dict]:
    """최근 상담부터."""
    with db.conn() as c:
        rows = c.execute("select talk_id, json_agg(data order by id) from turns group by talk_id").fetchall()
    out = [{"id": sid, "시작": t[0]["시각"], "마지막": t[-1]["시각"], "첫말": t[0]["고객"], "말 수": sum(bool(x["고객"]) for x in t),
            "담당": t[-1]["상태"]["visited"], "긴급도": t[-1]["상태"]["urgency"], "비용": sum(x["비용"] or 0 for x in t),
            "상담원": any(handoff.why(x) for x in t)} for sid, t in rows]
    return sorted(out, key=lambda x: x["마지막"], reverse=True)
