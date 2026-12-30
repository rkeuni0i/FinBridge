"""시험은 실제 상담 기록을 건드리지 않게 DB 안에 따로 만든 곳에 쓰고, 끝나면 지운다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rebuild" / "core"))
import db  # noqa: E402

if db.ready():
    db.scratch()
