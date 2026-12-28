"""은행 자료를 읽는 유일한 곳. 지금은 가상 자료(virtual_bank.yaml)만 있다.

다른 자료(예: 본인 거래내역 파일)로 바꾸려면 owner, check, deposits, history, accounts, loans, set_limit을 가진 클래스를 새로 만들어 끼운다.
여기서 돌려주는 값은 개인정보라 모델에 보내거나 대화 기록에 남기지 않는다(core/task.py가 지킨다).
"""
import hmac
import re
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import yaml

FILE = Path(__file__).resolve().parent / "virtual_bank.yaml"


def digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


class VirtualBank:
    def __init__(self, data: dict | None = None):
        self.customers = (data or yaml.safe_load(FILE.read_text(encoding="utf-8")))["customers"]

    def _account(self, number: str) -> tuple[dict, dict] | None:
        return next(((c, a) for c in self.customers for a in c["accounts"] if digits(a["number"]) == digits(number)), None)

    def owner(self, number: str) -> str | None:
        """그 계좌의 고객 id. 틀린 횟수를 고객별로 세는 데 쓴다."""
        found = self._account(number)
        return found[0]["id"] if found else None

    def check(self, number: str, name: str, birth: str, pin: str) -> bool:
        """이름·생년월일·계좌 비밀번호가 모두 맞는지. 어느 것이 틀렸는지는 알려 주지 않는다."""
        found = self._account(number)
        if not found:
            return False
        c, a = found
        same = [hmac.compare_digest(x.encode(), y.encode()) for x, y in ((c["name"], name), (c["birth"], birth), (a["pin"], pin))]
        return all(same)

    def history(self, customer_id: str, today: date | None = None) -> list[dict]:
        """그 고객의 모든 계좌 거래. 최근 것부터."""
        today = today or date.today()
        c = next(c for c in self.customers if c["id"] == customer_id)
        out = [{"date": today - timedelta(days=t["days_ago"]), "time": t["time"], "type": t["type"], "amount": t["amount"], "name": t["name"],
                "account": f"{a['nickname']}(끝자리 {digits(a['number'])[-4:]})"}
               for a in c["accounts"] for t in a["transactions"]]
        return sorted(out, key=lambda x: (x["date"], x["time"]), reverse=True)

    def deposits(self, customer_id: str, today: date | None = None) -> list[dict]:
        return [t for t in self.history(customer_id, today) if t["type"] == "입금"]

    def accounts(self, customer_id: str) -> list[dict]:
        c = next(c for c in self.customers if c["id"] == customer_id)
        return [{"number": a["number"], "nickname": a["nickname"], "balance": a["balance"], "daily_limit": a["daily_limit"], "limited": a["limited"],
                 "label": f"{a['nickname']}(끝자리 {digits(a['number'])[-4:]})"} for a in c["accounts"]]

    def loans(self, customer_id: str, today: date | None = None) -> list[dict]:
        """그 고객의 대출. 먼저 받은 것부터."""
        today = today or date.today()
        c = next(c for c in self.customers if c["id"] == customer_id)
        out = [{**{k: x[k] for k in ("product", "kind", "amount", "balance", "rate")}, "opened": date.fromisoformat(x["opened"]), "maturity": date.fromisoformat(x["maturity"]),
                "next": {**x["next"], "date": today + timedelta(days=x["next"]["due_in"])},
                "transactions": [{**t, "date": today - timedelta(days=t["days_ago"])} for t in x["transactions"]]} for x in c.get("loans", [])]
        return sorted(out, key=lambda x: x["opened"])

    def set_limit(self, customer_id: str, number: str, amount: int) -> None:
        """1일 이체 한도를 낮춘다. 올리는 요청은 받지 않는다. 메모리에서만 바뀌고 서버를 다시 켜면 처음 값으로 돌아간다."""
        c = next(c for c in self.customers if c["id"] == customer_id)
        a = next(a for a in c["accounts"] if a["number"] == number)
        if not 0 < amount < a["daily_limit"]:
            raise ValueError("한도는 낮추기만 할 수 있음")
        a["daily_limit"] = amount

    def test_customers(self) -> list[dict]:
        """시험 화면에 보여 줄 가상 고객. 가상 자료에만 있는 함수다."""
        return [{"name": c["name"], "birth": c["birth"], "note": c["note"], "account": c["accounts"][0]["number"], "pin": c["accounts"][0]["pin"]} for c in self.customers]


@lru_cache
def bank() -> VirtualBank:
    return VirtualBank()
