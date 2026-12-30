"""DB에 저장한 상담과 가상 은행. 시험용으로 따로 만든 곳에만 쓴다(conftest.py)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "rebuild" / x) for x in ("core", "bank")]
import bank  # noqa: E402
import db  # noqa: E402
import history  # noqa: E402

pytestmark = pytest.mark.skipif(not db.ready(), reason="DB를 준비하지 않은 PC")
TURN = {"고객": "말", "상담": "답", "담당": "대출", "비용": 0.1, "연결 까닭": None, "상태": {"visited": ["대출"], "urgency": "일반"}}


@pytest.fixture(autouse=True)
def empty():
    db.wipe()


def test_tests_never_touch_the_real_records():
    assert db.SCHEMA.startswith("scratch_")


def test_real_records_cannot_be_wiped(monkeypatch):
    monkeypatch.setattr(db, "SCHEMA", "service")
    with pytest.raises(RuntimeError):
        db.wipe()


def test_turn_comes_back_as_saved():
    odd = {**TURN, "고객": 'a\0b\\u0000 "따옴표" \ud800', "가린 정보": {"계좌번호": 1, "가": [1, 2.5, None, True]}}
    history.save("odd-talk-1", odd)
    got = history.read("odd-talk-1")["말"][0]
    assert got["고객"] == 'ab\\u0000 "따옴표" ?' and got["가린 정보"] == odd["가린 정보"] and list(got)[1:] == list(odd)


def test_talks_do_not_mix_and_bank_is_kept():
    history.save("talk-aaaa", {**TURN, "은행": "hana"})
    history.save("talk-bbbb", TURN)
    history.save("talk-aaaa", TURN)
    assert len(history.read("talk-aaaa")["말"]) == 2 and len(history.read("talk-bbbb")["말"]) == 1
    with db.conn() as c:
        assert c.execute("select bank from talks where id = 'talk-aaaa'").fetchone()[0] == "hana"


def test_bank_in_db_is_the_same_as_the_first_values():
    got = bank.DbBank().customers
    assert got == [{**p, "loans": p.get("loans", [])} for p in bank.VirtualBank().customers]


def test_lower_limit_stays_and_never_goes_up():
    b = bank.DbBank()
    number = b.customers[0]["accounts"][0]["number"]
    b.set_limit("c1", number, 2000000)
    for bad in (3000000, 2000000, 0, -1):
        with pytest.raises(ValueError):
            b.set_limit("c1", number, bad)
    with pytest.raises(ValueError):   # 다른 고객의 계좌
        b.set_limit("c2", number, 1000000)
    assert bank.DbBank().accounts("c1")[0]["daily_limit"] == 2000000   # 서버를 다시 켠 것과 같다
    b.reset()
    assert b.accounts("c1")[0]["daily_limit"] == 5000000
