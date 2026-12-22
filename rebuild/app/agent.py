"""상담 에이전트 시험 화면(판단 → 하위 에이전트 답변). 기본 라이브러리 HTTP 서버.

    .venv/Scripts/python.exe rebuild/app/agent.py                     # http://127.0.0.1:8766, Gemini는 models.yaml대로
    .venv/Scripts/python.exe rebuild/app/agent.py --gemini-api dev    # Gemini를 GEMINI_API_KEY로 부른다(로그인 만료 때)

흐름 (고객 말 하나마다)
1. 입력 보호: 개인정보를 가린다(rebuild/core/protect.py). 이 뒤로는 가린 말만 모델에 보내고 기록한다.
2. 상위 판단: Decision 2가 카테고리·사기 의심·긴급도·새 용건·상담원 요청을 한 번에 판단한다(rebuild/core/turn.py).
   담당을 기억해 이어지는 말은 담당을 유지하고, 사기 의심은 언제든 먼저 보내고, 모르면 한 번만 되묻는다.
   대화 상태는 서버에 상담 번호(session)별로 둔다. 서버를 다시 켜면 상태는 사라지고 기록만 남는다.
3. 답변: 담당마다 자기 지식베이스(rebuild/kb/<담당>.yaml, core/agent_kb.py)의 사실만 써서 Gemini 3.8 Flash가 답한다.
   사기 위험·예방만 묻는 말은 사기 담당이 답하고 원래 담당으로 돌아간다.
   Decision은 글을 쓰지 못해서 답변 모델은 고를 수 없다(models.yaml의 answer).
   Gemini를 부르는 방식은 models.yaml answer.api(vertex 기본 | dev)로 정한다.
   항목이 비어 있는 담당(지금은 일반·대출·카드)은 답을 만들지 않고 상담원 연결 안내만 한다.
4. 기록: 끝난 말마다 가린 대화를 data/rebuild/conversations/에 저장한다(core/history.py).

- 질문 여러 개 나누기(multi_intent.py)는 아직 붙이지 않았다(4단계).
- Google Cloud 로그인(ADC)이 만료되면 화면의 'Google 로그인' 버튼이 서버에서 gcloud auth application-default login을
  실행한다. gcloud가 기본 브라우저에 Google 로그인 창을 열고, 로그인이 끝나면 화면이 알아채서 이어서 쓸 수 있다.
- 키는 Windows 사용자 환경 변수에서 먼저 읽고, 없으면 이 프로세스의 환경 변수를 쓴다(값을 출력하지 않는다).
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
APP = Path(__file__).resolve().parent
SRC = ROOT / "docs" / "fraud_sources"
sys.path.insert(0, str(ROOT / "rebuild" / "eval"))
sys.path.insert(0, str(ROOT / "rebuild"))
sys.path.insert(0, str(ROOT / "rebuild" / "core"))
sys.path.insert(0, str(ROOT / "docs" / "structure"))

KEYS = ("GEMINI_API_KEY", "GOOGLE_CLOUD_PROJECT")


def load_user_env() -> None:
    if os.name != "nt":
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
        for name in KEYS:   # 사용자 환경 변수가 우선이다(앱 프로세스에는 바꾸기 전 키가 남아 있을 수 있다)
            try:
                os.environ[name] = winreg.QueryValueEx(k, name)[0]
            except FileNotFoundError:
                pass


load_user_env()
import agent_kb  # noqa: E402
import decision_top4  # noqa: E402
import fraud_kb  # noqa: E402
import history  # noqa: E402
import judge as judge_mod  # noqa: E402
import make as structure  # noqa: E402  docs/structure/make.py
import plan as structure_plan  # noqa: E402  docs/structure/plan.py (제안)
import run_top4  # noqa: E402
import top4_kb  # noqa: E402
import turn  # noqa: E402
from protect import protect  # noqa: E402

# 100만 토큰당 달러. Gemini 3.8 Flash는 2026-12-31까지 할인가(이후 1.50 / 7.50). Decision 2는 입력만 계산한다.
PRICE = {"gemini-3.8-flash": (0.75, 3.75) if date.today() <= date(2026, 12, 31) else (1.50, 7.50),
         "gemini-decision-2": (0.10, 0.0)}
HANDOFF_ORDER = ["즉시", "안내 후", "없음"]


def cost(model: str, tin, tout) -> float | None:
    if model not in PRICE or tin is None:
        return None
    pin, pout = PRICE[model]
    return (tin * pin + (tout or 0) * pout) / 1e6


# ---------------------------------------------------------------- Gemini 3.8 Flash
_clients = {}
GEMINI_API_OVERRIDE = None   # 실행할 때 --gemini-api로 정하면 models.yaml보다 우선


def gemini_api() -> str:
    """models.yaml answer.api: vertex(gcloud 로그인, 성능을 잰 경로) | dev(GEMINI_API_KEY). 판단·답변 둘 다 이 값을 쓴다."""
    return GEMINI_API_OVERRIDE or judge_mod.models()["answer"].get("api", "vertex")


def gemini(system: str, contents: str, max_tokens: int, schema: dict | None = None) -> dict:
    from google import genai
    from google.genai import types
    api = gemini_api()
    if api not in _clients:
        _clients[api] = (genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location="global")
                         if api == "vertex" else genai.Client(api_key=os.environ["GEMINI_API_KEY"]))
    extra = {"response_mime_type": "application/json", "response_schema": schema} if schema else {}
    config = types.GenerateContentConfig(system_instruction=system, temperature=0, max_output_tokens=max_tokens,
                                         thinking_config=types.ThinkingConfig(thinking_level="LOW"), **extra)
    model = judge_mod.models()["answer"]["model"]
    start = time.perf_counter()
    r = _clients[api].models.generate_content(model=model, contents=contents, config=config)
    u = r.usage_metadata
    return {"text": (r.text or "").strip(), "초": time.perf_counter() - start, "입력": u.prompt_token_count,
            "출력": (u.candidates_token_count or 0) + (u.thoughts_token_count or 0), "모델": model, "api": api}


# ---------------------------------------------------------------- Google Cloud 로그인(ADC)
LOGIN_LIMIT = 600   # 로그인 창을 연 뒤 이만큼(초) 지나도 끝나지 않으면 다음 요청 때 새로 연다
_login = {"proc": None, "url": None, "lines": [], "exit": None, "started": None}
_login_lock = threading.Lock()


def is_auth_error(e: Exception) -> bool:
    from google.auth import exceptions as gae
    msg = str(e)
    return isinstance(e, (gae.RefreshError, gae.DefaultCredentialsError)) or "Reauthentication" in msg \
        or "application-default login" in msg


def adc_status() -> dict:
    """ADC로 토큰을 실제로 받아 본다(몇 초 걸릴 수 있다)."""
    import google.auth
    from google.auth.transport.requests import Request
    try:
        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        creds.refresh(Request())
        return {"ok": True}
    except Exception as e:  # 로그인 안 됨·만료·네트워크 오류를 그대로 보여 준다
        return {"ok": False, "auth": is_auth_error(e), "error": f"{type(e).__name__}: {str(e)[:300]}"}


def reset_auth_caches() -> None:
    """새로 로그인한 뒤 예전 자격 증명을 쥔 클라이언트를 버린다."""
    _clients.pop("vertex", None)
    decision_top4._token.update(value=None, until=0.0)
    run_top4._gemini = None


def login_state() -> dict:
    p = _login["proc"]
    return {"running": bool(p and p.poll() is None), "url": _login["url"], "exit": _login["exit"],
            "tail": [l for l in _login["lines"] if l.strip()][-6:], "started": _login["started"]}


def _read_login(proc: subprocess.Popen) -> None:
    for line in proc.stdout:
        line = line.rstrip()
        _login["lines"].append(line)
        m = re.search(r"https://accounts\.google\.com/\S+", line)
        if m and not _login["url"]:
            _login["url"] = m.group(0)
    _login["exit"] = proc.wait()
    if _login["exit"] == 0:
        reset_auth_caches()


def start_login() -> dict:
    """gcloud auth application-default login을 실행한다. gcloud가 기본 브라우저에 Google 로그인 창을 연다."""
    with _login_lock:
        p = _login["proc"]
        if p and p.poll() is None:
            if time.time() - _login["started"] < LOGIN_LIMIT:
                return login_state()
            p.kill()
        g = shutil.which("gcloud")
        if not g:
            raise RuntimeError("gcloud를 찾지 못했습니다(Google Cloud SDK 설치·PATH 확인)")
        proc = subprocess.Popen([g, "auth", "application-default", "login"], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                                errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        _login.update(proc=proc, url=None, lines=[], exit=None, started=time.time())
        threading.Thread(target=_read_login, args=(proc,), daemon=True).start()
        return login_state()


def cancel_login() -> dict:
    with _login_lock:
        p = _login["proc"]
        if p and p.poll() is None:
            p.kill()
        return login_state()


# ---------------------------------------------------------------- 대화 상태
MAX_SESSIONS = 200
_sessions: dict[str, turn.State] = {}
_locks: dict[str, threading.Lock] = {}
_sessions_lock = threading.Lock()
_draw_lock = threading.Lock()


def session(sid: str) -> tuple[turn.State, threading.Lock]:
    with _sessions_lock:
        if sid not in _sessions:
            while len(_sessions) >= MAX_SESSIONS:   # 가장 오래된 상담부터 버린다
                old = next(iter(_sessions))
                _sessions.pop(old), _locks.pop(old)
            _sessions[sid], _locks[sid] = turn.State(), threading.Lock()
        return _sessions[sid], _locks[sid]


# ---------------------------------------------------------------- 담당 답변
ROLE = {"사기": "보이스피싱·금융사기", "대출": "대출", "카드": "카드", "일반": "예금·이체 등 일반 업무"}


def kb_facts(kb: dict) -> dict:
    """사실 id(항목id.번호) → (항목, 사실). internal 사실은 답변에 쓰지 않는다."""
    out = {}
    for e in kb["entries"]:
        for i, f in enumerate(e["facts"], 1):
            if not f.get("internal"):
                out[f"{e['id']}.{i}"] = (e, f)
    return out


def answer_prompt(name: str, kb: dict, back_to: str | None = None) -> str:
    """back_to: 잠깐 답하고 돌아갈 원래 담당. 있으면 상담원 연결 말을 붙이지 않는다."""
    lines = [f"당신은 은행 콜센터의 {ROLE[name]} 상담 에이전트다. 전화 상담원처럼 존댓말로 짧고 분명하게 답한다.", "",
             "지켜야 할 것:",
             "- 아래 [사실]에 있는 내용만 말한다. 숫자·기간·전화번호·사이트 주소는 사실에 적힌 그대로 쓴다. 사실에 없는 내용은 지어내지 않는다.",
             *[f"- {r}" for r in kb["agent_rules"]],
             "- 고객이 물은 것에 맞는 사실이 없으면, 확인된 안내 자료가 없어 상담원에게 연결하겠다고 말한다.",
             "- 가장 급한 조치부터 말하고 5문장 안으로 답한다.",
             f"- 고객은 {back_to} 상담 중에 사기 위험이나 예방 방법을 잠깐 물었다. 그 질문에만 답하고, 상담원 연결 이야기는 하지 않는다." if back_to else
             "- 쓴 사실이 속한 항목의 상담원 연결이 '즉시'면 마지막에 상담원에게 바로 연결하겠다고 말한다. '안내 후'면 상담원 연결을 원하는지 묻는다.",
             "- facts에는 답에 쓴 사실의 id를 빠짐없이 적는다. 사실을 하나도 쓰지 않았으면 빈 목록이다.", "",
             "[사실]"]
    for e in kb["entries"]:
        lines.append(f"## {e['title']} (항목 {e['id']}, {e['type']}, 상담원 연결: {e['handoff']})")
        for i, f in enumerate(e["facts"], 1):
            if not f.get("internal"):
                lines.append(f"- {e['id']}.{i}: {f['say']}")
    return "\n".join(lines)


def answer(name: str, text: str, talk_so_far: list[dict], back_to: str | None = None) -> dict:
    kb = agent_kb.load(name)
    facts = kb_facts(kb)
    system = answer_prompt(name, kb, back_to)
    talk = "\n".join(f"{h['role']}: {h['text']}" for h in talk_so_far[-6:])
    contents = (f"[앞 대화]\n{talk}\n\n" if talk else "") + f"[지금 고객 말]\n{text}"
    schema = {"type": "OBJECT", "required": ["answer", "facts"],
              "properties": {"answer": {"type": "STRING"}, "facts": {"type": "ARRAY", "items": {"type": "STRING"}}}}
    g = gemini(system, contents, 4000, schema)
    model, sec, tin, tout = g["모델"], g["초"], g["입력"], g["출력"]
    data = json.loads(g["text"])
    used, unknown = [], []
    for fid in dict.fromkeys(data.get("facts") or []):
        if fid in facts:
            e, f = facts[fid]
            used.append({"id": fid, "entry": e["id"], "title": e["title"], "handoff": e["handoff"], "from": e.get("from", name), **f})
        else:
            unknown.append(fid)
    handoffs = [u_["handoff"] for u_ in used]
    handoff = next((h for h in HANDOFF_ORDER if h in handoffs), None)
    return {"모델": model, "답": data.get("answer", ""), "사실": used, "없는 사실 id": unknown, "상담원 연결": handoff,
            "초": sec, "입력": tin, "출력": tout, "비용": cost(model, tin, tout), "지식베이스 버전": kb["version"],
            "request": {"model": model, "api": g["api"], "system_instruction": system, "contents": contents}}


def chat(raw: str, sid: str) -> dict:
    """고객 말 한 마디를 처리한다. 답변까지 성공했을 때만 상태를 바꾼다(오류가 나면 같은 말을 다시 보낼 수 있다)."""
    state, lock = session(sid)
    with lock:
        text, masked = protect(raw)
        before = state.current
        j = turn.judge(state, text)
        d = turn.decide(state, j)
        j["비용"] = cost(j["모델"], j["입력"], j["출력"])
        out = {"고객 말": text, "가린 정보": masked, "판단": j, "결정": d, "이전 담당": before, "카테고리": d["category"], "답변": None}
        if d["action"] == "되묻기":
            out["reply"] = turn.ask_text(d)
        elif d["action"] == "상담원":
            out["reply"] = "네, 상담원에게 바로 연결해 드리겠습니다."
        elif agent_kb.ready(d["category"]):
            back = before if d.get("visit") else None
            out["답변"] = answer(d["category"], text, state.history, back)
            out["reply"] = out["답변"]["답"] + (f"\n\n이어서 {back} 문의를 도와드리겠습니다." if back and out["답변"]["사실"] else "")
        elif d["urgency"] == "긴급":
            out["reply"] = (f"급한 {d['category']} 문의로 확인했습니다. 기다리지 않으시도록 {d['category']} 담당 상담원에게 먼저 연결해 드리겠습니다.")
        elif before == d["category"]:
            out["reply"] = f"네, {d['category']} 문의를 이어서 확인했습니다. {d['category']} 지식베이스가 아직 준비 중이라 담당 상담원이 안내해 드리겠습니다."
        else:
            out["reply"] = (f"{d['category']} 문의로 확인했습니다. {d['category']} 지식베이스는 아직 준비 중이라 자동 답변을 드리지 않고, "
                            f"{d['category']} 담당 상담원에게 연결해 드리겠습니다.")
        turn.apply(state, text, d)
        turn.add_reply(state, out["reply"])
        out["상태"] = {k: v for k, v in state.to_dict().items() if k != "history"}
        costs = [x["비용"] for x in (j, out["답변"]) if x and x.get("비용") is not None]
        out["비용 합"] = sum(costs) if costs else None
        history.save(sid, raw_turn(out))
        return out


def raw_turn(out: dict) -> dict:
    """기록에 남길 것. 가린 말만 넣는다."""
    d, a = out["결정"], out["답변"]
    return {"고객": out["고객 말"], "상담": out["reply"], "담당": d["category"], "처리": d["action"], "잠깐": bool(d.get("visit")), "이유": d["reason"],
            "긴급도": d["urgency"], "가린 정보": out["가린 정보"], "쓴 사실": [f["id"] for f in a["사실"]] if a else [], "상태": out["상태"], "비용": out["비용 합"]}


# ---------------------------------------------------------------- 지식베이스·자료
def source_index() -> dict:
    return {r["id"]: r for r in json.loads((SRC / "index.json").read_text(encoding="utf-8"))}


def kb_top4() -> dict:
    kb = top4_kb.load()
    return {"file": "rebuild/kb/top4.yaml", "kb": kb, "gemini_system": top4_kb.system_prompt(),
            "decision_question": top4_kb.decision_question(), "turn": turn.cfg(), "urgency": turn.urgency_cfg(), "models": judge_mod.models()}


def kb_fraud() -> dict:
    kb = fraud_kb.load()
    return {"file": "rebuild/kb/fraud.yaml", "kb": kb, "sources": source_index(),
            "check": fraud_kb.check(kb), "answer_system": answer_prompt("사기", agent_kb.load("사기")), "agents": agent_kb.summary(), "agents_check": agent_kb.check()}


def source(sid: str) -> dict:
    if sid.startswith("law:"):
        name, text = fraud_kb.law_article(sid)
        return {"id": sid, "기관": "국가법령정보센터", "내용": f"{name} {sid.rsplit(' ', 1)[1]}",
                "파일": f"docs/laws/{name}.pdf", "text": text}
    meta = source_index().get(sid)
    if meta is None:
        raise KeyError(sid)
    return {**meta, "text": (SRC / "text" / f"{sid}.txt").read_text(encoding="utf-8")}


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path in ("/", "/index.html"):
                self._send(200, (APP / "agent.html").read_bytes(), "text/html; charset=utf-8")
            elif u.path == "/api/kb/top4":
                self._json(kb_top4())
            elif u.path == "/api/kb/fraud":
                self._json(kb_fraud())
            elif u.path == "/api/source":
                self._json(source(q["id"][0]))
            elif u.path == "/api/auth":
                self._json(adc_status())
            elif u.path == "/api/auth/login":
                self._json(login_state())
            elif u.path in ("/structure.svg", "/structure-plan.svg"):
                with _draw_lock:
                    self._send(200, (structure if u.path == "/structure.svg" else structure_plan).svg().encode("utf-8"), "image/svg+xml; charset=utf-8")
            elif u.path == "/api/history":
                self._json(history.read(q["id"][0]) if "id" in q else history.listing())
            elif u.path == "/api/config":
                self._json({"models": judge_mod.models(), "gemini_api": gemini_api(), "price": PRICE,
                            "keys": {k: bool(os.environ.get(k)) for k in KEYS}})
            else:
                self._send(404, b"not found", "text/plain")
        except (KeyError, ValueError) as e:
            self._json({"error": f"없는 자료: {e}"}, 404)

    def do_POST(self) -> None:
        # JSON만 받는다: 다른 사이트가 이 주소로 몰래 보내는 요청(폼 전송)은 JSON 형식으로 보낼 수 없다.
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._json({"error": "Content-Type은 application/json이어야 합니다"}, 415)
        if self.path == "/api/auth/login":
            try:
                return self._json(start_login())
            except RuntimeError as e:
                return self._json({"error": str(e)}, 500)
        if self.path == "/api/auth/cancel":
            return self._json(cancel_login())
        if self.path != "/api/chat":
            return self._send(404, b"not found", "text/plain")
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        text = (body.get("text") or "").strip()
        sid = str(body.get("session") or "")
        if not text or not re.fullmatch(r"[A-Za-z0-9-]{8,64}", sid):
            return self._json({"error": "메시지가 비었거나 상담 번호(session)가 잘못됨"}, 400)
        try:
            self._json(chat(text, sid))
        except Exception as e:  # 오류를 그대로 보여 준다(가짜 답을 만들지 않는다)
            msg = f"{type(e).__name__}: {e}"
            auth = is_auth_error(e)
            if auth:
                msg = "Google Cloud 로그인이 만료됐습니다. 위의 'Google 로그인' 버튼으로 다시 로그인한 뒤 같은 말을 다시 보내 주세요.\n" + msg
            self._json({"error": msg[:1500], "auth": auth}, 502)

    def log_message(self, fmt, *args) -> None:
        print(self.address_string(), fmt % args, flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--gemini-api", choices=["vertex", "dev"], help="이번 실행만 Gemini 부르는 방식을 바꾼다")
    a = ap.parse_args()
    global GEMINI_API_OVERRIDE
    GEMINI_API_OVERRIDE = a.gemini_api
    missing = [k for k in KEYS if not os.environ.get(k)]
    print(f"http://127.0.0.1:{a.port}  Gemini: {gemini_api()}" + (f"  (없는 환경 변수: {missing})" if missing else ""), flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
