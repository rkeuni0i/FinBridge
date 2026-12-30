"""고객 페이지와 상담원 페이지: 넘기기, 받기, 답장, 마치기, 추천 답변. 실제 모델은 부르지 않는다."""
import json
import sys
import threading
import urllib.error
import urllib.request
from concurrent.futures import wait
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "rebuild" / "core"), str(ROOT / "rebuild" / "app"), str(ROOT / "rebuild")]
import agent  # noqa: E402
import assist  # noqa: E402
import live  # noqa: E402

SID = "test-live-0001"


@pytest.fixture
def desk(monkeypatch, tmp_path):
    live.db.wipe()
    for name, value in (("_rows", None), ("_box", {}), ("_open", {}), ("_version", 0)):
        monkeypatch.setattr(live, name, value)
    for name in ("_sessions", "_locks", "_works", "_details", "_assist", "_topics"):
        monkeypatch.setattr(agent, name, {})
    monkeypatch.setattr(assist, "build", lambda turns, bank, name=None, agent=None: {"추천": [], "자료": [], "문의": assist.question(turns), "업무": name, "담당": agent})
    monkeypatch.setattr(agent, "look", lambda turns, text: {"담당": None, "업무": None, "사기": False, "갈래": None})
    return agent


def saved() -> dict:
    with live.db.conn() as c:
        return dict(c.execute("select talk_id, data from live").fetchall())


def turn(why=None, text="대출받고 싶어요"):
    """AI가 한 번 답한 것처럼 기록한다."""
    state, work, _ = agent.session(SID)
    state.current = "대출"
    row = {**agent.note(state, work, text, "AI 답", {}), "말한 이": None, "연결 까닭": why, "처리": "상담원" if why else "담당"}
    agent.history.save(SID, row)
    out = {"고객 말": text, "걸린 초": 1.0, "reply": "AI 답", "업무 판단": None}
    agent.settle(SID, out)


def test_ai_talk_then_handoff_then_staff_then_back_to_ai(desk):
    turn()
    assert live.status(SID) == "AI" and desk.desk_list()[0]["까닭"] is None
    turn("고객이 상담원 연결을 요청함", "상담원 바꿔 주세요")
    assert live.status(SID) == "대기" and desk.desk_list()[0]["까닭"]
    with pytest.raises(ValueError):   # 받기 전에는 답장할 수 없다
        desk.staff_reply(SID, "안녕하세요")
    desk.staff_accept(SID)
    desk.staff_reply(SID, "무엇을 도와드릴까요?")
    assert desk.to_staff(SID, "한도가 궁금해요") == {"전달": True}
    assert desk.desk_list()[0]["고객 차례"]
    live.finish(SID)
    assert live.status(SID) == "AI"
    assert [x["kind"] for _, x in live.customer_news(SID, 0)] == ["join", "msg", "end"]
    assert [x["kind"] for _, x in live.customer_news(SID, 2)] == ["end"]   # 끊겼다가 이어도 못 받은 것만
    said = desk.history.read(SID)["말"]
    assert [(t["고객"], t["상담"]) for t in said[-2:]] == [("", "무엇을 도와드릴까요?"), ("한도가 궁금해요", "")]
    assert [h["text"] for h in desk.session(SID)[0].history[-2:]] == ["무엇을 도와드릴까요?", "한도가 궁금해요"]   # 다시 AI가 받을 때 이어진다


def test_personal_numbers_are_hidden_in_staff_talk(desk):
    turn("고객이 상담원 연결을 요청함")
    desk.staff_accept(SID)
    desk.to_staff(SID, "제 번호는 010-1234-5678이에요")
    desk.staff_reply(SID, "010-9876-5432로 연락드리겠습니다")
    raw = json.dumps(desk.history.read(SID), ensure_ascii=False) + json.dumps(desk.desk_talk(SID), ensure_ascii=False, default=str)
    assert "1234-5678" not in raw and "9876-5432" not in raw
    assert "9876-5432" in live.customer_news(SID, 0)[1][1]["text"]   # 고객에게는 쓴 그대로 간다
    assert "9876" not in json.dumps(saved(), ensure_ascii=False)


def test_accept_twice_joins_once_and_state_survives_restart(desk, monkeypatch):
    turn("까닭")
    desk.staff_accept(SID), desk.staff_accept(SID)
    assert len(live.customer_news(SID, 0)) == 1
    monkeypatch.setattr(live, "_rows", None)
    assert live.status(SID) == "상담원"


def test_restart_keeps_bank_and_talk(desk, monkeypatch):
    desk.session(SID)[1].bank = "woori"
    turn("까닭")
    for name in ("_sessions", "_locks", "_works", "_details", "_assist", "_topics"):
        monkeypatch.setattr(agent, name, {})
    state, work, _ = desk.session(SID)
    assert work.bank == "woori" and state.current == "대출" and not work.verified()
    assert [h["text"] for h in state.history] == ["대출받고 싶어요", "AI 답"]
    assert desk.desk_talk(SID)["도움"] is not None


def test_customer_gets_no_internal_data(desk):
    turn("까닭")
    fact = {"id": "loan:x.1", "title": "가", "source": "doc:x", "quote": "나", "page": 1, "label": "다", "from": "대출"}
    out = desk.for_customer({"reply": "답", "sid": SID, "답변": {"사실": [fact], "request": {"system_instruction": "비밀 지시"}, "비용": 1}, "연결 까닭": "내부 까닭", "인계": {"까닭": "내부"}, "결정": {"category": "대출"}, "업무": {"업무": None, "입력창": None, "틀린 횟수": 2}})
    text = json.dumps(out, ensure_ascii=False)
    assert out["상담원 대기"] and out["근거"][0]["quote"] == "나"
    assert not any(x in text for x in ("비밀 지시", "내부", "비용", "결정", "틀린 횟수"))


@pytest.fixture
def url(desk):
    server = agent.ThreadingHTTPServer(("127.0.0.1", 0), agent.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def post(url, path, **body):
    r = urllib.request.Request(url + path, json.dumps({"session": SID, **body}).encode(), {"Content-Type": "application/json"})
    try:
        return 200, json.loads(urllib.request.urlopen(r, timeout=10).read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_ai_stays_silent_while_staff_talks(desk, url, monkeypatch):
    monkeypatch.setattr(agent, "chat", lambda *a: pytest.fail("상담원이 상담하는 동안 AI가 답함"))
    turn("까닭")
    assert post(url, "/api/staff/reply", text="먼저 보냄")[0] == 400
    assert post(url, "/api/staff/accept")[0] == 200
    assert post(url, "/api/chat", text="여보세요") == (200, {"done": {"전달": True}})
    assert post(url, "/api/pick", name="x")[0] == 400 and post(url, "/api/verify")[0] == 400
    assert post(url, "/api/staff/reply", text=" ")[0] == 400
    assert post(url, "/api/staff/finish")[0] == 200 and post(url, "/api/staff/finish")[0] == 400


def test_customer_error_does_not_show_the_cause(desk, url, monkeypatch):
    def broken(*a):
        raise RuntimeError("내부 오류 내용")
    monkeypatch.setattr(agent, "chat", broken)
    code, d = post(url, "/api/chat", text="안녕하세요")
    assert d == {"error": agent.SORRY}


# ---------------------------------------------------------------- 상담원 상담 중 다른 문의 → AI에게 맡기기
def asks(desk, monkeypatch, text, name=None, cat="일반", fraud=False):
    """상담원이 받은 상담에서 고객이 말했고 추천 준비까지 끝난 것처럼 한다."""
    monkeypatch.setattr(agent, "look", lambda turns, text: {"담당": cat, "업무": name, "사기": fraud, "갈래": cat})
    desk.to_staff(SID, text)
    wait([agent._assist[SID][1]])
    return desk.desk_talk(SID)["도움"]


def test_staff_hands_new_request_to_ai(desk, monkeypatch):
    turn("까닭")
    desk.staff_accept(SID)
    help_ = asks(desk, monkeypatch, "이체 한도가 얼마예요?", "limit_check")
    assert help_["맡기기"]["이름"] == "이체 한도 확인" and help_["담당"] == "일반" and help_["업무"] == "limit_check"
    desk.staff_reply(SID, "AI 상담으로 이어 드리겠습니다.")   # 답장한 뒤에도 맡길 수 있다
    desk.staff_to_ai(SID)
    assert live.status(SID) == "AI"
    end, ai = [x for _, x in live.customer_news(SID, 0)][-2:]
    assert end == {"kind": "end", "맡김": "이체 한도 확인"} and ai["kind"] == "ai"
    assert ai["업무"] == {"업무": "이체 한도 확인", "입력창": "정보"} and "본인 확인" in ai["reply"]
    last, (state, work, _) = desk.history.read(SID)["말"][-1], desk.session(SID)
    assert last["고객"] == "(상담원이 AI에게 맡김: 이체 한도 확인)" and last["처리한 일"] is None
    assert state.current == "일반" and work.task == "limit_check"
    with pytest.raises(ValueError):   # 두 번 누름
        desk.staff_to_ai(SID)


@pytest.mark.parametrize("text, name, cat, fraud", [("한도 늘리고 싶어요", "limit_raise", "일반", False), ("검찰이 돈을 옮기래요", None, "사기", True), ("서류는요?", None, None, False)])
def test_staff_keeps_what_ai_cannot_do(desk, monkeypatch, text, name, cat, fraud):
    turn("까닭")
    desk.staff_accept(SID)
    help_ = asks(desk, monkeypatch, text, name, cat, fraud)
    assert help_["맡기기"] is None and help_["사기"] is fraud and help_["새 업무"] == ("이체 한도 올리기" if name else None)
    with pytest.raises(ValueError):
        desk.staff_to_ai(SID)
    assert live.status(SID) == "상담원"


def test_no_handing_over_after_fraud_or_a_newer_message(desk, monkeypatch):
    turn("까닭")
    desk.staff_accept(SID)
    asks(desk, monkeypatch, "잔액 알려 주세요", "balance")
    old = agent._assist[SID]
    asks(desk, monkeypatch, "아니다 됐어요", None, None)
    agent._assist[SID] = old   # 앞 문의의 버튼이 화면에 남아 있었다
    with pytest.raises(ValueError):
        desk.staff_to_ai(SID)
    desk.session(SID)[0].visited.append("사기")
    assert asks(desk, monkeypatch, "잔액 알려 주세요", "balance")["맡기기"] is None


# ---------------------------------------------------------------- 은행 앱에서 하는 업무 → 앱 열기 버튼
def test_staff_sends_app_button(desk, monkeypatch):
    turn("까닭")
    desk.staff_accept(SID)
    asks(desk, monkeypatch, "이체 한도 늘리고 싶어요", "limit_raise")
    help_ = asks(desk, monkeypatch, "스마트폰 뱅킹에서 할게요", None, None)   # 이어지는 말에도 버튼이 남는다
    assert help_["앱 안내"] == {"업무": "limit_raise", "이름": "이체 한도 올리기", "앱": "하나원큐"} and help_["업무"] == "limit_raise"
    desk._topics.clear(), desk._assist.clear()   # 서버를 다시 켰다
    monkeypatch.setattr(agent, "look", lambda turns, text: {"담당": None, "업무": "limit_raise" if "한도" in text else None, "사기": False, "갈래": None})
    desk.desk_talk(SID)
    wait([agent._assist[SID][1]])
    assert desk.desk_talk(SID)["도움"]["앱 안내"]
    desk.staff_app(SID)
    msg = live.customer_news(SID, 0)[-1][1]
    link = next(c for c in msg["화면"]["createSurface"]["components"] if c["component"] == "AppLink")
    assert msg["kind"] == "msg" and (link["name"], link["ios"], link["android"]) == ("하나원큐", "6743190232", "com.hanabank.oqf")
    assert desk.history.read(SID)["말"][-1]["상담"].endswith("[하나원큐 앱 열기 버튼을 보냄]") and live.status(SID) == "상담원"


def test_app_button_after_talking_to_ai_first(desk, monkeypatch):
    turn(None, "이체 한도 올려 주세요")   # AI에게 먼저 물었다
    turn(agent.handoff.ASKED, "상담원 바꿔 주세요")
    desk.staff_accept(SID)
    monkeypatch.setattr(agent, "look", lambda turns, text: {"담당": None, "업무": "limit_raise" if "한도" in text else None, "사기": False, "갈래": None})
    desk.to_staff(SID, "스마트폰 뱅킹에서 할게요")
    wait([agent._assist[SID][1]])
    assert desk.desk_talk(SID)["도움"]["앱 안내"]["앱"] == "하나원큐"


def test_no_app_button_when_unconfirmed_or_risky(desk, monkeypatch):
    turn("까닭")
    desk.staff_accept(SID)
    work = desk.session(SID)[1]
    for bank_id in ("shinhan", "nonghyup", "im"):   # 앱으로 된다는 공식 안내를 찾지 못한 은행
        work.bank = bank_id
        assert asks(desk, monkeypatch, "이체 한도 늘리고 싶어요", "limit_raise")["앱 안내"] is None
    work.bank = "hana"
    assert asks(desk, monkeypatch, "이체 한도 늘리고 싶어요", "limit_raise")["앱 안내"]
    assert asks(desk, monkeypatch, "대출 서류는요?", None, "대출")["앱 안내"] is None   # 다른 이야기로 넘어갔다
    asks(desk, monkeypatch, "검찰이 한도를 올리래요", None, "사기", True)
    assert asks(desk, monkeypatch, "이체 한도 늘려 주세요", "limit_raise")["앱 안내"] is None   # 사기 의심 뒤에는 보내지 않는다
    assert asks(desk, monkeypatch, "잔액 알려 주세요", "balance")["맡기기"] is None
    with pytest.raises(ValueError):
        desk.staff_app(SID)


def test_message_after_staff_finished_goes_to_ai(desk):
    turn("까닭")
    assert desk.to_staff(SID, "여보세요") is None


def test_look_reads_new_request(monkeypatch):
    def answers(category, new, fraud=0.0):
        def a(k, p):
            return {"choice": k, "probabilities": {k: p}, "confidence": p}
        return {"answers": {"category": a(category, 1.0), "relation": a("new", new), "fraud": a("suspected", fraud), "human": a("asks", 0.0), "advice": a("asks", 0.0), "urgency": a(next(x["id"] for x in agent.turn.urgency_cfg()["levels"]), 1.0)}}
    ids = {v: k for k, v in agent.top4_kb.name_of().items()}
    before = [{"고객": "대출이 왜 거절됐어요?", "상담": "AI 답", "상태": {k: v for k, v in agent.turn.State(current="대출").to_dict().items() if k != "history"}}]
    real = agent.look
    monkeypatch.setattr(agent.task, "judge", lambda text, history, category: {"업무": "limit_check" if category == "일반" else "none"})
    for judged, want in ((answers(ids["일반"], 0.9), {"담당": "일반", "업무": "limit_check", "사기": False, "갈래": "일반"}),
                         (answers(ids["대출"], 0.1), {"담당": None, "업무": None, "사기": False, "갈래": "대출"}),
                         (answers(ids["일반"], 0.9, 0.9), {"담당": "사기", "업무": None, "사기": True, "갈래": "사기"}),
                         ({"answers": None}, {"담당": None, "업무": None, "사기": False, "갈래": None})):
        monkeypatch.setattr(agent.turn, "judge", lambda state, text, j=judged: j)
        assert real(before, "이체 한도가 얼마예요?") == want


@pytest.mark.parametrize("path", ["/", "/staff", "/api/history", "/api/staff/list", "/api/live?id=" + SID])
def test_other_hosts_cannot_read(url, path):
    with pytest.raises(urllib.error.HTTPError) as e:   # 다른 사이트가 자기 주소를 127.0.0.1로 돌린 경우
        urllib.request.urlopen(urllib.request.Request(url + path, headers={"Host": "evil.example:8766"}), timeout=10)
    assert e.value.code == 403


def test_other_sites_cannot_post(url):
    for origin, code in (("https://evil.example", 403), ("null", 403), (url, 400)):
        r = urllib.request.Request(url + "/api/staff/reply", b"{}", {"Content-Type": "application/json", "Origin": origin})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(r, timeout=10)
        assert e.value.code == code


def test_bad_requests_are_refused(desk, url, monkeypatch):
    monkeypatch.setattr(agent, "chat", lambda *a: pytest.fail("잘못된 요청에 답함"))
    assert post(url, "/api/chat", text="가" * 1001)[0] == 400
    assert post(url, "/api/chat", text="a" * 70000)[0] == 413
    for raw in (b"[1]", b"{", b"\xff"):
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request(url + "/api/chat", raw, {"Content-Type": "application/json"}), timeout=10)
        assert e.value.code == 400
    for sid in ("../../README", "..%2f..%2fREADME", "a"):   # 파일 경로로 쓰이는 상담 번호
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(url + "/api/history?id=" + sid, timeout=10)


def test_pages_cannot_be_framed(url):
    h = urllib.request.urlopen(url + "/staff", timeout=10).headers
    assert "frame-ancestors 'none'" in h["Content-Security-Policy"] and h["X-Content-Type-Options"] == "nosniff"


def test_pages(url):
    def page(p):
        return urllib.request.urlopen(url + p, timeout=10).read().decode("utf-8")
    assert "상담 현황" not in page("/") and "판단 기준" not in page("/")
    assert all(x in page("/staff") for x in ("상담 현황", "담당별 지식", "공식 자료", "판단 기준", "고정 답·시험", "구조도"))


# ---------------------------------------------------------------- 추천 답변
def talk(text, **more):
    return {"고객": text, "상담": "AI 답", "상태": {"current": "대출", "urgency": "일반"}, "처리": "담당", "연결 까닭": None, **more}


DOC = {"id": "가.1", "title": "만기 안내", "text": "만기 1개월 전부터 신청할 수 있습니다.", "bank": "hana", "page": None, "url": "https://example.com/"}


def test_question_skips_plain_request_for_a_person():
    turns = [talk("대출 연장하고 싶어요"), talk("상담원 바꿔 주세요", **{"연결 까닭": assist.handoff.ASKED}), talk("(본인 확인 창에 입력함)")]
    assert assist.question(turns) == "대출 연장하고 싶어요"
    assert assist.question(turns[1:]) is None


def fake(monkeypatch, replies):
    calls = []
    monkeypatch.setattr(agent, "gemini", lambda *a, **k: calls.append(a) or {"text": json.dumps({"replies": replies}, ensure_ascii=False), "모델": "gemini-3.8-flash", "입력": 1, "출력": 1, "비용": 0.001})
    monkeypatch.setattr(assist.docs, "search", lambda *a, **k: [DOC])
    monkeypatch.setattr(assist.doc_answer, "meaning", lambda *a: {"같음": 0.99, "초": 0, "입력": 0})
    return calls


def test_drafts_keep_only_checked_replies(monkeypatch):
    good = {"say": [{"s": "만기 1개월 전부터 신청하실 수 있습니다.", "e": [1]}]}
    wrong = {"say": [{"s": "만기 3개월 전부터 신청하실 수 있습니다.", "e": [1]}]}   # 자료에 없는 숫자
    fake(monkeypatch, [good, wrong])
    d = assist.build([talk("대출 연장은 언제부터 돼요?")], "hana")
    assert d["버림"] == 1 and len(d["추천"]) == 2
    assert d["추천"][0]["근거"] == ["가.1"] and d["추천"][1]["고정"]
    assert d["자료"][0]["quote"] == DOC["text"]


def test_question_only_reply_passes_but_unsourced_claim_does_not(monkeypatch):
    fake(monkeypatch, [{"say": [{"s": "어떤 대출을 이용 중이신가요?", "e": []}]}, {"say": [{"s": "바로 연장해 드리겠습니다.", "e": []}]}])
    d = assist.build([talk("연장해 주세요")], "hana")
    assert [r["글"] for r in d["추천"] if not r.get("고정")] == ["어떤 대출을 이용 중이신가요?"]


def test_no_material_means_no_model_call(monkeypatch):
    calls = fake(monkeypatch, [])
    d = assist.build([talk("상담원 바꿔 주세요", **{"연결 까닭": assist.handoff.ASKED})], "hana")
    assert not calls and d["자료"] == [] and [r["고정"] for r in d["추천"]] == [True]


def test_model_failure_still_shows_material(monkeypatch):
    fake(monkeypatch, [])
    monkeypatch.setattr(agent, "gemini", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("시험용")))
    d = assist.build([talk("대출 연장은 언제부터 돼요?")], "hana")
    assert d["오류"] and d["자료"]


def test_assist_is_built_once_per_turn(desk):
    turn("까닭")
    first = agent._assist[SID]
    wait([first[1]], 5)
    agent.start_assist(SID, agent.history.read(SID)["말"])
    assert agent._assist[SID] is first


def test_other_loan_kinds_are_left_out():
    skip = assist.other_kinds([talk("전세대출 알아봐요"), talk("신용대출 연장하고 싶어요"), talk("네 맞아요")])
    assert skip.search("전세자금대출 상품설명서") and skip.search("주택담보대출 상품설명서")
    assert not skip.search("BEST 신용대출") and not skip.search("가계대출 상품설명서")
    assert assist.other_kinds([talk("대출받고 싶어요")]) is None


# ---------------------------------------------------------------- 휴대폰(같은 와이파이)
@pytest.fixture
def phone(desk, monkeypatch, tmp_path):
    monkeypatch.setattr(agent, "PHONE_KEY", tmp_path / "phone_key.txt")
    server = agent.phone_server(0, "127.0.0.1")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", (tmp_path / "phone_key.txt").read_text(encoding="utf-8")
    server.shutdown()


def code(url, data=None, **headers):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, {"Content-Type": "application/json", **headers}), timeout=10) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def test_phone_needs_the_key(phone):
    url, key = phone
    for path in ("/", "/?k=wrong", "/?k=", "/api/banks", "/api/banks?k=" + key):
        assert code(url + path)[0] == 403
    status, headers, page = code(url + "/?k=" + key)
    assert status == 200 and "HttpOnly" in headers["Set-Cookie"] and b"FinBridge" in page
    ok = {"Cookie": "fb_key=" + key}
    assert code(url + "/api/banks", **ok)[0] == 200
    assert json.loads(code(url + "/manifest.webmanifest", **ok)[2])["start_url"] == "/?k=" + key
    assert code(url + "/icon-180.png")[0] == 200


def test_phone_opens_only_the_customer_page(phone):
    url, key = phone
    ok = {"Cookie": "fb_key=" + key}
    for path in ("/staff", "/api/staff/list", "/api/staff/events", "/api/staff/talk?id=" + SID, "/api/history", "/api/auth", "/api/config", "/api/loan-cases", "/api/kb/top4"):
        assert code(url + path, **ok)[0] == 403, path
    for path in ("/api/staff/accept", "/api/staff/reply", "/api/staff/finish", "/api/staff/to-ai", "/api/staff/app", "/api/auth/login", "/api/auth/cancel"):
        assert code(url + path, b"{}", **ok)[0] == 403, path
    assert code(url + "/api/banks", Host="evil.example", **ok)[0] == 403
    assert code(url + "/api/chat", b"{}", Origin="https://evil.example", **ok)[0] == 403
    assert code(url + "/api/chat", b"{}", **ok)[0] == 400
