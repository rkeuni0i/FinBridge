"""처음 한 번: 이 프로그램만 쓰는 DB 계정과 DB를 만든다. 사람이 터미널에서 직접 실행한다.

    .venv/Scripts/python.exe rebuild/db_setup.py

PostgreSQL을 설치할 때 정한 관리자(postgres) 비밀번호를 묻는다. 관리자 비밀번호는 저장하지 않는다.
프로그램 계정의 비밀번호는 무작위로 만들어 data/rebuild/db.json에만 둔다(저장소 제외).
"""
import getpass
import json
import secrets
import sys
from pathlib import Path

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent / "core"))
import db  # noqa: E402

NAME = "finbridge"


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5432
    if db.ready():
        with db.conn():
            print("이미 준비되어 있습니다.")
        return
    try:
        c = psycopg.connect(host="127.0.0.1", port=port, user="postgres", dbname="postgres", password=getpass.getpass("PostgreSQL 관리자(postgres) 비밀번호(글자가 보이지 않습니다): "), connect_timeout=5, autocommit=True)
    except psycopg.OperationalError as e:
        sys.exit(f"접속하지 못했습니다. 비밀번호와 설치 상태를 확인해 주세요.\n{e}")
    with c:
        word = secrets.token_urlsafe(24)
        have = c.execute("select 1 from pg_roles where rolname = %s", (NAME,)).fetchone()
        c.execute(sql.SQL("{} role {} login password {}").format(sql.SQL("alter" if have else "create"), sql.Identifier(NAME), sql.Literal(word)))
        if not c.execute("select 1 from pg_database where datname = %s", (NAME,)).fetchone():
            c.execute(sql.SQL("create database {} owner {} encoding 'UTF8' template template0").format(sql.Identifier(NAME), sql.Identifier(NAME)))
        c.execute(sql.SQL("revoke all on database {} from public").format(sql.Identifier(NAME)))
    db.FILE.parent.mkdir(parents=True, exist_ok=True)
    db.FILE.write_text(json.dumps({"host": "127.0.0.1", "port": port, "dbname": NAME, "user": NAME, "password": word}), encoding="utf-8")
    with db.conn():
        print("DB를 준비했습니다. 이제 채팅으로 돌아가시면 됩니다.")
    db.close()


if __name__ == "__main__":
    main()
