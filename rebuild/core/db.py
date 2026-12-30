"""PostgreSQL 연결과 표. 접속 정보는 data/rebuild/db.json에만 있다(저장소 제외, rebuild/db_setup.py가 만든다).

표: documents·pieces = 은행 문서와 검색용 조각(public).
    talks·turns·live·attempts·customers·accounts·moves·loans·loan_moves = 상담 기록과 가상 은행(SCHEMA).
시험과 평가는 scratch()로 따로 만든 곳에 쓰고 끝나면 지운다. 실제 상담 기록과 섞이지 않는다.
"""
import atexit
import json
import secrets
import threading
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg_pool import ConnectionPool

FILE = Path(__file__).resolve().parents[2] / "data" / "rebuild" / "db.json"
SCHEMA = "service"
_pool, _lock = None, threading.Lock()

SHARED = """
create table if not exists documents (
  id text primary key, field text not null, seq integer not null, bank text not null, title text not null, url text not null,
  received date, valid_until date, chars integer not null, info json not null, body text not null);
create table if not exists pieces (
  doc_id text not null references documents on delete cascade, n integer not null, page integer not null, body text not null,
  key text not null, vector real[] not null, primary key (doc_id, n));
"""
OWN = """
create table if not exists talks (id text primary key, bank text, started timestamp not null, last timestamp not null);
create table if not exists turns (
  id bigint generated always as identity primary key, talk_id text not null references talks on delete cascade, at timestamp not null,
  customer text, agent text, category text, handoff text, data json not null);
create index if not exists turns_talk on turns (talk_id, id);
create table if not exists live (talk_id text primary key, status text not null, last timestamp not null, data json not null);
create table if not exists attempts (who text primary key, fails integer not null, last double precision not null);
create table if not exists customers (id text primary key, seq integer not null, name text not null, birth text not null, note text not null);
create table if not exists accounts (
  number text primary key, customer_id text not null references customers on delete cascade, seq integer not null, pin text not null,
  nickname text not null, balance bigint not null, daily_limit bigint not null, limited boolean not null);
create table if not exists moves (
  id bigint generated always as identity primary key, account text not null references accounts on delete cascade,
  days_ago integer not null, time text not null, type text not null, amount bigint not null, name text not null);
create table if not exists loans (
  id bigint generated always as identity primary key, customer_id text not null references customers on delete cascade, product text not null, kind text not null,
  opened date not null, maturity date not null, amount bigint not null, balance bigint not null, rate double precision not null,
  next_due_in integer not null, next_interest bigint not null, next_principal bigint not null);
create table if not exists loan_moves (
  id bigint generated always as identity primary key, loan_id bigint not null references loans on delete cascade,
  days_ago integer not null, type text not null, amount bigint not null);
"""


def ready() -> bool:
    return FILE.exists()


def conn():
    """with db.conn() as c: ... 끝나면 저장하고, 오류가 나면 되돌린다."""
    global _pool
    with _lock:
        if _pool is None:
            if not FILE.exists():
                raise RuntimeError("DB 접속 정보가 없습니다. .venv/Scripts/python.exe rebuild/db_setup.py를 먼저 실행하세요")
            how = json.loads(FILE.read_text(encoding="utf-8"))
            with psycopg.connect(**how, connect_timeout=5) as c:
                c.execute("select pg_advisory_xact_lock(815)")   # 여러 프로그램이 함께 켜질 때 표를 한 번만 만든다
                c.execute("set local client_min_messages = warning")
                c.execute("set local search_path = public")
                c.execute(SHARED)
                c.execute(sql.SQL("create schema if not exists {}").format(sql.Identifier(SCHEMA)))
                c.execute(sql.SQL("set local search_path = {}, public").format(sql.Identifier(SCHEMA)))
                c.execute(OWN)
            _pool = ConnectionPool(kwargs={**how, "connect_timeout": 5, "options": f"-c search_path={SCHEMA},public"}, min_size=1, max_size=12, timeout=10,
                                   check=ConnectionPool.check_connection, open=True)
        return _pool.connection()


def close() -> None:
    global _pool
    with _lock:
        if _pool:
            _pool.close()
            _pool = None


def scratch() -> None:
    """이 프로그램이 끝날 때까지 상담 기록과 가상 은행을 빈 곳에 따로 쓴다. 은행 문서는 그대로 함께 읽는다."""
    global SCHEMA
    if SCHEMA != "service":
        return
    close()
    SCHEMA = f"scratch_{secrets.token_hex(6)}"

    def drop() -> None:
        close()
        with psycopg.connect(**json.loads(FILE.read_text(encoding="utf-8")), connect_timeout=5) as c:
            c.execute("set local client_min_messages = warning")
            c.execute(sql.SQL("drop schema if exists {} cascade").format(sql.Identifier(SCHEMA)))
    atexit.register(drop)


def wipe() -> None:
    """scratch()로 만든 곳만 비운다."""
    if SCHEMA == "service":
        raise RuntimeError("실제 상담 기록은 비우지 않는다")
    with conn() as c:
        c.execute("delete from talks; delete from live; delete from attempts; delete from customers")
