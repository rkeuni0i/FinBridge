"""실시간 상담함: 고객 페이지에서 열린 상담이 지금 누구 차례인지. 고객 페이지와 상담원 페이지가 함께 본다.

상태: AI(AI가 상담) → 대기(AI가 상담원에게 넘김) → 상담원(상담원이 받음) → AI(상담원이 마침)
대화 내용은 history.py의 기록에만 있고, 여기(DB의 live 표)에는 상태와 시각만 저장한다. 고객에게 보낼 상담원의 말은 메모리에만 둔다.
"""
import json
import threading
import time
from datetime import datetime

import db

KEEP_HOURS = 24      # 이보다 오래된 상담은 상담 현황에서만 본다
QUIET_SECONDS = 600  # 고객 말이 이만큼 없으면 끝난 상담으로 본다
_cond = threading.Condition()
_rows: dict[str, dict] | None = None
_box: dict[str, list[dict]] = {}   # 고객 페이지로 보낼 것
_open: dict[str, int] = {}         # 고객 페이지가 연결된 수
_version, _news = 0, "list"


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _all() -> dict[str, dict]:
    global _rows
    if _rows is None:
        with db.conn() as c:
            _rows = dict(c.execute("select talk_id, data from live order by last").fetchall())
    return _rows


def _changed(news: str = "list", save: bool = True) -> None:
    """_cond를 잡은 채로 부른다."""
    global _version, _news
    _version, _news = _version + 1, news
    if save:
        old = datetime.fromtimestamp(time.time() - KEEP_HOURS * 3600).isoformat(timespec="seconds")
        for k in [k for k, r in _all().items() if r["마지막"] < old]:
            del _all()[k]
            _box.pop(k, None)
        with db.conn() as c:
            c.execute("delete from live where last < %s", (old,))
            c.cursor().executemany("insert into live values (%s, %s, %s, %s) on conflict (talk_id) do update set status = excluded.status, last = excluded.last, data = excluded.data where live.data::text <> excluded.data::text",
                                   [(k, r["상태"], r["마지막"], json.dumps(r, ensure_ascii=False)) for k, r in _all().items()])
    _cond.notify_all()


def status(sid: str) -> str | None:
    with _cond:
        return _all().get(sid, {}).get("상태")


def said(sid: str, handed: bool = False) -> None:
    """고객이 말했고 답까지 끝났다. handed: 이번 답에서 상담원에게 넘겼다."""
    with _cond:
        r = _all().setdefault(sid, {"상태": "AI", "시작": now(), "넘어온 때": None, "받은 때": None, "끝난 때": None})
        r["마지막"] = now()
        if handed and r["상태"] == "AI":
            r.update({"상태": "대기", "넘어온 때": now(), "받은 때": None, "끝난 때": None})
        _changed()


def accept(sid: str) -> bool:
    """상담원이 받는다. 이미 받은 상담이면 False."""
    with _cond:
        r = _all().get(sid)
        if r is None:
            raise KeyError(sid)
        if r["상태"] == "상담원":
            return False
        r.update({"상태": "상담원", "받은 때": now(), "넘어온 때": r["넘어온 때"] or now(), "끝난 때": None})
        _box.setdefault(sid, []).append({"kind": "join"})
        _changed()
        return True


def tell(sid: str, text: str, view: dict | None = None) -> None:
    """view: 글 아래에 보여 줄 화면 조각(A2UI)."""
    with _cond:
        if _all().get(sid, {}).get("상태") != "상담원":
            raise ValueError("먼저 상담을 받아야 답장할 수 있습니다")
        _box.setdefault(sid, []).append({"kind": "msg", "text": text, **({"화면": view} if view else {})})
        _all()[sid]["마지막"] = now()
        _changed()


def ring(sid: str) -> None:
    """상담원이 음성 통화를 청했다."""
    with _cond:
        _box.setdefault(sid, []).append({"kind": "call"})
        _changed(save=False)


def finish(sid: str, handed: str | None = None, reply: dict | None = None) -> None:
    """상담원이 마친다. handed: AI에게 맡긴 업무 이름, reply: 고객 페이지에 바로 보여 줄 AI의 답."""
    with _cond:
        r = _all().get(sid)
        if r is None or r["상태"] != "상담원":
            raise ValueError("상담 중인 상담이 아닙니다")
        r.update({"상태": "AI", "끝난 때": now()})
        _box.setdefault(sid, []).append({"kind": "end", **({"맡김": handed} if handed else {})})
        if reply:
            _box[sid].append({"kind": "ai", **reply})
            r["마지막"] = now()
        _changed()


def notify(news: str = "list") -> None:
    with _cond:
        _changed(news, save=False)


def connect(sid: str, step: int) -> None:
    """고객 페이지가 연결되거나(+1) 끊어졌다(-1)."""
    with _cond:
        _open[sid] = _open.get(sid, 0) + step
        if _open[sid] <= 0:
            del _open[sid]
        _changed(save=False)


def rows() -> dict[str, dict]:
    with _cond:
        quiet = datetime.fromtimestamp(time.time() - QUIET_SECONDS).isoformat(timespec="seconds")
        return {k: {**r, "접속": k in _open, "진행": k in _open and r["마지막"] >= quiet} for k, r in _all().items()}


def customer_news(sid: str, after: int, wait: float = 5) -> list[tuple[int, dict]]:
    """after번 뒤에 온 것. 없으면 wait초까지 기다린다."""
    with _cond:
        if len(_box.get(sid, [])) <= after:
            _cond.wait(wait)
        return list(enumerate(_box.get(sid, []), 1))[after:]


def sent(sid: str) -> int:
    with _cond:
        return len(_box.get(sid, []))


def staff_news(seen: int, wait: float = 5) -> tuple[int, str]:
    with _cond:
        if _version <= seen:
            _cond.wait(wait)
        return _version, _news
