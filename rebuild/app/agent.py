"""상담 에이전트 시험 화면(판단 → 하위 에이전트 답변). 기본 라이브러리 HTTP 서버.

    .venv/Scripts/python.exe rebuild/app/agent.py                     # http://127.0.0.1:8766, Gemini는 models.yaml대로
    .venv/Scripts/python.exe rebuild/app/agent.py --gemini-api vertex # Gemini를 Google Cloud 로그인으로 부른다(dev는 GEMINI_API_KEY)

흐름 (고객 말 하나마다)
1. 입력 보호: 개인정보를 가린다(rebuild/core/protect.py). 이 뒤로는 가린 말만 모델에 보내고 기록한다.
2. 상위 판단: Decision 2가 카테고리·사기 의심·긴급도·새 용건·상담원 요청을 한 번에 판단한다(rebuild/core/turn.py).
   담당을 기억해 이어지는 말은 담당을 유지하고, 사기 의심은 언제든 먼저 보내고, 모르면 한 번만 되묻는다.
   대화 상태는 서버에 상담 번호(session)별로 둔다. 서버를 다시 켜면 상태는 사라지고 기록만 남는다.
3. 답변: 담당마다 자기 지식베이스(rebuild/kb/<담당>.yaml, core/agent_kb.py)의 사실만 써서 Gemini 3.8 Flash가 답한다.
   사기 위험·예방만 묻는 말은 사기 담당이 답하고 원래 담당으로 돌아간다.
   Decision은 글을 쓰지 못해서 답변 모델은 고를 수 없다(models.yaml의 answer).
   Gemini를 부르는 방식은 models.yaml answer.api(openrouter | vertex | dev)로 정한다.
   항목이 비어 있는 담당(지금은 일반·대출·카드)은 답을 만들지 않고 상담원 연결 안내만 한다.
   일반 담당은 먼저 전화 업무인지 본다(core/task.py). 조회와 이체 한도 낮추기는 본인 확인 뒤 직접 처리하고,
   나머지는 고른 은행의 규칙(kb/banks.yaml)대로 방법을 안내하거나 상담원에게 넘긴다. 카드·대출도 업무면 같은 규칙으로 안내한다.
   본인 확인 번호는 /api/verify로만 받고, 조회 결과와 함께 모델·기록에 넣지 않는다.
4. 기록: 끝난 말마다 가린 대화를 data/rebuild/conversations/에 저장한다(core/history.py).

- 질문 여러 개 나누기(multi_intent.py)는 아직 붙이지 않았다(4단계).
- vertex로 부를 때만: Google Cloud 로그인(ADC)이 만료되면 화면의 'Google 로그인' 버튼이 서버에서 gcloud auth application-default login을
  실행한다. gcloud가 기본 브라우저에 Google 로그인 창을 열고, 로그인이 끝나면 화면이 알아채서 이어서 쓸 수 있다.
- 키는 Windows 사용자 환경 변수에서 먼저 읽고, 없으면 이 프로세스의 환경 변수를 쓴다(값을 출력하지 않는다).
"""

import argparse
import contextvars
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import queue
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import yaml

ROOT = Path(__file__).resolve().parents[2]
APP = Path(__file__).resolve().parent
SRC = ROOT / "docs" / "fraud_sources"
sys.path.insert(0, str(ROOT / "rebuild" / "eval"))
sys.path.insert(0, str(ROOT / "rebuild"))
sys.path.insert(0, str(ROOT / "rebuild" / "core"))
sys.path.insert(0, str(ROOT / "docs" / "structure"))
sys.path.insert(0, str(ROOT / "rebuild" / "bank"))

KEYS = ("GEMINI_API_KEY", "GOOGLE_CLOUD_PROJECT", "OPENROUTER_API_KEY")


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
import attempts  # noqa: E402
import cases  # noqa: E402
import closing  # noqa: E402  rebuild/core/closing.py
import elsewhere  # noqa: E402  rebuild/core/elsewhere.py
import decision_top4  # noqa: E402
import doc_answer  # noqa: E402
import docs  # noqa: E402
import fraud_check  # noqa: E402
import fixed  # noqa: E402
import fraud_kb  # noqa: E402
import handoff  # noqa: E402
import history  # noqa: E402
import judge as judge_mod  # noqa: E402
import make as structure  # noqa: E402  docs/structure/make.py
import detail as structure_detail  # noqa: E402  docs/structure/detail.py
import data_map as structure_data  # noqa: E402  docs/structure/data_map.py

STRUCTURES = {"/structure.svg": structure, "/structure-detail.svg": structure_detail, "/structure-data.svg": structure_data}
import run_top4  # noqa: E402
import task  # noqa: E402
import top4_kb  # noqa: E402
import turn  # noqa: E402
from bank import bank  # noqa: E402
import live  # noqa: E402  rebuild/core/live.py
import names  # noqa: E402  rebuild/core/names.py
import openrouter  # noqa: E402  rebuild/core/openrouter.py
import voice  # noqa: E402  rebuild/core/voice.py
import photo  # noqa: E402
import qr  # noqa: E402
import tunnel  # noqa: E402
from protect import protect, protect_next  # noqa: E402

# 100만 토큰당 달러. OpenRouter로 부르면 응답에 적힌 실제 금액을 쓰고, 이 표는 쓰지 않는다. Gemini 3.8 Flash는 2026-12-31까지 할인가(이후 1.50 / 7.50). Decision 2는 입력만 계산한다.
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
    """models.yaml answer.api: openrouter(OPENROUTER_API_KEY) | vertex(gcloud 로그인) | dev(GEMINI_API_KEY)."""
    return GEMINI_API_OVERRIDE or judge_mod.models()["answer"].get("api", "vertex")


_client_lock = threading.Lock()


_login_file = {"때": None}


def login_file_time() -> float | None:
    """Google 로그인 파일이 바뀐 때. 화면 버튼이 아니라 터미널에서 로그인해도 알 수 있다."""
    from google.auth import _cloud_sdk
    try:
        return os.path.getmtime(_cloud_sdk.get_application_default_credentials_path())
    except OSError:
        return None


def client(api: str):
    from google import genai
    with _client_lock:   # 첫 요청이 겹쳐 둘을 만들면 버려진 쪽이 닫히면서 쓰던 요청이 실패한다
        if api == "vertex" and (now := login_file_time()) != _login_file["때"]:   # 새로 로그인했으면 예전 로그인을 쥔 연결을 버린다
            reset_auth_caches()
            _login_file["때"] = now
        if api not in _clients:
            _clients[api] = (genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location="global")
                             if api == "vertex" else genai.Client(api_key=os.environ["GEMINI_API_KEY"]))
        return _clients[api]


def _first_to_speak(call, hedge: float | None):
    """요청이 hedge초 안에 첫 글을 못 내면 똑같은 요청을 하나 더 보내고, 먼저 말하기 시작한 쪽만 쓴다.
    가끔 10초 넘게 걸리는 요청이 있어서 넣었다. 첫 글이 늦은 요청만 비용이 두 번 든다."""
    out, lock, winner, errors = queue.Queue(), threading.Lock(), [], []

    def run(me: int) -> None:
        try:
            for r in call():
                with lock:
                    if not winner and r.text:
                        winner.append(me)
                    if winner and winner[0] != me:
                        return
                if winner:
                    out.put(r)
            out.put(None)
        except Exception as e:  # noqa: BLE001
            out.put((me, e))
    count = 1
    threading.Thread(target=run, args=(1,), daemon=True).start()
    while True:
        try:
            r = out.get(timeout=hedge if count == 1 and not winner else None)
        except queue.Empty:
            count = 2
            threading.Thread(target=run, args=(2,), daemon=True).start()
            continue
        if r is None:
            return
        if isinstance(r, tuple):
            errors.append(r[1])
            if (winner and winner[0] == r[0]) or len(errors) == count:
                raise r[1]
            continue
        yield r


def answer_model() -> str:
    return judge_mod.models()["answer_voice" if voice.by_voice.get() else "answer"]["model"]


def gemini(system: str, contents: str, max_tokens: int, schema: dict | None = None, on_text=None, model: str | None = None, level: str = "LOW", hedge: float | None = 3.5) -> dict:
    """on_text: 글이 만들어지는 대로 지금까지의 글 전체를 넘겨받는 함수. 없으면 다 만든 뒤 한 번에 받는다."""
    api = gemini_api()
    if api == "openrouter":
        return _gemini_openrouter(system, contents, max_tokens, schema, on_text, model or answer_model(), level, hedge)
    from google.genai import types
    extra = {"response_mime_type": "application/json", "response_schema": schema} if schema else {}
    config = types.GenerateContentConfig(system_instruction=system, temperature=0, max_output_tokens=max_tokens,
                                         thinking_config=types.ThinkingConfig(thinking_level=level), **extra)
    model = model or answer_model()
    models, start, text, first = client(api).models, time.perf_counter(), "", None
    u = None
    if on_text:
        for r in _first_to_speak(lambda: models.generate_content_stream(model=model, contents=contents, config=config), hedge):
            if r.text:
                first = first or time.perf_counter() - start
                text += r.text
                on_text(text)
            u = r.usage_metadata or u
    else:
        r = models.generate_content(model=model, contents=contents, config=config)
        text, u = r.text or "", r.usage_metadata
    return {"text": text.strip(), "초": time.perf_counter() - start, "첫 글": first, "입력": u.prompt_token_count,
            "출력": (u.candidates_token_count or 0) + (u.thoughts_token_count or 0), "생각": u.thoughts_token_count or 0, "모델": model, "api": api,
            "비용": cost(model, u.prompt_token_count, (u.candidates_token_count or 0) + (u.thoughts_token_count or 0))}


def _gemini_openrouter(system, contents, max_tokens, schema, on_text, model, level, hedge) -> dict:
    kw = {"model": model, "system": system, "contents": contents, "max_tokens": max_tokens, "schema": schema, "level": level}
    start, text, first, u = time.perf_counter(), "", None, None
    for r in _first_to_speak(lambda: openrouter.stream(**kw), hedge if on_text else None):
        if r.text:
            first = first or time.perf_counter() - start
            text += r.text
            if on_text:
                on_text(text)
        u = r.usage or u
    return {"text": text.strip(), "초": time.perf_counter() - start, "첫 글": first, **openrouter.usage(u), "모델": model, "api": "openrouter"}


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
_works: dict[str, task.Work] = {}   # 본인 확인과 업무 진행 상태
_sessions_lock = threading.Lock()
_draw_lock = threading.Lock()


def restore(sid: str) -> tuple[turn.State, task.Work]:
    """서버를 다시 켠 뒤에도 상담함에 있는 상담은 기록에서 이어 간다. 본인 확인과 하던 업무는 이어 가지 않는다."""
    state, work = turn.State(), task.Work()
    if live.status(sid):
        try:
            turns = history.read(sid)["말"]
        except KeyError:
            return state, work
        state = turn.State(**{**turns[-1]["상태"], "checking": None})
        state.history = [{"role": r, "text": t[r]} for t in turns for r in ("고객", "상담") if t[r]]
        name = next((t["은행"] for t in reversed(turns) if t.get("은행")), None)
        work.bank = next((k for k, b in task.banks()["banks"].items() if b["name"] == name), "")
    return state, work


def session(sid: str) -> tuple[turn.State, task.Work, threading.Lock]:
    with _sessions_lock:
        if sid not in _sessions:
            while len(_sessions) >= MAX_SESSIONS:   # 가장 오래된 상담부터 버린다
                old = next(iter(_sessions))
                _sessions.pop(old), _locks.pop(old), _works.pop(old)
            _sessions[sid], _works[sid] = restore(sid)
            _locks[sid] = threading.Lock()
        return _sessions[sid], _works[sid], _locks[sid]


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


HARM = "혹시 이미 돈을 보내셨거나 비밀번호, 신분증 같은 정보를 알려 주셨나요?"   # 예방·신고 방법만 물은 고객 가운데 이미 피해를 본 고객을 놓치지 않으려고 묻는다


def answer_prompt(name: str, kb: dict, back_to: str | None = None) -> str:
    """back_to: 잠깐 답하고 돌아갈 원래 담당. 있으면 상담원 연결 말을 붙이지 않는다."""
    lines = [f"당신은 은행 콜센터의 {ROLE[name]} 상담 에이전트다. 전화 상담원처럼 존댓말로 짧고 분명하게 답한다.", "",
             "지켜야 할 것:",
             "- 아래 [사실]에 있는 내용만 말한다. 숫자·기간·전화번호·사이트 주소는 사실에 적힌 그대로 쓴다. 사실에 없는 내용은 지어내지 않는다.",
             *[f"- {r}" for r in kb["agent_rules"]],
             "- 고객이 물은 것에 맞는 사실이 없으면, 확인된 안내 자료가 없어 상담원에게 연결하겠다고 말한다.",
             "- 고객을 부르거나 가리킬 때는 '고객'이라고 한다. 사실에 '손님'이라고 적혀 있어도 '고객'으로 바꿔 쓴다.",
             "- 가장 급한 조치부터 말하고 5문장 안으로 답한다.",
             f"- 고객은 {back_to} 상담 중에 사기 위험이나 예방 방법을 잠깐 물었다. 그 질문에만 답하고, 상담원 연결 이야기는 하지 않는다." if back_to else
             "- 쓴 사실이 속한 항목의 상담원 연결이 '즉시'면 마지막에 상담원에게 바로 연결하겠다고 말한다. '안내 후'면 상담원 연결을 원하는지 묻는다.",
             *(["- 쓴 사실이 속한 항목 가운데 '되묻기'가 있고 '즉시'는 없으면 상담원 연결 이야기를 하지 않는다. 피해가 있는지 묻는 말도 쓰지 않는다. 그 말은 프로그램이 따로 붙인다.",
                "- harm에는 이 고객이 이미 돈을 보냈거나 비밀번호·신분증 같은 정보를 알려 줬는지 대화에 나온 대로 적는다. 그렇다고 했으면 '있음', 아니라고 했으면 '없음', 말하지 않았으면 '모름'이다."] if name == "사기" else []),
             "- facts에는 답에 쓴 사실의 id를 빠짐없이 적는다. 사실을 하나도 쓰지 않았으면 빈 목록이다.", "",
             "[사실]"]
    for e in kb["entries"]:
        lines.append(f"## {e['title']} (항목 {e['id']}, {e['type']}, 상담원 연결: {'되묻기' if e.get('ask_harm') else e['handoff']})")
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
    if name == "사기":
        schema["required"].append("harm")
        schema["properties"]["harm"] = {"type": "STRING", "enum": ["있음", "없음", "모름"]}
    g = gemini(system, contents, 4000, schema)
    model, sec, tin, tout = g["모델"], g["초"], g["입력"], g["출력"]
    data = json.loads(g["text"])
    used, unknown = [], []
    for fid in dict.fromkeys(data.get("facts") or []):
        if fid in facts:
            e, f = facts[fid]
            used.append({"id": fid, "entry": e["id"], "title": e["title"], "handoff": e["handoff"], "from": e.get("from", name), "ask_harm": bool(e.get("ask_harm")), **f})
        else:
            unknown.append(fid)
    handoffs = [u_["handoff"] for u_ in used]
    handoff = next((h for h in HANDOFF_ORDER if h in handoffs), None)
    tail = ""
    if handoff != "즉시" and any(u_["ask_harm"] for u_ in used):
        if data.get("harm") == "있음":
            handoff, tail = "즉시", "상담원에게 바로 연결해 드리겠습니다."
        elif data.get("harm") != "없음" and not any(h["text"].endswith(HARM) for h in talk_so_far):   # 한 상담에서 한 번만 묻는다
            tail = HARM
        elif handoff == "안내 후" and not back_to:
            tail = doc_answer.OFFER
    return {"모델": model, "답": doc_answer.customer(data.get("answer", "")), "끝말": tail, "사실": used, "없는 사실 id": unknown, "상담원 연결": handoff,
            "초": sec, "입력": tin, "출력": tout, "비용": g["비용"], "지식베이스 버전": kb["version"],
            "request": {"model": model, "api": g["api"], "system_instruction": system, "contents": contents}}


def do_check(work: task.Work, state: turn.State, d: dict, text: str, asked) -> tuple[dict | None, task.Result | None]:
    """사기 담당의 확인 단계. 결정(d)에 check를 적는다. 돌려주는 것: (판단, 결과). asked: 미리 시작해 둔 판단."""
    if fraud_check.working(work):
        if d["action"] == "상담원":
            return None, None
        c = asked.result()
        if c.get("실패"):   # 본인 거래인지 알 수 없으면 확인되지 않은 것으로 본다
            d.update(category="사기", reason="확인 단계 판단 실패")
            return c, fraud_check.hand_over(work, work.task)
        if c["고름"] == "unclear" and d["category"] != "사기" and not task.read_hint(text):   # 다른 용건으로 넘어갔다. 변경은 계속 막힌다
            work.stop()
            return c, None
        how, done = fraud_check.follow(work, state, c["고름"], text, bank())
        d["check"] = {"질문": "확인 중"}.get(how, how)
        d.update(category=state.checking["back"] if how == "본인 거래" else "사기",
                 reason={"본인 거래": "본인 거래로 확인됨", "상담원": "본인 거래로 확인되지 않음", "위험": "확인 중 위험 신호", "질문": "확인 중 사기 질문"}.get(how, "본인 거래인지 확인 중"))
        if d["check"] == "확인 중":
            d["urgency"] = "확인 필요"
            d["asks"] = how == "질문"
        elif how == "본인 거래":
            d["urgency"] = "일반"
        return c, done
    if d["category"] != "사기" or d["action"] != "담당" or d.get("visit") or "사기" in state.visited or d["reason"] in ("판단 모델 실패", "사기 위험·예방 질문"):
        return None, None
    c = fraud_check.judge("start", text, state.history)
    if c["고름"] not in ("withdrawal", "loan"):
        return c, None
    back = state.checking["back"] if state.checking else state.current or fraud_check.cfg()["kinds"][f"check_{c['고름']}"]["back"]
    done = fraud_check.begin(work, state, c["고름"], text, bank())
    if done.action == "상담원":
        d.update(check="상담원", reason="본인 거래로 확인되지 않음")
    else:
        d.update(check="확인 중", back=back, reason="본인 거래인지 확인 중", urgency="확인 필요")
    return c, done


def do_task(work: task.Work, state: turn.State, d: dict, text: str) -> tuple[dict | None, task.Result | None]:
    """일반·카드·대출 담당의 말이 전화 업무면 진행하거나 안내한다. 돌려주는 것: (업무 판단, 결과). 업무가 아니면 결과는 None."""
    if d["action"] != "담당" or d["category"] not in ("일반", "카드", "대출"):
        if not d.get("visit"):   # 사기 예방만 잠깐 물은 것이면 하던 확인을 그대로 둔다
            work.stop()
        return None, None
    if work.task and task.info(work.task).get("cat", "일반") != d["category"]:   # 다른 담당의 업무로 넘어갔다
        work.stop()
    waiting = work.stage is not None
    if work.stage in task.TALK:
        if d["reason"] == "판단 모델 실패":   # 사기 의심을 확인하지 못한 채로 한도를 바꾸지 않는다
            return None, task.human(work, "지금은 안전 확인을 할 수 없어 직접 처리하지 않습니다.", "판단 모델이 응답하지 않아 사기 의심인지 확인하지 못함")
        if done := task.listen(work, state, text, bank()):
            return None, done
    if work.task == cases.MINE and (cases.GENERAL.search(text) or task.NO.search(text)):   # 본인 확인을 원하지 않으면 일반 안내를 한다
        work.stop()
        work.told.discard("overdue")
        return {"업무": "none", "확률": {}, "모델": "규칙", "초": 0.0, "입력": 0, "출력": 0, "request": None, "대표 질문": {"고름": "overdue", "확률": {}}}, None
    t = task.judge(text, state.history, waiting, category=d["category"])
    name = t["업무"]
    if waiting and name == "cancel":
        return t, task.cancel(work)
    if waiting and (name == work.task or name == "none" and d["reason"] in ("이어지는 말", "판단 모델 실패")):
        return t, task.remind(work, text)
    if name in task.cfg()["tasks"]:
        return t, task.start(work, state, name, text, bank())
    work.stop()
    return t, None


_pool = ThreadPoolExecutor(16)


class Early:
    """판단이 끝나기를 기다리지 않고 문서 답을 먼저 만들기 시작한다. 확인을 통과한 문장도 open()을 부르기 전에는 내보내지 않는다."""

    def __init__(self, agent: str, bank_id: str, text: str, talk: list[dict]):
        self.key, self.lock, self.said, self.emit = (agent, bank_id), threading.Lock(), [], None
        self.job = _pool.submit(contextvars.copy_context().run, doc_answer.reply, agent, bank_id, text, list(talk), self._say)

    def _say(self, sentence: str) -> None:
        with self.lock:
            self.said.append(sentence)
            if self.emit:
                self.emit(sentence)

    def open(self, emit) -> dict:
        with self.lock:
            self.emit = emit
            for s in self.said if emit else []:
                emit(s)
        return self.job.result()


NO = re.compile(r"\s*(아니\S*|아뇨|괜찮\S*|됐\S*|필요\s?없\S*|안\s?해도\s?\S*)([\s,.!]+(아니\S*|괜찮\S*|됐\S*|필요\s?없\S*|안\s?해도\s?\S*|감사\S*|고마\S*|네|이제|지금은))*[\s.!]*")   # 연결을 사양하는 말만. 다른 말이 섞이면 맞지 않는다


HARM_YES = re.compile(r"\s*(네|넵|예|응|맞\S*|그렇\S*|그래요|이미|벌써|방금|돈\S*|신분증\S*|비밀번호\S*|정보\S*|둘\s?다|했\S*|보냈\S*|보내\s?버렸\S*|보내\s?줬\S*|알려\s?줬\S*|알려\s?드렸\S*|줬\S*)([\s,.!]+(네|이미|벌써|방금|돈\S*|신분증\S*|비밀번호\S*|정보\S*|둘\s?다|다|좀|맞\S*|했\S*|보냈\S*|보내\s?버렸\S*|보내\s?줬\S*|알려\s?줬\S*|알려\s?드렸\S*|줬\S*))*[\s.!]*")   # HARM에 그렇다고 한 말만
HARM_NO = re.compile(r"\s*(아니\S*|아뇨|아직\S*|없\S*|안\s?(보냈|했|알려\s?줬|줬)\S*)([\s,.!]+(아직\S*|아무것도|그런\s?(적|일)\S*|돈\S*|정보\S*|없\S*|안\s?(보냈|했|알려\s?줬|줬)\S*|괜찮\S*|감사\S*))*[\s.!]*")


def chat(raw: str, sid: str, bank_id: str = "", emit=None) -> dict:
    """고객 말 한 마디를 처리한다. 답변까지 성공했을 때만 상태를 바꾼다(오류가 나면 같은 말을 다시 보낼 수 있다).
    emit: 문서 답에서 확인이 끝난 문장을 먼저 보여 줄 때 부르는 함수."""
    began = time.perf_counter()
    state, work, lock = session(sid)
    with lock:
        if bank_id and not state.history:   # 은행은 상담을 시작할 때만 정한다
            task.rules(bank_id)
            work.bank = bank_id
        text, masked = protect(raw)
        text = task.hide(work, text)
        text = protect_next(next((h["text"] for h in reversed(state.history) if h["role"] == "고객"), ""), text)
        before = state.current
        bank_now = work.bank or task.banks()["default"]
        early, waiting = None, work.stage is not None
        declined = bool(state.history) and state.history[-1]["text"].endswith((doc_answer.OFFER, doc_answer.REST)) and bool(NO.fullmatch(text))
        asked_harm = bool(state.history) and state.history[-1]["text"].endswith(HARM)
        harmed, unharmed = asked_harm and bool(HARM_YES.fullmatch(text)) and not HARM_NO.search(text), asked_harm and bool(HARM_NO.fullmatch(text))

        last = next((h["text"] for h in reversed(state.history) if h["role"] == "상담"), "")
        ending = None   # 마무리하는 말("네, 알겠습니다")에 할 답. 판단 모델도 문서도 쓰지 않는다
        if before and not waiting and not declined and not harmed and not unharmed and not fraud_check.working(work) and not state.checking:
            ending = closing.reply(text, last, live.status(sid) == "대기", HARM)
        other = elsewhere.reply(bank_now, text, last) if not ending and not waiting else None   # 다른 은행 상품이면 상품 이름을 다시 묻는다

        def docs_reply(cat: str) -> dict:
            nonlocal early
            if not early or early.key != (cat, bank_now):
                early = Early(cat, bank_now, text, state.history)
            return early.open(emit)
        ours = work.ask or {}
        heard = cases.hear(work, bank_now, text) if not waiting and not asked_harm and not ending and not other else None   # 우리가 물은 것에 대한 대답인지 규칙으로 먼저 본다
        if not waiting and not declined and not ending and not other and not heard and not harmed and not unharmed and (before == "대출" or "대출" in text) and docs.scope("대출", bank_now):   # 대출 문의로 보이면 판단과 동시에 답을 준비한다
            early = Early("대출", bank_now, text, state.history)
        asked = _pool.submit(fraud_check.judge, "progress", text, list(state.history)) if fraud_check.working(work) else None
        if ending:
            j = {"answers": None, "모델": "부르지 않음", "초": 0.0, "입력": 0, "출력": 0, "답": before, "request": None, "비용": 0}
            d = {"action": "담당", "category": before, "reason": "마무리하는 말", "urgency": "일반", "확신도": None, "확률": {}}
        else:
            j = turn.judge(state, text)
            d = turn.decide(state, j)
        if harmed or unharmed and d["action"] == "담당":   # 피해가 있는지 물은 것에 대한 대답이다
            d = {k: v for k, v in d.items() if k not in ("visit", "asks", "후보")}
            d.update({"action": "담당", "category": "사기", "urgency": "긴급", "reason": "이미 피해가 있다고 답함"} if harmed else {"category": before, "urgency": "일반", "reason": "피해가 없다고 답함"})
        j["비용"] = j.get("비용") or cost(j["모델"], j["입력"], j["출력"])   # 대체 모델은 실제 금액이 온다
        out = {"고객 말": text, "가린 정보": masked, "판단": j, "결정": d, "이전 담당": before, "카테고리": d["category"], "답변": None, "업무 판단": None}
        declined = declined and d["action"] == "담당" and d["category"] == before or unharmed and d["action"] == "담당"
        if other and not (d["action"] == "담당" and d["category"] == "대출" and not task.blocked(state)):   # 사기 의심이나 상담원 요청이 먼저다
            other = None
        ending = ending or other
        declined = declined or bool(ending)
        if heard and not (d["action"] == "담당" and d["category"] == "대출" and not task.blocked(state)):   # 사기 의심이나 다른 용건이 먼저다
            heard = None
        if not early and not waiting and not declined and not heard and d["action"] == "담당" and d["category"] in docs.SRC and docs.scope(d["category"], bank_now):
            early = Early(d["category"], bank_now, text, state.history)
        c, done = (None, None) if harmed or unharmed or ending else do_check(work, state, d, text, asked)
        if harmed:
            work.stop()
            said = fraud_check.facts(["transferred_to_scammer.1"])
            done = task.Result(f"{said[0]['say']} 상담원에게도 바로 연결해 드리겠습니다.", action="상담원", facts=said, why="이미 돈을 보냈거나 정보를 알려 준 고객")
        if c:
            c["비용"] = cost(c["모델"], c["입력"], c["출력"])
            out["확인 단계"] = {"판단": c, "근거": done.facts if done else []}
        out["카테고리"] = d["category"]
        t = None
        if not done and not d.get("asks") and not declined and not heard:
            t, done = do_task(work, state, d, text)
        if t:
            t["비용"] = cost(t["모델"], t["입력"], t["출력"])
            out["업무 판단"] = t
        told = None
        topic = ((t or {}).get("대표 질문") or {}).get("고름")
        case = heard
        usable = not done or done.action in ("안내", "상담원")
        if topic and usable and not task.blocked(state) and not case:
            case = cases.begin(bank_now, topic, text, work.fee)
            if topic == "overdue" and topic not in work.told and cases.wants_mine(work, state, text):   # 고객이 가진 대출을 보고 답한다
                done, topic = cases.mine(work, state, bank()), None
                work.told.add("overdue")
        if case and not (done and done.action == "업무"):
            carried = bool(case.fee and case.fee.get("carried"))
            mine = bool(case.fee) and case.fee["id"] != "unknown" and (carried or ours.get("mine") or (t or {}).get("상황", 0.0) >= 0.5 or bool(heard) and cases.more(text))
            told = doc_answer.fee_reply(bank_now, case, text, state.history, carried and case.fee["loan"] != work.fee["loan"], emit) if mine else None   # 고객의 상황을 말했으면 LLM이 그에 맞춰 쓴다
            if mine and case.ask:
                case.ask["mine"] = True   # 받은 때를 들으면 앞에서 말한 상황에 맞춰 답한다
            told = told or doc_answer.case_reply(case, emit)
            if case.fee and case.fee["id"] and case.fee["id"] != "unknown":
                work.fee = {k: case.fee[k] for k in ("id", "loan")}
        elif topic and topic not in work.told and (not done or done.action in ("안내", "상담원")) and not task.blocked(state):
            told = doc_answer.fixed_reply(bank_now, topic, emit)
        elif t and not topic and not done and t.get("상황", 0.0) >= 0.5 and (work.fee or t["대표 질문"] and t["대표 질문"]["확률"].get("prepay", 0.0) >= 0.3) and not task.blocked(state):
            # 수수료를 구체적으로 묻는 말은 대표 질문으로 보지 않는다. 수수료 사실로 답할 수 있으면 답하고, 아니면 문서에서 찾는다
            case = cases.begin(bank_now, "prepay", text, work.fee)
            told = doc_answer.fee_reply(bank_now, case, text, state.history, False, emit) if case and case.fee and case.fee["id"] != "unknown" else None
            case = case if told else None
            topic = "prepay" if told else None
        searchable = d["category"] in docs.SRC and bool(docs.scope(d["category"], bank_now))
        extra = ""
        if d["category"] == "대출" and not declined:
            work.ask = case.ask if case and told else None
        if told:
            if not case:
                work.told.add(topic)
            out["답변"] = told
            if done and topic == "extend" and t["업무"] == "loan_extend":   # 방법은 고정 답이 말했으니 되풀이하지 않는다
                done = task.guide(work, "loan_extend", brief=True)
            extra = told["답"] + "\n\n" if done else ""
            out["화면"] = told["화면"]
            out["reply"] = extra + done.reply if done else told["답"]
        elif done:
            if searchable and done.action in ("안내", "상담원") and not task.blocked(state):   # 업무 안내만으로는 서류·조건 질문에 답이 안 된다
                out["답변"] = docs_reply(d["category"])
                extra = out["답변"]["답"] + "\n\n" if out["답변"]["사실"] else ""
            out["reply"] = extra + done.reply
        elif ending:
            out["reply"] = ending
        elif declined:
            out["reply"] = f"네, 알겠습니다. 이어서 {before} 문의를 도와드리겠습니다." if unharmed and before != "사기" else "네, 알겠습니다. 더 필요하신 일이 있으면 말씀해 주세요."
        elif d["action"] == "되묻기":
            out["reply"] = turn.ask_text(d)
        elif d["action"] == "상담원":
            out["reply"] = "네, 상담원에게 바로 연결해 드리겠습니다."
        elif agent_kb.ready(d["category"]):
            back = before if d.get("visit") else "본인 거래 확인" if d.get("asks") else None
            out["답변"] = answer(d["category"], text, state.history, back)
            tail = out["답변"].get("끝말")
            out["reply"] = out["답변"]["답"] + ("\n\n" + fraud_check.remind(work).reply if d.get("asks") else f"\n\n{tail}" if tail else f"\n\n이어서 {back} 문의를 도와드리겠습니다." if back and out["답변"]["사실"] else "")
        elif d["urgency"] == "긴급":
            out["reply"] = (f"급한 {d['category']} 문의로 확인했습니다. 기다리지 않으시도록 {d['category']} 담당 상담원에게 먼저 연결해 드리겠습니다.")
        elif searchable:
            out["답변"] = docs_reply(d["category"])
            out["reply"] = out["답변"]["답"] + (f"\n\n{doc_answer.OFFER}" if out["답변"].get("상담원 연결") == "안내 후" else "")
        elif before == d["category"]:
            out["reply"] = f"네, {d['category']} 문의를 이어서 확인했습니다. {d['category']} 지식베이스가 아직 준비 중이라 담당 상담원이 안내해 드리겠습니다."
        else:
            out["reply"] = (f"{d['category']} 문의로 확인했습니다. {d['category']} 지식베이스는 아직 준비 중이라 자동 답변을 드리지 않고, "
                            f"{d['category']} 담당 상담원에게 연결해 드리겠습니다.")
        out["연결 까닭"] = None if declined else handoff_why(d, done, out["답변"], bool(extra))
        a = out["답변"]
        lost = out["연결 까닭"] and not done and d["action"] == "담당" and d["category"] != "사기" and d["urgency"] != "긴급" and not task.blocked(state) and not (a and (a["사실"] or a.get("고정")))
        if lost and last != turn.CATCH and (u := turn.unclear(state, text)):   # 답을 못 찾은 까닭이 말을 못 알아들어서일 수 있다. 넘기기 전에 한 번 되묻는다(12-30 사용자 요청)
            out["되물을지"] = {**u, "비용": cost(u["모델"], u["입력"], u["출력"])}
            if u["되묻기"]:
                out["reply"], out["연결 까닭"] = turn.CATCH, None
                d["reason"] += ", 알아듣지 못해 되물음"
        turn.apply(state, text, d)
        if state.current == "일반" and d["action"] == "담당" and not ending:
            state.vague = not done   # 일반에서 처리한 일이 없으면 지킬 용건도 없다. 다음 말에서 담당을 다시 정한다
        if done and done.view:
            out["화면"] = done.view
        record = extra + done.record if done else told["기록"] if told else out["reply"]   # 조회 결과는 모델과 기록에 넣지 않는다
        turn.add_reply(state, record)
        out["읽을 말"] = extra + unspoken(done) if done and done.safe else out["reply"]   # 조회 결과는 음성 모델에도 보내지 않는다
        out["업무"] = {**work.view(), "처리": done.action if done else None}
        out["처리한 일"] = done.safe if done and done.action == "업무" else None
        out["상태"] = {k: v for k, v in state.to_dict().items() if k != "history"}
        costs = [x["비용"] for x in (j, c, t, out["답변"], out.get("되물을지")) if x and x.get("비용") is not None]
        out["비용 합"] = sum(costs) if costs else None
        out["걸린 초"] = time.perf_counter() - began
        history.save(sid, raw_turn({**out, "reply": record}))
        out["인계"] = handoff.build(history.read(sid)["말"])
        return out


def verify(sid: str, body: dict) -> dict:
    """번호 전용 입력창. 받은 값은 비교에만 쓰고 모델·기록·오류 글에 넣지 않는다."""
    state, work, lock = session(sid)
    with lock:
        name = work.view()["업무"]
        done = task.verify(work, state, bank(), **{k: str(body.get(k) or "")[:20] for k in ("account", "name", "birth", "pin")})
        state.history.append({"role": "고객", "text": "(본인 확인 창에 입력함)"})
        turn.add_reply(state, done.record)
        if state.checking and done.action == "상담원":
            turn.confirm(state)
        view = {k: v for k, v in state.to_dict().items() if k != "history"}
        history.save(sid, {"고객": "(본인 확인 창에 입력함)", "상담": done.record, "담당": state.current, "처리": done.action, "잠깐": False,
                           "이유": f"{name} 본인 확인", "긴급도": "일반", "가린 정보": {}, "쓴 사실": [f["id"] for f in done.facts], "상태": view, "비용": 0,
                           "연결 까닭": done.why, **seen(work.view()), "처리한 일": done.safe if done.action == "업무" else None, "업무 이름": name})
        return {"인계": handoff.build(history.read(sid)["말"]), "reply": done.reply, "읽을 말": unspoken(done) if done.safe else done.reply, "기록": done.record, "화면": done.view, "업무": {**work.view(), "처리": done.action}, "상태": view, "근거": done.facts}


def pick(sid: str, bank_id: str, name: str, context: dict) -> dict:
    """화면의 버튼(A2UI event). 자료에 있는 값만 받는다. 수수료를 물으며 상황을 말한 고객이 받은 때를 고른 경우에만 모델을 부른다. 고객이 직접 쓴 글은 받지 않는다."""
    began = time.perf_counter()
    state, work, lock = session(sid)
    with lock:
        if bank_id and not state.history:
            task.rules(bank_id)
            work.bank = bank_id
        if name == "loan":
            n = context.get("n")
            if work.stage != "대출" or not work.verified() or not isinstance(n, int) or not 1 <= n <= len(bank().loans(work.customer)):
                raise ValueError("지금은 고를 수 없는 버튼입니다")
            work_name, work.account = work.view()["업무"], n - 1
            done = task._run(work, state, bank())
            label, reply, record, view, facts, why, handled = f"{n}번 대출", done.reply, done.record, done.view, done.facts, done.why, done.action
        else:
            got = cases.pick(work.bank or task.banks()["default"], name, context)
            if not got:
                raise ValueError("모르는 버튼입니다")
            label, case = got
            mine = bool((work.ask or {}).get("mine") and case.fee and case.fee["id"] not in (None, "unknown"))   # 받은 때를 묻기 전에 상황을 말했다
            a = doc_answer.fee_reply(work.bank or task.banks()["default"], case, f"{label}에 받았어요", state.history) if mine else None
            a, work_name, done = a or doc_answer.case_reply(case), None, None
            if work.stage is None:
                work.ask = case.ask
            if case.fee and case.fee["id"] and case.fee["id"] != "unknown":
                work.fee = {k: case.fee[k] for k in ("id", "loan")}
            reply, record, view, facts, why, handled = a["답"], a["기록"], a["화면"], a["사실"], None, "안내"
        said = f"(화면에서 고름: {label})"
        state.history.append({"role": "고객", "text": said})
        turn.add_reply(state, record)
        if state.current is None:
            state.current = "대출"
            state.visited.append("대출")
        seen_state = {k: v for k, v in state.to_dict().items() if k != "history"}
        history.save(sid, {"고객": said, "상담": record, "담당": state.current, "처리": handled, "잠깐": False, "이유": "화면 버튼", "긴급도": "일반", "가린 정보": {}, "쓴 사실": [f["id"] for f in facts],
                           "상태": seen_state, "비용": a["비용"] if name != "loan" else 0, "연결 까닭": why, **seen(work.view()), "처리한 일": done.safe if done and done.action == "업무" else None, "업무 이름": work_name})
        return {"고름": label, "reply": reply, "읽을 말": unspoken(done) if done and done.safe else reply, "기록": record, "화면": view, "근거": facts, "업무": {**work.view(), "처리": handled}, "상태": seen_state,
                "인계": handoff.build(history.read(sid)["말"]), "걸린 초": time.perf_counter() - began}


def seen(view: dict) -> dict:
    """상담원 인계에 쓰는 업무 상태."""
    return {"은행": view["은행"], "본인 확인": view["본인 확인"], "틀린 횟수": view["틀린 횟수"]}


def handoff_why(d: dict, done: task.Result | None, a: dict | None, said_first: bool) -> str | None:
    """고객에게 상담원 연결을 말한 까닭. 말하지 않았으면 None. said_first: 업무 안내 앞에 답(a)을 붙여 말했는가."""
    if done and done.action == "상담원":
        return done.why
    if d["action"] == "상담원":
        return handoff.ASKED
    if d["action"] == "되묻기" or done and not said_first:   # 되묻는 중이거나 업무 안내만 말했다(찾지 못한 문서 답은 말하지 않는다)
        return None
    if a is None:
        return f"{d['category']} 담당의 답변 자료가 아직 없음"
    if d.get("visit") or d.get("asks") or a.get("상담원 연결") != "즉시" and (a["사실"] or a.get("문서")):
        return None
    if a.get("고정"):
        return None
    if a.get("문서"):
        return "답의 일부가 문서와 맞는지 확인되지 않아 말하지 않음" if a["사실"] else "은행 공식 문서에서 답을 찾지 못함"
    return "바로 연결해야 하는 사기 상황" if a["사실"] else "사기 담당 자료에 맞는 안내가 없음"


def raw_turn(out: dict) -> dict:
    """기록에 남길 것. 가린 말만 넣는다."""
    d, a = out["결정"], out["답변"]
    return {"고객": out["고객 말"], "상담": out["reply"], "담당": d["category"], "처리": out["업무"]["처리"] or d["action"], "잠깐": bool(d.get("visit")), "이유": d["reason"],
            "긴급도": d["urgency"], "가린 정보": out["가린 정보"], "쓴 사실": [f["id"] for f in (a["사실"] if a else out.get("확인 단계", {}).get("근거", []))], "상태": out["상태"], "비용": out["비용 합"],
            "연결 까닭": out["연결 까닭"], "일부만 답함": bool(a and a.get("문서") and a.get("상담원 연결") == "안내 후"), **seen(out["업무"]), "처리한 일": out["처리한 일"]}


# ---------------------------------------------------------------- 고객 페이지와 상담원 페이지
_details: dict[str, dict[int, dict]] = {}   # 상담마다 {몇 번째 말: AI 판단 과정}. 상담원 페이지에서만 본다. 서버를 끄면 사라진다
_assist: dict[str, tuple[int, object]] = {}   # 상담마다 (몇 번째 말까지 본 것인지, 만드는 중이거나 만든 추천)
_desk_lock = threading.Lock()
_topics: dict[str, dict] = {}   # 상담마다 상담원 상담 중 이야기하는 업무와 사기 의심이 있었는지. 서버를 끄면 사라진다


def look(turns: list[dict], text: str) -> dict:
    """상담원이 상담하는 동안 고객이 한 말의 용건. 담당을 바꾸지 않고 상담원에게 보여 주기만 한다. turns: 이 말 앞까지의 기록.
    돌려주는 것: 담당(다른 용건일 때만), 업무(tasks.yaml의 이름), 사기 의심, 갈래(이 말이 어느 담당의 이야기인지)."""
    state = turn.State(**turns[-1]["상태"]) if turns else turn.State()
    state.history = [{"role": r, "text": t[r]} for t in turns for r in ("고객", "상담") if t[r]]
    j = turn.judge(state, text)
    if j["answers"] is None:
        return {"담당": None, "업무": None, "사기": False, "갈래": None}
    d = turn.decide(state, j)
    if d["reason"] == "사기 의심":
        return {"담당": "사기", "업무": None, "사기": True, "갈래": "사기"}
    cat = top4_kb.name_of()[j["answers"]["category"]["choice"]]
    name = task.judge(text, state.history, category=cat)["업무"] if cat != "사기" else "none"
    known = name in task.cfg()["tasks"]
    return {"담당": cat if known else d["category"] if d["category"] != state.current else None, "업무": name if known else None, "사기": False, "갈래": cat}


def _follow(topic: dict, new: dict) -> str | None:
    """이야기하던 업무를 새 말에 맞춰 고친다. 다른 업무·사기·다른 담당 이야기로 넘어가면 바꾸고, 아니면 그대로 둔다."""
    now = topic["업무"]
    if new["업무"] or new["사기"] or now and new["갈래"] and new["갈래"] != task.info(now).get("cat", "일반"):
        now = new["업무"]
    topic.update({"업무": now, "사기": topic["사기"] or new["사기"]})
    return now


def prepare(turns: list[dict], bank_id: str, name: str | None, topic: dict | None = None) -> dict:
    """상담원 화면의 추천 답변·자료. 상담원 상담 중에 한 말이면 새 용건인지 먼저 보고, AI가 직접 할 수 있는 업무면 '맡기기'를,
    은행 앱에서 하는 업무면 '앱 안내'를 붙인다. topic: 이 상담에서 이야기하던 업무(_topics). '스마트폰으로 할게요'처럼 이어지는 말에 쓴다."""
    import assist
    i = next((i for i in range(len(turns) - 1, -1, -1) if turns[i]["고객"]), None)
    if i is None or turns[i].get("말한 이") != "고객":
        return assist.build(turns, bank_id, name)
    new = look(turns[:i], turns[i]["고객"])
    topic = {} if topic is None else topic
    if "업무" not in topic:   # 상담원에게 처음 한 말이거나 서버를 다시 켰다. 앞말 3개까지(AI에게 한 말도)를 한꺼번에 다시 읽는다
        topic.update({"업무": None, "사기": False})
        old = [k for k in range(i) if turns[k]["고객"] and not turns[k]["고객"].startswith("(") and handoff.why(turns[k]) != handoff.ASKED][-3:]
        with ThreadPoolExecutor(3) as pool:
            for was in list(pool.map(lambda k: look(turns[:k], turns[k]["고객"]), old)):
                _follow(topic, was)
    now = _follow(topic, new)
    name = now or (None if new["담당"] else name)
    out = {**assist.build(turns, bank_id, name, new["담당"]), "사기": new["사기"], "새 업무": None, "맡기기": None, "앱 안내": None}
    risky = topic["사기"] or task.blocked(turn.State(**turns[-1]["상태"]))
    if now and not risky and task.app_card(bank_id, now):
        out["앱 안내"] = {"업무": now, "이름": task.info(now)["name"], "앱": task.rules(bank_id)["app"]["name"]}
    if new["업무"]:
        info = task.info(name)
        out["새 업무"] = info["name"]
        if info.get("ready") and task.case(bank_id, name)["how"] == "전화" and not topic["사기"] and not task.blocked(turn.State(**turns[-1]["상태"]), info["kind"] != "조회"):
            out["맡기기"] = {"업무": name, "이름": info["name"], "말": i}
    return out


def start_assist(sid: str, turns: list[dict]) -> None:
    """추천 답변을 뒤에서 만든다. 고객의 답을 기다리게 하지 않는다."""
    work = session(sid)[1]
    last = max(_details.get(sid) or [-1])
    name = ((_details.get(sid, {}).get(last) or {}).get("업무 판단") or {}).get("업무")
    with _desk_lock:
        if _assist.get(sid, (0,))[0] >= len(turns):
            return
        job = _pool.submit(prepare, turns, work.bank or task.banks()["default"], name if name in task.cfg()["tasks"] else None, _topics.setdefault(sid, {}))
        _assist[sid] = (len(turns), job)
    job.add_done_callback(lambda _: live.notify())


def settle(sid: str, out: dict | None = None, first: float | None = None) -> None:
    """고객 페이지에서 온 말 하나를 처리한 뒤 상담함을 갱신한다. out: chat()의 결과."""
    turns = history.read(sid)["말"]
    if out:
        with _desk_lock:
            while len(_details) >= MAX_SESSIONS and sid not in _details:
                old = next(iter(_details))
                _details.pop(old), _assist.pop(old, None), _topics.pop(old, None)
            _details.setdefault(sid, {})[len(turns) - 1] = {**{k: v for k, v in out.items() if k not in ("reply", "화면", "인계")}, "first": first or out["걸린 초"]}
    handed = bool(handoff.why(turns[-1]))
    live.said(sid, handed)
    if handed:
        start_assist(sid, turns)


def for_customer(out: dict) -> dict:
    """고객 페이지로 보낼 것만 남긴다. 판단 과정, 모델에 보낸 글, 비용, 연결 까닭은 보내지 않는다."""
    a = out.get("답변") or {}
    facts = a.get("사실") or (out.get("확인 단계") or {}).get("근거") or out.get("근거") or []
    keep = ("source", "quote", "page", "label", "title")
    return {"reply": out["reply"], "고름": out.get("고름"), "화면": out.get("화면"), "근거": [{k: f.get(k) for k in keep} for f in facts],
            "업무": {k: (out.get("업무") or {}).get(k) for k in ("업무", "입력창")}, "상담원 대기": live.status(out["sid"]) == "대기"}


def voice_ask(sid: str, bank_id: str, text: str) -> tuple[dict, str | None]:
    """음성으로 들은 고객 말 하나. 글로 보낸 것과 똑같이 처리한다. (화면에 보낼 것, 읽을 글). 상담원이 받은 상담이면 상담원에게 전하고 읽을 글은 None."""
    if live.status(sid) == "상담원" and to_staff(sid, text):
        return {"고객 말": protect(text)[0]}, None
    by = voice.by_voice.set(True)
    try:
        out = chat(text, sid, bank_id)
        voice.by_voice.reset(by)   # 상담원에게 주는 추천 답변은 글 상담의 모델로 만든다
        by = None
        settle(sid, out)
        return {**for_customer({**out, "sid": sid}), "고객 말": out["고객 말"]}, out["읽을 말"]
    except Exception as e:  # noqa: BLE001  고객에게는 답하지 못했다고만 한다
        print("답하지 못함(음성):", f"{type(e).__name__}: {e}"[:1500], flush=True)
        live.notify("auth" if is_auth_error(e) else "error")
        return {"error": SORRY, "고객 말": protect(text)[0]}, SORRY
    finally:
        if by:
            voice.by_voice.reset(by)


def staff_said(sid: str, raw: str) -> None:
    """상담원이 통화에서 한 말을 받아쓴 글. 잘못 받아쓸 수 있어 고객 화면에는 보내지 않고, 가려서 기록에만 남긴다."""
    state, work, lock = session(sid)
    with lock:
        if live.status(sid) != "상담원":
            return
        text, masked = protect(raw)
        turn.add_reply(state, text)
        history.save(sid, {**note(state, work, "", text, masked), "받아씀": True})
    live.notify()


def unspoken(done: task.Result) -> str:
    """조회한 내용이 든 답 대신 음성으로 읽을 말."""
    return voice.SCREEN + (" 상담원에게도 연결해 드리겠습니다." if done.action == "상담원" else "")


def note(state: turn.State, work: task.Work, customer: str, staff: str, masked: dict) -> dict:
    """사람 상담원과 나눈 말 한 번의 기록."""
    return {"고객": customer, "상담": staff, "말한 이": "고객" if customer else "상담원", "담당": state.current, "처리": "상담원 상담", "잠깐": False, "이유": "상담원과 대화", "긴급도": state.urgency,
            "가린 정보": masked, "쓴 사실": [], "상태": {k: v for k, v in state.to_dict().items() if k != "history"}, "비용": 0, "연결 까닭": None, **seen(work.view()), "처리한 일": None}


def to_staff(sid: str, raw: str) -> dict | None:
    """상담원이 받은 상담에서 고객이 한 말. AI는 답하지 않고 가린 말을 상담원에게 전한다. 그사이 상담원 상담이 끝났으면 None."""
    state, work, lock = session(sid)
    with lock:
        if live.status(sid) != "상담원":
            return None
        text, masked = protect(raw)
        text = protect_next(next((h["text"] for h in reversed(state.history) if h["role"] == "고객"), ""), task.hide(work, text))
        state.history.append({"role": "고객", "text": text})
        history.save(sid, note(state, work, text, "", masked))
        turns = history.read(sid)["말"]
    live.said(sid)
    start_assist(sid, turns)
    return {"전달": True}


def staff_accept(sid: str) -> dict:
    state, work, lock = session(sid)
    with lock:
        if live.accept(sid):
            work.stop()   # 하던 본인 확인 창을 닫는다
            voice.human(sid, True)
            turns = history.read(sid)["말"]
        else:
            turns = None
    if turns:
        start_assist(sid, turns)
    return {"ok": True}


def staff_reply(sid: str, raw: str) -> dict:
    """상담원의 답장. 고객에게는 쓴 그대로 보내고, 기록에는 가린 말만 남긴다."""
    state, work, lock = session(sid)
    with lock:
        live.tell(sid, raw)
        text, masked = protect(raw)
        turn.add_reply(state, text)
        history.save(sid, note(state, work, "", text, masked))
    live.notify()
    return {"ok": True}


def offered(sid: str, what: str) -> dict | None:
    """상담원 화면에 지금 보여 주고 있는 제안('맡기기' | '앱 안내')."""
    job = _assist.get(sid, (0, None))[1]
    return job.result().get(what) if job and job.done() and not job.exception() else None


def staff_app(sid: str) -> dict:
    """상담원이 고객 창에 앱 열기 버튼을 보낸다. 글과 버튼은 은행 규칙표에 확인해 둔 것만 쓴다."""
    state, work, lock = session(sid)
    with lock:
        offer = offered(sid, "앱 안내")
        bank_id = work.bank or task.banks()["default"]
        card = task.app_card(bank_id, offer["업무"]) if offer and not task.blocked(state) else None
        if not card:
            raise ValueError("지금은 앱 안내를 보낼 수 있는 문의가 아닙니다")
        text = f"{task.case(bank_id, offer['업무'])['guide']} 앱에서 하시려면 아래 버튼을 눌러 주세요."
        live.tell(sid, text, card)
        record = f"{text} [{offer['앱']} 앱 열기 버튼을 보냄]"
        turn.add_reply(state, record)
        history.save(sid, note(state, work, "", record, {}))
    live.notify()
    return {"ok": True}


def staff_to_ai(sid: str) -> dict:
    """상담원이 고객의 마지막 문의를 AI에게 맡긴다. 화면에 보여 준 업무를 그대로 시작하므로 모델을 다시 부르지 않는다."""
    state, work, lock = session(sid)
    with lock:
        if live.status(sid) != "상담원":
            raise ValueError("상담 중인 상담이 아닙니다")
        turns = history.read(sid)["말"]
        offer = offered(sid, "맡기기")
        if not offer or any(t["고객"] for t in turns[offer["말"] + 1:]):   # 그 뒤에 고객이 다른 말을 했다
            raise ValueError("지금은 AI에게 맡길 수 있는 문의가 아닙니다")
        done = task.start(work, state, offer["업무"], turns[offer["말"]]["고객"], bank())
        if done.action != "업무":
            raise ValueError(f"AI가 처리할 수 없어 맡기지 않았습니다. {done.why or done.reply}")
        said, cat = f"(상담원이 AI에게 맡김: {offer['이름']})", task.info(offer["업무"]).get("cat", "일반")
        state.history.append({"role": "고객", "text": said})
        turn.add_reply(state, done.record)
        if state.current != cat:
            state.current = cat
            state.visited.append(cat)
        view = {k: v for k, v in state.to_dict().items() if k != "history"}
        history.save(sid, {"고객": said, "상담": done.record, "담당": cat, "처리": done.action, "잠깐": False, "이유": "상담원이 AI에게 맡김", "긴급도": "일반", "가린 정보": {}, "쓴 사실": [f["id"] for f in done.facts],
                           "상태": view, "비용": 0, "연결 까닭": None, **seen(work.view()), "처리한 일": done.safe if work.stage is None else None, "업무 이름": offer["이름"]})
        live.finish(sid, offer["이름"], for_customer({"reply": done.reply, "화면": done.view, "근거": done.facts, "업무": work.view(), "sid": sid}))
        voice.human(sid, False, unspoken(done) if done.safe else done.reply)
    return {"ok": True}


def desk_list() -> list[dict]:
    """상담함 목록. 상담원을 기다리는 상담이 먼저, 그다음 최근 것부터."""
    import assist
    out = []
    for sid, r in live.rows().items():
        try:
            t = history.read(sid)["말"]
        except KeyError:
            continue
        said = [x["고객"] for x in t if x["고객"] and not x["고객"].startswith("(")]
        last = next((x for x in reversed(t) if handoff.why(x)), None)
        out.append({"id": sid, **r, "음성": voice.on_line(sid), "첫말": said[0] if said else t[0]["고객"], "문의": assist.question(t), "마지막 말": (t[-1]["고객"] or t[-1]["상담"]), "고객 차례": t[-1].get("말한 이") == "고객", "담당": t[-1]["상태"]["current"], "긴급도": t[-1]["상태"]["urgency"],
                    "은행": next((x["은행"] for x in reversed(t) if x.get("은행")), None), "까닭": handoff.why(last) if last else None, "말 수": len(said)})
    order = {"대기": 0, "상담원": 1, "AI": 2}   # 기다리는 상담은 고객이 아직 있는 것부터, 그다음 긴급한 것부터
    out.sort(key=lambda x: x["마지막"], reverse=True)
    return sorted(out, key=lambda x: (order[x["상태"]], *((not x["접속"], x["긴급도"] != "긴급") if x["상태"] == "대기" else ())))


def desk_talk(sid: str) -> dict:
    row = live.rows().get(sid)
    if row is None:
        raise KeyError(sid)
    got = history.read(sid)
    if row["상태"] != "AI" and sid not in _assist:   # 서버를 다시 켠 뒤 처음 열었다
        start_assist(sid, got["말"])
    job = _assist.get(sid)
    help_ = None
    if job:
        try:
            help_ = {"만드는 중": True} if not job[1].done() else job[1].result()
        except Exception as e:  # noqa: BLE001
            help_ = {"오류": f"{type(e).__name__}: {str(e)[:200]}", "추천": [], "자료": []}
    return {**got, **{k: row[k] for k in ("상태", "접속", "진행", "넘어온 때", "받은 때")}, "인계": handoff.build(got["말"]), "도움": help_, "판단": _details.get(sid, {})}


# ---------------------------------------------------------------- 지식베이스·자료
def source_index() -> dict:
    return {r["id"]: r for r in json.loads((SRC / "index.json").read_text(encoding="utf-8"))}


def kb_top4() -> dict:
    kb = top4_kb.load()
    return {"file": "rebuild/kb/top4.yaml", "kb": kb, "gemini_system": top4_kb.system_prompt(),
            "decision_question": top4_kb.decision_question(), "turn": turn.cfg(), "urgency": turn.urgency_cfg(), "models": judge_mod.models()}


def kb_fraud() -> dict:
    kb = fraud_kb.load()
    agents = agent_kb.summary()
    for a in agents:
        if n := docs.count(a["담당"]):
            a.update({"준비됨": True, "문서": n})
    return {"file": "rebuild/kb/fraud.yaml", "kb": kb, "sources": source_index(),
            "check": fraud_kb.check(kb), "answer_system": answer_prompt("사기", agent_kb.load("사기")), "agents": agents, "agents_check": agent_kb.check()}


def original(sid: str) -> Path | None:
    """받아 둔 원본 PDF. 목록에 있는 자료만 연다."""
    if sid.startswith("law:"):
        f = ROOT / "docs" / "laws" / f"{fraud_kb.law_article(sid)[0]}.pdf"
    elif sid.startswith("doc:"):
        f = ROOT / "docs" / "loan_sources" / "files" / f"{docs.source(sid[4:])['id']}.pdf"
    else:
        name = source_index()[sid].get("파일")
        f = SRC / name if name else None
    return f if f and f.exists() and f.suffix == ".pdf" else None


def loan_sources() -> list[dict]:
    today = date.today().isoformat()
    n = {}
    for c in docs.chunks("대출"):
        n[c["id"].rsplit(".", 1)[0]] = n.get(c["id"].rsplit(".", 1)[0], 0) + 1
    return [{"id": "doc:" + r["id"], "은행": "공공기관" if r["bank"] == docs.COMMON else doc_answer.bank_name(r["bank"]), "제목": r["title"], "주소": r["url"], "받은 날": r["받은 날"],
             "유효 끝": r.get("유효 끝"), "지남": bool(r.get("유효 끝") and r["유효 끝"] < today), "PDF": original("doc:" + r["id"]) is not None, "조각": n.get(r["id"], 0)}
            for r in json.loads((ROOT / "docs/loan_sources/index.json").read_text(encoding="utf-8"))]


def loan_fixed() -> dict:
    """대표 질문의 고정 답과 근거. 근거를 쓸 수 없는 답은 '사용'이 거짓이고 문서 검색으로 답한다."""
    c = fixed.cfg()
    rows = [{"질문": t["name"], "은행": doc_answer.bank_name(b), "문장": [x["s"] for x in c["answers"][b].get(k, [])], "사용": bool(got := fixed.answer(b, k)),
             "근거": [doc_answer.fact("대출", g) for g in {g["id"]: g for x in got or [] for g in x["근거"]}.values()],
             "유효 끝": min((g["until"] for x in got or [] for g in x["근거"] if g["until"]), default=None)} for k, t in c["topics"].items() if k not in cases.VIEW_TOPICS for b in c["answers"]]
    return {"파일": "rebuild/kb/loan_fixed.yaml", "검사": fixed.check(), "답": rows}


def loan_cases() -> list[dict]:
    """대출 시험 41문장의 정답과 마지막 시험 결과. AI Hub 문장이라 이 PC의 data/ 안에만 있고 GitHub에는 올리지 않는다."""
    folder = ROOT / "data" / "rebuild" / "eval"
    if not (folder / "loan_cases.json").exists():
        return []
    f = folder / "speed_final.json"
    done = {r["n"]: r for r in json.loads(f.read_text(encoding="utf-8"))} if f.exists() else {}
    title = {c["id"]: c for c in docs.chunks("대출")}
    out = []
    for c in json.loads((folder / "loan_cases.json").read_text(encoding="utf-8")):
        r = done.get(c["n"], {})
        ok = None if not r or "오류" in r else (r["찾음"] and all(re.search(p, r["답"]) for p in c["꼭"])) if c["근거"] else not r["찾음"]
        out.append({"n": c["n"], "질문": c["질문"], "은행": doc_answer.bank_name(c["은행"]), "근거": c["근거"], "꼭": c["꼭"],
                    "정답 자료": [doc_answer.fact("대출", title[i]) for i in c["근거 조각"] if i in title][:6],
                    "답": r.get("답"), "찾음": r.get("찾음"), "맞음": ok, "쓴 자료": [doc_answer.fact("대출", x) for x in r.get("근거", [])], "초": r.get("첫 문장")})
    return out


def source(sid: str) -> dict:
    if sid.startswith("law:"):
        name, text = fraud_kb.law_article(sid)
        return {"id": sid, "기관": "국가법령정보센터", "내용": f"{name} {sid.rsplit(' ', 1)[1]}",
                "파일": f"docs/laws/{name}.pdf", "PDF": original(sid) is not None, "text": text}
    if sid.startswith("doc:"):
        r = docs.source(sid[4:])
        return {"유효 끝": r.get("유효 끝"), "PDF": original(sid) is not None, "id": sid, "기관": "공공기관" if r["bank"] == docs.COMMON else doc_answer.bank_name(r["bank"]), "내용": r["title"], "주소": r["url"], "받은 날": r["받은 날"], "text": r["text"]}
    meta = source_index().get(sid)
    if meta is None:
        raise KeyError(sid)
    return {**meta, "PDF": original(sid) is not None, "text": (SRC / "text" / f"{sid}.txt").read_text(encoding="utf-8")}


# ---------------------------------------------------------------- HTTP
PAGES = {"/": ("customer.html", "text/html"), "/staff": ("staff.html", "text/html"), "/common.css": ("common.css", "text/css"), "/common.js": ("common.js", "text/javascript"),
         "/voice.js": ("voice.js", "text/javascript"), "/line.js": ("line.js", "text/javascript"), "/photo.js": ("photo.js", "text/javascript"), "/mic.js": ("mic.js", "text/javascript")}
ICONS = {"/icon-180.png", "/icon-512.png"}
# 휴대폰(같은 와이파이)에 여는 것은 고객 페이지가 쓰는 주소뿐이다. 상담원 페이지, 상담 기록, 로그인은 이 PC에서만 열린다
PHONE_GET = {"/", "/common.css", "/common.js", "/voice.js", "/photo.js", "/line.js", "/mic.js", "/manifest.webmanifest", "/api/live", "/api/banks", "/api/virtual-customers", "/api/source", "/api/original"}
PHONE_POST = {"/api/chat", "/api/photo", "/api/verify", "/api/pick", "/api/virtual-reset"}
PHONE_KEY = ROOT / "data" / "rebuild" / "phone_key.txt"
SID = re.compile(r"[A-Za-z0-9-]{8,64}")
MAX_BODY, MAX_TEXT = 64 * 1024, 1000   # 한 요청의 크기(바이트), 고객 말 한 번의 글자 수
LOCAL = {"127.0.0.1", "localhost"}
# 화면은 이 서버의 파일과 요청만 쓰고, 다른 사이트 안에 끼워 넣을 수 없다
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'{voice}; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
SORRY = "지금은 답변을 드리지 못했습니다. 잠시 뒤 같은 말을 다시 보내 주세요."


class Handler(BaseHTTPRequestHandler):
    start_url = "/"
    poll = False   # 고객 페이지가 새 소식을 물어보게 할 것인가(외부 주소)
    voice_port = None   # 음성 상담을 받는 주소. 없으면 화면에 마이크 버튼이 나오지 않는다

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if ctype.startswith("text/html"):
            self.send_header("Content-Security-Policy", CSP.replace("{voice}", self._voice_hosts()))
        self.end_headers()
        self.wfile.write(body)

    def _voice_hosts(self) -> str:
        if not self.voice_port:
            return ""
        return f" wss://{self.site}" if isinstance(self.voice_port, str) else "".join(f" ws://{h}:{self.voice_port}" for h in sorted(LOCAL))

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def _allowed(self) -> bool:
        """이 PC의 주소로 온 요청만 받는다. 다른 사이트가 자기 주소를 127.0.0.1로 돌려 상담 기록을 읽거나 요청을 보내는 것을 막는다."""
        host = urllib.parse.urlsplit("//" + (self.headers.get("Host") or "")).hostname
        origin = self.headers.get("Origin")
        if host in LOCAL and (not origin or urllib.parse.urlsplit(origin).netloc == self.headers.get("Host")):
            return True
        self.close_connection = True
        self._send(403, b"forbidden", "text/plain")
        return False

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:
        if not self._allowed():
            return
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path in PAGES:
                name, kind = PAGES[u.path]
                self._send(200, (APP / name).read_bytes(), kind + "; charset=utf-8")
            elif u.path in ICONS:
                self._send(200, (APP / u.path[1:]).read_bytes(), "image/png")
            elif u.path == "/manifest.webmanifest":   # 홈 화면에 추가했을 때의 이름, 아이콘, 첫 주소
                self._send(200, json.dumps({"name": "FinBridge 상담", "short_name": "FinBridge", "lang": "ko", "start_url": self.start_url, "scope": "/", "display": "standalone",
                                            "background_color": "#eef2f7", "theme_color": "#2a55c3", "icons": [{"src": p, "sizes": f"{n}x{n}", "type": "image/png"} for p, n in (("/icon-180.png", 180), ("/icon-512.png", 512))]},
                                           ensure_ascii=False).encode("utf-8"), "application/manifest+json; charset=utf-8")
            elif u.path == "/api/live":
                self._live(q["id"][0])
            elif u.path == "/api/staff/events":
                self._staff_events()
            elif u.path == "/api/staff/phone":
                self._json(Demo.view())
            elif u.path == "/api/staff/list":
                self._json(desk_list())
            elif u.path == "/api/staff/talk":
                self._json(desk_talk(q["id"][0]))
            elif u.path == "/api/kb/top4":
                self._json(kb_top4())
            elif u.path == "/api/kb/fraud":
                self._json(kb_fraud())
            elif u.path == "/api/source":
                self._json(source(q["id"][0]))
            elif u.path == "/api/original":
                f = original(q["id"][0])
                if not f:
                    raise KeyError(q["id"][0])
                self._send(200, f.read_bytes(), "application/pdf")
            elif u.path == "/api/loan-sources":
                self._json(loan_sources())
            elif u.path == "/api/loan-fixed":
                self._json(loan_fixed())
            elif u.path == "/api/loan-cases":
                self._json(loan_cases())
            elif u.path == "/api/auth":
                self._json(adc_status())
            elif u.path == "/api/auth/login":
                self._json(login_state())
            elif u.path in STRUCTURES:
                with _draw_lock:
                    self._send(200, STRUCTURES[u.path].svg().encode("utf-8"), "image/svg+xml; charset=utf-8")
            elif u.path == "/api/history":
                self._json({**(got := history.read(q["id"][0])), "인계": handoff.build(got["말"])} if "id" in q else history.listing())
            elif u.path == "/api/virtual-customers":
                self._json(bank().test_customers())
            elif u.path == "/api/banks":
                self._json({"poll": self.poll, "default": task.banks()["default"], "checked": task.banks()["checked"], "banks": task.banks()["banks"], "voice": self.voice_port})
            elif u.path == "/api/config":
                self._json({"models": judge_mod.models(), "gemini_api": gemini_api(), "price": PRICE, "voice": self.voice_port,
                            "keys": {k: bool(os.environ.get(k)) for k in KEYS}})
            else:
                self._send(404, b"not found", "text/plain")
        except (KeyError, ValueError) as e:
            self._json({"error": f"없는 자료: {e}"}, 404)

    def _events_open(self) -> None:
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()

    def _live(self, sid: str) -> None:
        """고객 페이지: 상담원이 들어옴, 상담원의 말, 상담 끝을 바로 받는다. 연결이 끊기면 받은 번호 뒤부터 다시 받는다."""
        if not SID.fullmatch(sid):
            raise ValueError("상담 번호가 잘못됨")
        at = self.headers.get("Last-Event-ID") or ""
        at = int(at) if at.isdigit() else 0
        self._events_open()
        live.connect(sid, 1)
        try:
            while True:
                news = live.customer_news(sid, at)
                if at > live.sent(sid):   # 서버를 다시 켜서 번호가 처음부터 시작됐다
                    at, news = 0, live.customer_news(sid, 0, 0)
                for at, x in news:
                    self.wfile.write(f"id: {at}\ndata: {json.dumps(x, ensure_ascii=False)}\n\n".encode("utf-8"))
                if not news:
                    self.wfile.write(b": \n\n")
                self.wfile.flush()
        except OSError:
            pass
        finally:
            live.connect(sid, -1)

    def _staff_events(self) -> None:
        """상담원 페이지: 상담함이 바뀔 때마다 알린다. 내용은 화면이 다시 받아 간다."""
        self._events_open()
        at = -1
        try:
            while True:
                v, news = live.staff_news(at)
                self.wfile.write(f"data: {news}\n\n".encode() if v != at else b": \n\n")
                self.wfile.flush()
                at = v
        except OSError:
            pass

    def _staff_post(self, body: dict) -> None:
        sid, text = str(body.get("session") or ""), str(body.get("text") or "").strip()[:1000]
        try:
            if not SID.fullmatch(sid):
                raise ValueError("상담 번호가 잘못됨")
            if self.path == "/api/staff/accept":
                return self._json(staff_accept(sid))
            if self.path == "/api/staff/app":
                return self._json(staff_app(sid))
            if self.path == "/api/staff/to-ai":
                return self._json(staff_to_ai(sid))
            if self.path == "/api/staff/finish":
                live.finish(sid)
                voice.human(sid, False)
                return self._json({"ok": True})
            if not text:
                raise ValueError("답장이 비었습니다")
            return self._json(staff_reply(sid, text))
        except (KeyError, ValueError) as e:
            self._json({"error": str(e)}, 400)

    def do_POST(self) -> None:
        if not self._allowed():
            return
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
        if self.path == "/api/staff/phone":   # 상담원이 단추를 눌렀을 때만 외부 주소를 열고 닫는다
            try:
                on = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1000)) or b"{}").get("on")
                return self._json(Demo.open() if on is True else Demo.close())
            except (RuntimeError, OSError, ValueError, AttributeError) as e:
                Demo.close()
                return self._json({"error": str(e)}, 400)
        if self.path == "/api/virtual-reset":   # 시험 화면 전용: 가상 고객의 틀린 횟수를 0으로
            attempts.clear()
            return self._json({"ok": True})
        if self.path not in ("/api/chat", "/api/photo", "/api/verify", "/api/pick", "/api/staff/accept", "/api/staff/reply", "/api/staff/finish", "/api/staff/to-ai", "/api/staff/app"):
            return self._send(404, b"not found", "text/plain")
        size = self.headers.get("Content-Length") or "0"
        if not size.isdecimal() or int(size) > (photo.MAX * 4 // 3 + 1000 if self.path == "/api/photo" else MAX_BODY):
            self.close_connection = True
            return self._json({"error": "요청이 너무 큽니다"}, 413)
        try:
            body = json.loads(self.rfile.read(int(size)) or b"{}")
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return self._json({"error": "요청이 잘못됨"}, 400)
        if self.path.startswith("/api/staff/"):
            return self._staff_post(body)
        if self.path == "/api/photo":
            try:
                got = photo.read(str(body.get("image") or ""))
                text, masked = protect(got["글"][:MAX_TEXT - 100])   # 사진은 저장하지 않는다. 가린 글만 화면에 돌려주고, 고객이 보내야 상담에 들어간다
                return self._json({"종류": got["종류"], "글": text, "가린 정보": masked})
            except ValueError as e:
                return self._json({"error": str(e)}, 400)
            except Exception as e:  # noqa: BLE001
                print("사진을 읽지 못함:", f"{type(e).__name__}: {e}"[:500], flush=True)
                return self._json({"error": "지금은 사진을 읽지 못했습니다. 내용을 글로 적어 주세요."}, 502)
        text = str(body.get("text") or "").strip()
        if len(text) > MAX_TEXT:
            return self._json({"error": f"한 번에 {MAX_TEXT:,}자까지 보낼 수 있습니다. 나눠서 보내 주세요."}, 400)
        sid = str(body.get("session") or "")
        if live.status(sid) == "상담원" and self.path != "/api/chat":
            return self._json({"error": "상담원이 상담하고 있어 이 버튼은 쓸 수 없습니다. 대화창에 적어 주세요."}, 400)
        if self.path == "/api/pick":
            try:
                context, bank_id = body.get("context"), str(body.get("bank") or "")
                if not re.fullmatch(r"[A-Za-z0-9-]{8,64}", sid) or not isinstance(context, dict) or bank_id and bank_id not in task.banks()["banks"]:
                    raise ValueError("요청이 잘못됨")
                voice.hush(sid)
                out = pick(sid, bank_id, str(body.get("name") or ""), context)
                settle(sid)
                voice.push(sid, out["읽을 말"])
                return self._json(for_customer({**out, "sid": sid}))
            except ValueError as e:
                return self._json({"error": str(e)}, 400)
        if self.path == "/api/verify":
            try:
                if not re.fullmatch(r"[A-Za-z0-9-]{8,64}", sid):
                    raise ValueError("상담 번호(session)가 잘못됨")
                voice.hush(sid)
                out = verify(sid, body)
                settle(sid)
                voice.push(sid, out["읽을 말"])
                return self._json(for_customer({**out, "sid": sid}))
            except ValueError as e:
                return self._json({"error": str(e)}, 400)
        if not text or not re.fullmatch(r"[A-Za-z0-9-]{8,64}", sid):
            return self._json({"error": "메시지가 비었거나 상담 번호(session)가 잘못됨"}, 400)
        try:
            bank_id = str(body.get("bank") or "")
            if bank_id and bank_id not in task.banks()["banks"]:
                return self._json({"error": "모르는 은행입니다"}, 400)
            if live.status(sid) == "상담원" and (told := to_staff(sid, text)):
                return self._json({"done": told})
            voice.hush(sid)
            self._stream(text, sid, bank_id)
        except Exception as e:  # 가짜 답을 만들지 않는다. 고객에게는 답하지 못했다고만 하고, 까닭은 서버 기록과 상담원 페이지에 남긴다
            print("답하지 못함:", f"{type(e).__name__}: {e}"[:1500], flush=True)
            live.notify("auth" if is_auth_error(e) else "error")
            if getattr(self, "streaming", False):
                self._line({"error": SORRY})
            else:
                self._json({"error": SORRY}, 502)

    def _line(self, obj) -> None:
        self.wfile.write(json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8") + b"\n")
        self.wfile.flush()

    def _stream(self, text: str, sid: str, bank_id: str) -> None:
        """한 줄에 하나씩: {"say": 문장} … {"done": 전체 결과}. 확인이 끝난 문장부터 보낸다."""
        self.streaming, self.close_connection = True, True
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()

        began, first = time.perf_counter(), []

        def emit(sentence: str) -> None:
            first.append(time.perf_counter() - began)
            try:
                self._line({"say": sentence})
            except OSError:   # 화면을 닫아도 답과 기록은 끝까지 만든다
                pass
        out = chat(text, sid, bank_id, emit)
        settle(sid, out, first[0] if first else None)
        voice.push(sid, out["읽을 말"])
        self._line({"done": for_customer({**out, "sid": sid})})

    def log_message(self, fmt, *args) -> None:
        print(self.address_string(), fmt % args, flush=True)


class PhoneHandler(Handler):
    """같은 와이파이의 휴대폰에서 여는 고객 페이지. 접속 키가 든 주소로 한 번 열면 쿠키로 기억한다."""
    key = ""
    fresh = False
    pages = PHONE_GET
    secure = ""
    voice_port = None   # 휴대폰 브라우저는 http 주소에서 마이크를 켜 주지 않는다

    def _site(self) -> str:
        return "%s:%d" % self.server.server_address[:2]

    def _allowed(self) -> bool:
        u = urllib.parse.urlsplit(self.path)
        host, origin = self.headers.get("Host") or "", self.headers.get("Origin")
        cookie = re.search(r"(?:^|;\s*)fb_key=([A-Za-z0-9]+)", self.headers.get("Cookie") or "")
        given = (urllib.parse.parse_qs(u.query).get("k") or [""])[0]
        known = hmac.compare_digest((cookie[1] if cookie else "").encode(), self.key.encode())
        self.fresh = u.path == "/" and self.command == "GET" and hmac.compare_digest(given.encode(), self.key.encode())
        ours = bool(host) and host == self._site() and (not origin or urllib.parse.urlsplit(origin).netloc == host)
        path = u.path in (PHONE_POST if self.command == "POST" else self.pages)
        if ours and self.key and (path and (known or self.fresh) or u.path in ICONS and self.command == "GET"):
            return True
        self.close_connection, self.fresh = True, False
        self._send(403, "접속 키가 든 주소로 열어 주세요.".encode("utf-8"), "text/plain; charset=utf-8")
        return False

    def end_headers(self) -> None:
        if self.fresh:
            self.send_header("Set-Cookie", f"fb_key={self.key}; Path=/; Max-Age=2592000; HttpOnly; SameSite=Lax{self.secure}")
        super().end_headers()

    def log_message(self, fmt, *args) -> None:
        super().log_message("%s", (fmt % args).replace(self.key, "***") if self.key else fmt % args)


class DemoHandler(PhoneHandler):
    """외부 https 주소로 여는 고객 페이지(데모). 접속 키가 있어야 하고 상담원 페이지는 열리지 않는다. https라서 휴대폰 마이크를 쓸 수 있다."""
    site = ""
    poll = True
    pages = PHONE_GET - {"/api/live"} | {"/api/news", "/voice"}
    secure = "; Secure"

    def _site(self) -> str:
        return self.site

    def do_GET(self) -> None:
        path = urllib.parse.urlsplit(self.path).path
        if path not in ("/api/news", "/voice"):
            return super().do_GET()
        if not self._allowed():
            return
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).items()}
        sid = q.get("id", "")
        if not SID.fullmatch(sid):
            return self._json({"error": "상담 번호가 잘못됨"}, 400)
        if path == "/voice":
            return self._voice(sid, q.get("bank", ""))
        after = int(q["after"]) if q.get("after", "").isdecimal() else 0
        live.connect(sid, 1)
        try:
            self._json({"news": [{"n": n, **x} for n, x in live.customer_news(sid, after if after <= live.sent(sid) else 0, 15)]})
        except OSError:
            pass
        finally:   # 다시 물어보기까지의 잠깐을 나간 것으로 보지 않는다
            t = threading.Timer(4, live.connect, (sid, -1))
            t.daemon = True
            t.start()

    def _voice(self, sid: str, bank_id: str) -> None:
        """음성 연결을 이 PC의 음성 서버로 이어 준다. 상담 번호와 은행만 넘겨서 상담원으로는 연결할 수 없다."""
        self.close_connection = True
        key = self.headers.get("Sec-WebSocket-Key") or ""
        if not Handler.voice_port or bank_id not in task.banks()["banks"] or not self.headers.get("Origin") or (self.headers.get("Upgrade") or "").lower() != "websocket" or not re.fullmatch(r"[A-Za-z0-9+/=]{16,32}", key):
            return self._send(400, b"bad request", "text/plain")
        with socket.create_connection(("127.0.0.1", Handler.voice_port), 5) as far:
            far.settimeout(None)
            far.sendall((f"GET /?id={sid}&bank={bank_id} HTTP/1.1\r\nHost: 127.0.0.1:{Handler.voice_port}\r\nOrigin: http://127.0.0.1:{Demo.page}\r\n"
                         f"Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {key}\r\n\r\n").encode())

            def back() -> None:
                try:
                    while got := far.recv(65536):
                        self.connection.sendall(got)
                except OSError:
                    pass
                finally:
                    _shut(self.connection)
            threading.Thread(target=back, daemon=True).start()
            try:
                while got := self.rfile.read1(65536):
                    far.sendall(got)
            except OSError:
                pass
            finally:
                _shut(far)


def _shut(s: socket.socket) -> None:
    try:
        s.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


class Demo:
    """상담원 페이지의 '휴대폰 연결'. 열 때마다 주소와 접속 키가 새로 바뀐다."""
    page = 8766
    server = timer = url = None
    lock = threading.Lock()

    @classmethod
    def view(cls) -> dict:
        if cls.url and not tunnel.alive():
            cls.close()
        return {"가능": tunnel.ready(), "주소": cls.url, "그림": qr.svg(cls.url) if cls.url else None, "음성": bool(Handler.voice_port), "시간": tunnel.LIMIT // 60}

    @classmethod
    def serve(cls, site: str = "") -> tuple[ThreadingHTTPServer, type]:
        key = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(16))
        kind = type("Demo_", (DemoHandler,), {"key": key, "site": site, "start_url": f"/?k={key}", "voice_port": "/voice" if Handler.voice_port else None})
        server = ThreadingHTTPServer(("127.0.0.1", 0), kind)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server, kind

    @classmethod
    def open(cls) -> dict:
        if not tunnel.ready():
            raise RuntimeError("이 PC에 cloudflared가 없습니다")
        with cls.lock:
            if not (cls.url and tunnel.alive()):
                cls._close()
                cls.server, kind = cls.serve()   # 주소를 받기 전에는 어떤 요청도 받지 않는다
                kind.site = tunnel.start(cls.server.server_port)
                cls.url = f"https://{kind.site}/?k={kind.key}"
                cls.timer = threading.Timer(tunnel.LIMIT, cls.close)
                cls.timer.daemon = True
                cls.timer.start()
        return cls.view()

    @classmethod
    def _close(cls) -> None:
        tunnel.stop()
        if cls.timer:
            cls.timer.cancel()
        if cls.server:
            cls.server.shutdown()
            cls.server.server_close()
        cls.server = cls.timer = cls.url = None

    @classmethod
    def close(cls) -> dict:
        with cls.lock:
            cls._close()
        return {"가능": tunnel.ready(), "주소": None}


def phone_server(port: int, ip: str | None = None) -> ThreadingHTTPServer:
    """이 PC의 와이파이 주소에만 연다. 키는 처음 한 번 만들어 data/에 두고 계속 쓴다."""
    if ip is None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))   # 실제로 보내지 않는다. 바깥으로 나갈 때 쓰는 주소만 알아낸다
            ip = s.getsockname()[0]
    if not PHONE_KEY.exists():
        PHONE_KEY.parent.mkdir(parents=True, exist_ok=True)
        PHONE_KEY.write_text("".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(10)), encoding="utf-8")
    key = PHONE_KEY.read_text(encoding="utf-8").strip()
    return ThreadingHTTPServer((ip, port), type("Phone", (PhoneHandler,), {"key": key, "start_url": f"/?k={key}"}))


def warm_up() -> None:
    """첫 질문이 느리지 않게 검색 자료, 로그인, 모델 연결을 미리 준비한다. 실패해도 상담 때 다시 연결한다."""
    def connect() -> None:
        try:
            if gemini_api() == "openrouter":
                return openrouter.warm_up()
            client(gemini_api()).models.count_tokens(model=judge_mod.models()["answer"]["model"], contents="준비")
        except Exception as e:  # noqa: BLE001
            print("미리 연결하지 못함:", type(e).__name__, flush=True)
    threading.Thread(target=connect, daemon=True).start()
    start = time.perf_counter()
    for a in docs.SRC:
        if docs.chunks(a):
            docs.vectors(a)
            docs.search(a, None, "준비")
    names.find("준비")
    print("이름 가리기 모델:", "준비됨" if names.ready() else "없음. 규칙으로만 가린다 (rebuild/core/names.py를 실행하면 받는다)", flush=True)
    print("사기 확인 단계 검사:", ", ".join(fraud_check.check()) or "문제 없음", flush=True)
    print("상품표 검사:", ", ".join(cases.check()) or "문제 없음", flush=True)
    print("고정 답 검사:", ", ".join(fixed.check()) or "문제 없음", flush=True)
    print(f"문서 검색 준비 {time.perf_counter() - start:.1f}초", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--gemini-api", choices=["openrouter", "vertex", "dev"], help="이번 실행만 Gemini 부르는 방식을 바꾼다")
    ap.add_argument("--phone", type=int, metavar="포트", help="같은 와이파이의 휴대폰에서 고객 페이지를 열 수 있게 한다(예: 8770)")
    ap.add_argument("--voice", type=int, metavar="포트", help="음성 상담(시험)을 연다. 음성 연결을 받을 포트(예: 8776)")
    a = ap.parse_args()
    global GEMINI_API_OVERRIDE
    GEMINI_API_OVERRIDE = a.gemini_api
    missing = [k for k in KEYS if not os.environ.get(k)]
    print(f"http://127.0.0.1:{a.port}  Gemini: {gemini_api()}" + (f"  (없는 환경 변수: {missing})" if missing else ""), flush=True)
    threading.Thread(target=warm_up, daemon=True).start()
    Demo.page = a.port
    if a.voice and os.environ.get("OPENROUTER_API_KEY"):
        Handler.voice_port = a.voice
        voice.start(a.voice, a.port, task.banks()["banks"], SimpleNamespace(ask=voice_ask, note=staff_said, ring=live.ring, changed=live.notify, taken=lambda sid: live.status(sid) == "상담원"))
        print(f"음성 상담(시험): {voice.model()}, 포트 {a.voice}", flush=True)
    if a.phone:
        try:
            phone = phone_server(a.phone)
            threading.Thread(target=phone.serve_forever, daemon=True).start()
            print("휴대폰용 고객 페이지: http://%s:%d/?k=<data/rebuild/phone_key.txt의 키>" % phone.server_address[:2], flush=True)
        except OSError as e:
            print("휴대폰용 주소를 열지 못함:", e, flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
