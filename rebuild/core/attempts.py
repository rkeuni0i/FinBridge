"""본인 확인을 틀린 횟수를 상담이 아니라 고객 기준으로 센다. 새 상담을 열어도 이어진다.

번호 원문은 저장하지 않는다. 비밀 키로 바꾼 값(HMAC), 횟수, 마지막 시각만 DB의 attempts 표에 둔다. 비밀 키는 data/rebuild/bank/에 있다(저장소 제외).
"""
import hashlib
import hmac
import os
import secrets
import time
from pathlib import Path

import db

DIR = Path(__file__).resolve().parents[2] / "data" / "rebuild" / "bank"
MAX_FAILS = 3          # 이만큼 틀리면 막는다. 은행마다 다르다(Claude 제안)
LOCK_SECONDS = 1800    # 마지막으로 틀린 뒤 이 시간이 지나면 0부터 다시 센다(Claude 제안)


def _who(subject: str) -> str:
    file = DIR / "attempts.key"
    if not file.exists():
        DIR.mkdir(parents=True, exist_ok=True)
        tmp = file.with_name(f"{file.name}.{secrets.token_hex(8)}")   # 다 쓴 뒤에 이름을 붙인다. 동시에 온 요청이 빈 키를 읽지 않게 한다
        tmp.write_bytes(secrets.token_bytes(32))
        try:
            os.link(tmp, file)
        except FileExistsError:
            pass
        finally:
            tmp.unlink()
    return hmac.new(file.read_bytes(), subject.encode(), hashlib.sha256).hexdigest()


def take(subject: str) -> bool:
    """확인하기 전에 먼저 한 번을 쓴다. 이미 막혔으면 False. 한 문장으로 세므로 동시에 여러 번 넣어 횟수를 피하지 못한다."""
    now = time.time()
    with db.conn() as c:
        return c.execute("""insert into attempts as a values (%(who)s, 1, %(now)s)
            on conflict (who) do update set fails = case when %(now)s - a.last < %(lock)s then a.fails + 1 else 1 end, last = %(now)s
            where a.fails < %(max)s or %(now)s - a.last >= %(lock)s returning fails""", {"who": _who(subject), "now": now, "lock": LOCK_SECONDS, "max": MAX_FAILS}).fetchone() is not None


def locked(subject: str) -> bool:
    with db.conn() as c:
        row = c.execute("select fails, last from attempts where who = %s", (_who(subject),)).fetchone()
    return bool(row and row[0] >= MAX_FAILS and time.time() - row[1] < LOCK_SECONDS)


def clear(subject: str | None = None) -> None:
    """본인 확인에 성공하면 그 고객만, 시험 화면의 초기화 버튼은 모두 0으로 되돌린다."""
    with db.conn() as c:
        c.execute("delete from attempts") if subject is None else c.execute("delete from attempts where who = %s", (_who(subject),))
