"""은행 자료를 읽는 유일한 곳. 지금은 가상 자료만 있다. 처음 값은 virtual_bank.yaml에 있고, 서비스는 DB에 넣은 것(DbBank)을 쓴다.

다른 자료(예: 본인 거래내역 파일)로 바꾸려면 owner, check, deposits, history, accounts, loans, set_limit을 가진 클래스를 새로 만들어 끼운다.
여기서 돌려주는 값은 개인정보라 모델에 보내거나 대화 기록에 남기지 않는다(core/task.py가 지킨다).
"""
import hmac
import re
import sys
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import yaml
from psycopg.rows import dict_row

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
import db  # noqa: E402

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
        """1일 이체 한도를 낮춘다. 올리는 요청은 받지 않는다. VirtualBank는 메모리에서만, DbBank는 DB에서 바뀐다."""
        c = next(c for c in self.customers if c["id"] == customer_id)
        a = next(a for a in c["accounts"] if a["number"] == number)
        if not 0 < amount < a["daily_limit"]:
            raise ValueError("한도는 낮추기만 할 수 있음")
        a["daily_limit"] = amount

    def reset(self) -> None:
        """처음 값으로 되돌린다."""
        self.customers = yaml.safe_load(FILE.read_text(encoding="utf-8"))["customers"]

    def test_customers(self) -> list[dict]:
        """시험 화면에 보여 줄 가상 고객. 가상 자료에만 있는 함수다."""
        return [{"name": c["name"], "birth": c["birth"], "note": c["note"], "account": c["accounts"][0]["number"], "pin": c["accounts"][0]["pin"]} for c in self.customers]


class DbBank(VirtualBank):
    """가상 고객을 DB에서 읽는다. 낮춘 이체 한도는 서버를 다시 켜도 남는다."""

    def __init__(self):
        with db.conn() as c:
            empty = not c.execute("select 1 from customers limit 1").fetchone()
        if empty:
            self.reset()

    @property
    def customers(self) -> list[dict]:
        with db.conn() as c, c.cursor(row_factory=dict_row) as q:
            people = q.execute("select id, name, birth, note from customers order by seq").fetchall()
            accounts = q.execute("select customer_id, number, pin, balance, nickname, daily_limit, limited from accounts order by seq").fetchall()
            moves = q.execute("select account, days_ago, time, type, amount, name from moves order by id").fetchall()
            loans = q.execute("select id, customer_id, product, kind, opened::text, amount, balance, rate, maturity::text, next_due_in, next_interest, next_principal from loans order by id").fetchall()
            loan_moves = q.execute("select loan_id, days_ago, type, amount from loan_moves order by id").fetchall()

        def of(rows, key, value):
            return [{k: v for k, v in r.items() if k != key} for r in rows if r[key] == value]
        for a in accounts:
            a["transactions"] = of(moves, "account", a["number"])
        for x in loans:
            x["next"] = {k: x.pop(f"next_{k}") for k in ("due_in", "interest", "principal")}
            x["transactions"] = of(loan_moves, "loan_id", x.pop("id"))
        return [{**p, "loans": of(loans, "customer_id", p["id"]), "accounts": of(accounts, "customer_id", p["id"])} for p in people]

    def set_limit(self, customer_id: str, number: str, amount: int) -> None:
        with db.conn() as c:   # 한 문장으로 바꿔 그 사이에 더 낮춘 한도를 올리지 않는다
            if not c.execute("update accounts set daily_limit = %s where customer_id = %s and number = %s and %s > 0 and daily_limit > %s", (amount, customer_id, number, amount, amount)).rowcount:
                raise ValueError("한도는 낮추기만 할 수 있음")

    def reset(self) -> None:
        with db.conn() as c:
            c.execute("select pg_advisory_xact_lock(816)")
            c.execute("delete from customers")
            for i, p in enumerate(yaml.safe_load(FILE.read_text(encoding="utf-8"))["customers"]):
                c.execute("insert into customers values (%s, %s, %s, %s, %s)", (p["id"], i, p["name"], p["birth"], p["note"]))
                for j, a in enumerate(p["accounts"]):
                    c.execute("insert into accounts values (%s, %s, %s, %s, %s, %s, %s, %s)", (a["number"], p["id"], i * 100 + j, a["pin"], a["nickname"], a["balance"], a["daily_limit"], a["limited"]))
                    for t in a["transactions"]:
                        c.execute("insert into moves (account, days_ago, time, type, amount, name) values (%s, %s, %s, %s, %s, %s)", (a["number"], t["days_ago"], t["time"], t["type"], t["amount"], t["name"]))
                for x in p.get("loans", []):
                    n = x["next"]
                    loan = c.execute("""insert into loans (customer_id, product, kind, opened, maturity, amount, balance, rate, next_due_in, next_interest, next_principal)
                        values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id""", (p["id"], x["product"], x["kind"], x["opened"], x["maturity"], x["amount"], x["balance"], x["rate"], n["due_in"], n["interest"], n["principal"])).fetchone()[0]
                    for t in x["transactions"]:
                        c.execute("insert into loan_moves (loan_id, days_ago, type, amount) values (%s, %s, %s, %s)", (loan, t["days_ago"], t["type"], t["amount"]))


@lru_cache
def bank() -> VirtualBank:
    return DbBank()
