"""휴대폰 데모(외부 주소로 여는 고객 페이지)와 사진으로 묻기. 외부 주소와 모델은 부르지 않는다."""
import base64
import json
import socket
import threading
from urllib.parse import urlsplit

import pytest
from test_live import SID, agent, code, desk, turn  # noqa: F401

import photo
import qr

SITE = "demo-one.trycloudflare.com"


@pytest.fixture
def demo(desk, monkeypatch):  # noqa: F811
    monkeypatch.setattr(agent.Handler, "voice_port", 1)
    server, kind = agent.Demo.serve(SITE)
    yield f"http://127.0.0.1:{server.server_port}", {"Host": SITE, "Cookie": "fb_key=" + kind.key}, kind
    server.shutdown()


def test_only_the_customer_page_is_open(demo):
    url, ok, kind = demo
    assert code(url + "/", Host=SITE)[0] == 403
    status, head, _ = code(url + "/?k=" + kind.key, Host=SITE)
    assert status == 200 and "Secure" in head["Set-Cookie"] and f"wss://{SITE}" in head["Content-Security-Policy"]
    got = json.loads(code(url + "/api/banks", **ok)[2])
    assert got["voice"] == "/voice" and got["poll"]
    for path in ("/staff", "/api/staff/list", "/api/staff/phone", "/api/staff/talk?id=" + SID, "/api/history", "/api/config", "/api/live?id=" + SID):
        assert code(url + path, **ok)[0] == 403, path
    for path in ("/api/staff/accept", "/api/staff/phone", "/api/auth/login"):
        assert code(url + path, b"{}", **ok)[0] == 403, path
    assert code(url + "/api/banks", **{**ok, "Host": "evil.example"})[0] == 403
    assert code(url + "/api/chat", b"{}", Origin="https://evil.example", **ok)[0] == 403


def test_nothing_opens_before_the_address_is_known(desk):  # noqa: F811
    server, kind = agent.Demo.serve()
    try:
        for host in ("", SITE, f"127.0.0.1:{server.server_port}"):
            assert code(f"http://127.0.0.1:{server.server_port}/?k=" + kind.key, Host=host)[0] in (400, 403)
    finally:
        server.shutdown()


def test_news_is_asked_for(demo):
    url, ok, _ = demo
    turn("까닭")
    agent.live.accept(SID)
    agent.live.tell(SID, "안녕하세요")
    get = lambda after: json.loads(code(f"{url}/api/news?id={SID}&after={after}", **ok)[2])["news"]
    assert [x["kind"] for x in get(0)] == ["join", "msg"] and [x["n"] for x in get(1)] == [2]
    assert len(get(99)) == 2   # 서버를 다시 켜서 번호가 처음부터 시작됐다
    assert agent.live.rows()[SID]["접속"]


def test_voice_is_passed_on_as_a_customer_only(demo, monkeypatch):
    url, ok, _ = demo
    asked, echo = [], socket.create_server(("127.0.0.1", 0))

    def far():
        c, _ = echo.accept()
        asked.append(c.recv(4096).decode())
        c.sendall(b"HTTP/1.1 101 ok\r\n\r\n")
        c.sendall(c.recv(100))
        c.close()
    threading.Thread(target=far, daemon=True).start()
    monkeypatch.setattr(agent.Handler, "voice_port", echo.getsockname()[1])
    ask = lambda origin: (f"GET /voice?id={SID}&bank=hana&staff=1 HTTP/1.1\r\nHost: {SITE}\r\nCookie: {ok['Cookie']}\r\n{origin}Upgrade: websocket\r\nConnection: Upgrade\r\n"
                          "Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n").encode()
    where = ("127.0.0.1", urlsplit(url).port)
    for origin in ("", "Origin: https://evil.example\r\n"):
        with socket.create_connection(where, 5) as s:
            s.sendall(ask(origin))
            assert s.recv(100).split()[1] in (b"400", b"403")
    with socket.create_connection(where, 5) as s:
        s.sendall(ask(f"Origin: https://{SITE}\r\n"))
        assert b"101" in s.recv(100)
        s.sendall(b"sound")
        assert s.recv(100) == b"sound"
    assert "staff" not in asked[0] and f"id={SID}&bank=hana " in asked[0]


def test_qr_has_the_right_shape():
    m = qr.matrix(f"https://{SITE}/?k=abcdefgh23456789")
    assert len(m) == 37 and all(x is not None for row in m for x in row) and m[29][8]
    with pytest.raises(ValueError):
        qr.matrix("x" * 107)


JPEG = base64.b64encode(b"\xff\xd8\xff" + b"0" * 20).decode()


def said(monkeypatch, kind, text):
    monkeypatch.setattr(photo.openrouter, "complete", lambda **k: {"text": json.dumps({"kind": kind, "text": text}), "비용": 0.0})


def test_photo_text_is_masked_and_not_put_into_the_talk(demo, monkeypatch):
    url, ok, _ = demo
    said(monkeypatch, "문자·메신저", "택배 확인 010-1234-5678")
    status, _, body = code(url + "/api/photo", json.dumps({"image": JPEG}).encode(), **ok)
    d = json.loads(body)
    assert status == 200 and "1234" not in d["글"] and d["가린 정보"] and SID not in agent.live.rows()


def test_id_cards_and_other_files_are_not_read(monkeypatch):
    said(monkeypatch, "신분증·카드·통장", "홍길동")
    assert photo.read(JPEG)["글"] == ""
    for bad in ("", "####", base64.b64encode(b"<svg>").decode(), "A" * (photo.MAX * 2)):
        with pytest.raises(ValueError):
            photo.read(bad)
