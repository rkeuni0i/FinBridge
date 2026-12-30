"""한 번만: 파일로 저장해 둔 은행 문서, 상담 기록, 상담 상태, 본인 확인 틀린 횟수를 DB로 옮기고 원래 파일과 같은지 대조한다.
파일은 고치거나 지우지 않는다. 다시 실행해도 이미 옮긴 상담은 두 번 넣지 않는다. 8766 서버를 끈 뒤에 실행한다.

    .venv/Scripts/python.exe -X utf8 rebuild/db_move.py
"""
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "rebuild" / x) for x in ("core", "bank")]
import bank  # noqa: E402
import db  # noqa: E402
import docs  # noqa: E402
import history  # noqa: E402

DATA = ROOT / "data" / "rebuild"


def documents(field: str) -> list[str]:
    n, parts = docs.sync(field)
    print(f"{field} 문서 {n}건, 조각 {parts}개")
    src, bad = docs.FOLDER[field], []
    rows = json.loads((src / "index.json").read_text(encoding="utf-8"))
    if docs.index(field) != rows:
        bad.append(f"{field} 목록이 다름")
    for r in rows:
        f = src / "text" / f"{r['id']}.txt"
        if docs.body(r["id"]) != (f.read_text(encoding="utf-8") if f.exists() else ""):
            bad.append(f"본문이 다름: {r['id']}")
    if field in docs.SRC:
        want = [(f"{r['id']}.{i}", t) for r in rows if (src / "text" / f"{r['id']}.txt").exists()
                for i, t in enumerate(docs.split((src / "text" / f"{r['id']}.txt").read_text(encoding="utf-8")), 1)]
        if [(c["id"], c["text"]) for c in docs.chunks(field)] != want:
            bad.append("조각이 다름")
        old = DATA / "index" / f"{field}.npz"
        if old.exists():
            with np.load(old) as z:
                have = dict(zip(z["keys"].tolist(), z["vectors"]))
            with db.conn() as c:
                keys = [k for k, in c.execute("select p.key from pieces p join documents d on d.id = p.doc_id where d.field = %s order by d.seq, p.n", (field,)).fetchall()]
            same = sum(k in have and np.array_equal(v, have[k]) for k, v in zip(keys, docs.vectors(field)))
            print(f"  검색용 숫자값: {len(keys)}개 가운데 {same}개가 원래 값과 같음")
            if same != len(keys):
                bad.append("검색용 숫자값이 다름")
    return bad


def talks() -> list[str]:
    bad, moved, said, files = [], 0, 0, sorted((DATA / "conversations").glob("*.jsonl"))
    with db.conn() as c:
        have = {i for i, in c.execute("select id from talks").fetchall()}
    for f in files:
        rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x]
        if f.stem not in have and rows:
            with db.conn() as c:   # 상담 하나는 통째로 들어가거나 아예 안 들어간다
                for r in rows:
                    history.put(c, f.stem, r)
            moved += 1
        said += len(rows)
        if rows and history.read(f.stem)["말"][:len(rows)] != rows:
            bad.append(f"상담이 다름: {f.stem}")
    print(f"상담 {len(files)}건(말 {said}개), 새로 옮긴 것 {moved}건")
    return bad


def state() -> list[str]:
    f, bad = DATA / "live.json", []
    rows = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    with db.conn() as c:
        for k, r in rows.items():
            c.execute("insert into live values (%s, %s, %s, %s) on conflict do nothing", (k, r["상태"], r["마지막"], json.dumps(r, ensure_ascii=False)))
        got = dict(c.execute("select talk_id, data from live").fetchall())
    if any(k not in got for k in rows):
        bad.append("상담 상태가 빠짐")
    old = DATA / "bank" / "attempts.sqlite"
    tries = sqlite3.connect(f"file:{old.as_posix()}?mode=ro", uri=True).execute("select who, fails, last from attempts").fetchall() if old.exists() else []
    with db.conn() as c:
        for r in tries:
            c.execute("insert into attempts values (%s, %s, %s) on conflict do nothing", r)
    print(f"상담 상태 {len(rows)}건, 본인 확인 틀린 횟수 {len(tries)}건")
    seed, now = bank.VirtualBank().customers, bank.bank().customers
    if [{**p, "loans": p.get("loans", [])} for p in seed] != now:
        bad.append("가상 고객이 처음 값과 다름(이체 한도를 낮췄으면 정상)")
    print(f"가상 고객 {len(now)}명, 계좌 {sum(len(p['accounts']) for p in now)}개")
    return bad


if __name__ == "__main__":
    bad = [*documents("대출"), *documents("사기"), *talks(), *state()]
    print("대조:", "\n".join(bad) or "원래 파일과 모두 같음")
    db.close()
    sys.exit(bool(bad))
