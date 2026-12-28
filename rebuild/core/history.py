"""대화 기록. 상담 하나가 data/rebuild/conversations/의 파일 하나(한 줄에 말 한 번)다. 가린 말만 저장한다."""
import json
import re
from datetime import datetime
from pathlib import Path

import handoff

DIR = Path(__file__).resolve().parents[2] / "data" / "rebuild" / "conversations"


def path(sid: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9-]{8,64}", sid):
        raise ValueError("상담 번호가 잘못됨")
    return DIR / f"{sid}.jsonl"


def save(sid: str, turn: dict) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    with path(sid).open("a", encoding="utf-8") as f:
        f.write(json.dumps({"시각": datetime.now().isoformat(timespec="seconds"), **turn}, ensure_ascii=False) + "\n")


def read(sid: str) -> dict:
    p = path(sid)
    if not p.exists():
        raise KeyError(sid)
    return {"id": sid, "말": [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x]}


def listing() -> list[dict]:
    """최근 상담부터."""
    out = []
    for p in DIR.glob("*.jsonl"):
        t = read(p.stem)["말"]
        out.append({"id": p.stem, "시작": t[0]["시각"], "마지막": t[-1]["시각"], "첫말": t[0]["고객"], "말 수": sum(bool(x["고객"]) for x in t),
                    "담당": t[-1]["상태"]["visited"], "긴급도": t[-1]["상태"]["urgency"], "비용": sum(x["비용"] or 0 for x in t),
                    "상담원": any(handoff.why(x) for x in t)})
    return sorted(out, key=lambda x: x["마지막"], reverse=True)
