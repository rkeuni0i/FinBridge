"""터미널에서 다시 로그인해도 켜 둔 서버가 새 로그인을 쓰는지."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rebuild" / "app"))
import agent  # noqa: E402


def test_new_login_file_replaces_client(monkeypatch):
    from google import genai
    made = []
    monkeypatch.setattr(genai, "Client", lambda **k: made.append(k) or object())
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "test")
    monkeypatch.setattr(agent, "_clients", {})
    monkeypatch.setattr(agent, "_login_file", {"때": None})
    when = [1.0]
    monkeypatch.setattr(agent, "login_file_time", lambda: when[0])
    first = agent.client("vertex")
    assert agent.client("vertex") is first      # 로그인이 그대로면 연결을 계속 쓴다
    when[0] = 2.0
    assert agent.client("vertex") is not first  # 로그인 파일이 바뀌면 새로 연결한다
    assert len(made) == 2
