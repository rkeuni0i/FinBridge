"""규칙이 놓친 이름을 찾는 작은 모델(rebuild/core/names.py). 이름은 모두 만들어 낸 것이다. 모델을 받지 않은 PC에서는 모델 시험을 건너뛴다."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rebuild" / "core"))
import names  # noqa: E402
import protect  # noqa: E402
from test_pii_hard import KEEP  # noqa: E402

needs_model = pytest.mark.skipif(not names.ready(), reason="python rebuild/core/names.py로 모델을 받아야 한다")


@needs_model
@pytest.mark.parametrize("text,left", [
    ("김가상 좀 바꿔 주세요", "[이름] 좀 바꿔 주세요"),
    ("박미영 앞으로 대출이 있어요", "[이름] 앞으로 대출이 있어요"),
    ("서류에 최동욱 사인 받아야 하나요", "서류에 [이름] 사인 받아야 하나요"),
])
def test_name_without_a_cue_is_masked(text, left):
    out, counts = protect.protect(text)
    assert out == left and counts == {"이름": 1}


@needs_model
@pytest.mark.parametrize("text", KEEP + ["마이나스 통장 되나요?", "마이나스가 얼마예요?", "역삼동 근처 지점 어디예요?", "분당 아파트 담보로 얼마 나와요?", "하나은행에서 문자가 왔어요"])
def test_ordinary_words_and_places_are_kept(text):
    assert protect.protect(text)[0] == text


@needs_model
def test_product_names_are_kept():
    import yaml
    kb = (Path(names.ROOT) / "rebuild" / "kb" / "loan_products.yaml").read_text(encoding="utf-8")
    products = set(re.findall(r"name: \"?([^\",}\n]+)", kb))
    assert yaml.safe_load(kb) and len(products) > 20
    for p in products:
        assert "[이름]" not in protect.protect(f"{p} 금리가 얼마예요?")[0], p


def test_without_the_model_the_rules_still_work(monkeypatch):
    monkeypatch.setattr(names, "_model", lambda: None)
    assert protect.protect("제 이름은 홍길동이고 010-1234-5678이요")[0] == "제 이름은 [이름]이고 [전화번호]이요"
