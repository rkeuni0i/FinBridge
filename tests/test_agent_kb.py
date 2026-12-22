"""담당별 지식베이스 연결과 대화 기록."""
import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "rebuild" / "core"), str(ROOT / "rebuild")]
import agent_kb  # noqa: E402
import history  # noqa: E402


def test_files_pass_check():
    assert agent_kb.check() == []


def test_linked_entry_comes_from_original_file():
    card = agent_kb.load("카드")
    e = next(x for x in card["entries"] if x["id"] == "card_unauthorized_use")
    assert e["from"] == "사기" and e["facts"]


def test_agent_without_own_entries_is_not_ready():
    assert agent_kb.ready("사기")
    assert [s["준비됨"] for s in agent_kb.summary()] == [bool(k["entries"]) for k in agent_kb.load_all().values()]


def test_check_finds_missing_link_and_duplicates():
    kbs = copy.deepcopy(agent_kb.load_all())
    kbs["카드"]["uses"].append("no_such_entry")
    kbs["대출"]["entries"].append(kbs["사기"]["entries"][0])
    text = "\n".join(agent_kb.check(kbs))
    assert "no_such_entry" in text and "두 파일에 있음" in text


def test_history_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "DIR", tmp_path)
    t = {"고객": "말", "상담": "답", "비용": None, "상태": {"visited": ["대출"], "urgency": "일반"}}
    history.save("abcdefgh-1", t)
    history.save("abcdefgh-1", t)
    assert history.listing()[0]["말 수"] == 2 and history.read("abcdefgh-1")["말"][0]["고객"] == "말"
    with pytest.raises(ValueError):
        history.read("../../secret")
