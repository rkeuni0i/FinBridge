"""모듈 A-2 이름 찾기: 규칙(pii.py)이 놓친 이름만 이 PC에서 도는 작은 모델로 찾아 가린다. 고객 말은 밖으로 나가지 않는다.

모델: atonlee/koelectra-ko-pii-ner (Apache-2.0, 14.7MB). 저장소에는 없으므로 `python rebuild/core/names.py`로 받는다.
지역과 동네 이름은 그것만으로 누구인지 드러나지 않으므로 가리지 않는다(2026-12-28 사용자 결정).
모델 파일이 없으면 규칙만 쓴다. 서버를 켤 때 그 사실을 알린다.
"""
import hashlib
import json
import re
import sys
import threading
import urllib.request
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from finbridge.security.pii import _SURNAME, not_names  # noqa: E402

DIR = ROOT / "data" / "models" / "koelectra-ko-pii-ner"
URL = "https://huggingface.co/atonlee/koelectra-ko-pii-ner/resolve/1e75c01e707232401883cf364151bbe2e560c708/"
FILES = {"model_int8.onnx": ("onnx/model_int8.onnx", "53cd2da73867d0a66ea2bec70b582d164115803788438bd63fd8a9ed365868e7"),
         "tokenizer.json": ("tokenizer.json", "9bc85a2412ae3694bffac69cb152a9aafd59fd0357e540a343fa9daa62099c38"),
         "config.json": ("config.json", "65b1c2e17c4eb6d4f5be29e4374784a03c7b886229af948757e55f3b79444a23")}
SURE = 0.7   # 이보다 확신이 낮으면 가리지 않는다
NAME = re.compile(r"[가-힣](?:\s?[가-힣]){1,3}")
_lock = threading.Lock()


@lru_cache
def _model():
    """(글자 나누기, 실행기, 분류 이름). 받아 둔 모델이 없으면 None."""
    if not all((DIR / f).exists() for f in FILES):
        return None
    try:
        import onnxruntime as ort
        from tokenizers import Tokenizer
    except ImportError:
        return None
    tok = Tokenizer.from_file(str(DIR / "tokenizer.json"))
    tok.enable_truncation(512)
    tok.no_padding()
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 2
    labels = json.loads((DIR / "config.json").read_text(encoding="utf-8"))["id2label"]
    return tok, ort.InferenceSession(str(DIR / "model_int8.onnx"), opt, providers=["CPUExecutionProvider"]), [labels[str(i)] for i in range(len(labels))]


def ready() -> bool:
    with _lock:
        return _model() is not None


@lru_cache
def _not_people() -> re.Pattern:
    """은행 이름과 상품 이름, 상품 이름 속 낱말. 이 자리는 이름으로 보지 않는다."""
    kb = ROOT / "rebuild" / "kb"
    names = {b["name"] for b in yaml.safe_load((kb / "banks.yaml").read_text(encoding="utf-8"))["banks"].values()}

    def walk(x) -> None:
        if isinstance(x, dict):
            if isinstance(x.get("name"), str):
                names.add(x["name"])
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(yaml.safe_load((kb / "loan_products.yaml").read_text(encoding="utf-8")))
    names |= {w for n in names for w in re.findall(r"[가-힣]{3,}", n)}
    return re.compile("|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)))


def find(text: str) -> list[tuple[int, int]]:
    """이름으로 보이는 자리. 규칙이 이미 가린 [표시]와 은행·상품 이름은 뺀다."""
    with _lock:
        model = _model()
    if not model or not text:
        return []
    import numpy as np
    tok, session, labels = model
    e = tok.encode(text)
    ids = np.array([e.ids], dtype=np.int64)
    logits = session.run(None, {"input_ids": ids, "attention_mask": np.ones_like(ids)})[0][0]
    p = np.exp(logits - logits.max(1, keepdims=True))
    p /= p.sum(1, keepdims=True)
    spans: list[list] = []
    for (a, b), row in zip(e.offsets, p):
        i = int(row.argmax())
        if a == b or not labels[i].endswith("-NAME"):
            continue
        if spans and labels[i][0] == "I" and a - spans[-1][1] <= 1:
            spans[-1][1], spans[-1][2] = b, min(spans[-1][2], float(row[i]))
        else:
            spans.append([a, b, float(row[i])])
    skip = [m.span() for m in re.finditer(r"\[[^\]]*\]", text)] + [m.span() for m in _not_people().finditer(text)]
    return [(a, b) for a, b, sure in spans
            if sure >= SURE and NAME.fullmatch(text[a:b]) and text[a] in _SURNAME and text[a:b] not in not_names()
            and not any(x < b and a < y for x, y in skip)]


def mask_names(text: str) -> tuple[str, int]:
    found = find(text)
    for a, b in reversed(found):
        text = text[:a] + "[이름]" + text[b:]
    return text, len(found)


def fetch() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    for name, (path, want) in FILES.items():
        f = DIR / name
        if not f.exists():
            data = urllib.request.urlopen(URL + path, timeout=120).read()   # noqa: S310 고정된 https 주소
            if hashlib.sha256(data).hexdigest() != want:
                raise SystemExit(f"{name}: 받은 파일이 정해 둔 것과 다르다")
            f.write_bytes(data)
        print(name, f.stat().st_size)


if __name__ == "__main__":
    fetch()
    print("이름 모델", "준비됨" if ready() else "쓸 수 없음: onnxruntime, tokenizers가 필요하다")
