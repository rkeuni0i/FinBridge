"""사기 지식베이스(rebuild/kb/fraud.yaml)를 읽고, 사실마다 붙은 원문 구절이 저장된 공식 원문에 실제로 있는지 검사한다.

    .venv/Scripts/python.exe rebuild/fraud_kb.py            검사 결과와 항목 목록
    .venv/Scripts/python.exe rebuild/fraud_kb.py --id my_account_frozen   한 항목을 출처와 함께 보기

검사가 보장하는 것: 구절이 원문(법은 그 조문 안)에 있다는 것까지. say가 구절의 뜻을 바르게 옮겼는지는 사람이 봐야 한다.
"""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
KB = ROOT / "rebuild" / "kb" / "fraud.yaml"
SRC = ROOT / "docs" / "fraud_sources"
LAW_TEXT = ROOT / "docs" / "laws" / "text"
_TONGSIN = "전기통신금융사기 피해 방지 및 피해자산 환급에 관한 특별법"
LAWS = {"통신사기피해환급법": _TONGSIN, "통신사기피해환급법 시행령": f"{_TONGSIN} 시행령",
        "개인금융채권법": (_G := "개인금융채권의 관리 및 개인금융채무자의 보호에 관한 법률"), "개인금융채권법 시행령": f"{_G} 시행령",
        **{n: n for n in ("전자금융거래법", "전자금융거래법 시행령", "여신전문금융업법", "여신전문금융업법 시행령")}}
TYPES = {"문의 해결 절차", "업무 절차", "관련 법률"}
HANDOFF = {"즉시", "안내 후", "없음"}


def flat(s: str) -> str:
    return re.sub(r"\s+", "", s)


def law_article(source: str) -> tuple[str, str]:
    """"law:<약칭> 제N조" → (법령 이름, 그 조문 원문). 쪽 머리글·바닥글은 뺀다."""
    name, article = source[4:].rsplit(" ", 1)
    file = LAWS[name]
    text = (LAW_TEXT / f"{file}.txt").read_text(encoding="utf-8")
    text = re.sub(rf"(?m)^\s*법제처\s+\d+\s+국가법령정보센터\s*$|^\f?\s*{re.escape(file)}\s*$", "", text)
    m = re.search(rf"(?m)^\f?{re.escape(article)}\(.*?(?=^\f?제\d+조(?:의\d+)?\(|^\s*부칙|\Z)", text, re.S)
    if not m:
        raise ValueError(f"조문을 못 찾음: {source}")
    lines = (re.sub(r"[ \t\f]+", " ", l).strip() for l in m.group(0).splitlines())
    return file, "\n".join(l for l in lines if l)


def source_text(source: str) -> str:
    """출처 원문(띄어쓰기 없앰). 법이면 그 조문만."""
    if not source.startswith("law:"):
        return flat((SRC / "text" / f"{source}.txt").read_text(encoding="utf-8"))
    return flat(law_article(source)[1])


def load() -> dict:
    return yaml.safe_load(KB.read_text(encoding="utf-8"))


def check(kb: dict) -> list[str]:
    ids = {r["id"] for r in json.loads((SRC / "index.json").read_text(encoding="utf-8"))}
    errors = [f"id 중복: {k}" for k, n in Counter(e["id"] for e in kb["entries"]).items() if n > 1]
    for e in kb["entries"]:
        if e["type"] not in TYPES or e["handoff"] not in HANDOFF:
            errors.append(f"{e['id']}: type이나 handoff 값이 잘못됨")
        if not e.get("facts") or not e.get("examples"):
            errors.append(f"{e['id']}: facts나 examples가 비었음")
        for f in e["facts"]:
            s = f["source"]
            if not s.startswith("law:") and s not in ids:
                errors.append(f"{e['id']}: 출처 목록에 없는 id {s}")
                continue
            try:
                if flat(f["quote"]) not in source_text(s):
                    errors.append(f"{e['id']}: 원문에 없는 구절 [{s}] {f['quote'][:50]}")
            except (ValueError, KeyError, FileNotFoundError) as x:
                errors.append(f"{e['id']}: {x!r}")
    return errors


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--id")
    a = ap.parse_args()
    kb = load()
    if a.id:
        e = next(x for x in kb["entries"] if x["id"] == a.id)
        where = {r["id"]: r for r in json.loads((SRC / "index.json").read_text(encoding="utf-8"))}
        print(f"[{e['type']}] {e['title']}  (상담원 연결: {e['handoff']})")
        for f in e["facts"]:
            r = where.get(f["source"])
            print(f"- {f['say']}\n    근거: {r['기관'] + ', ' + r['내용'] + ' ' + r['주소'] if r else f['source'][4:]}\n    원문: {f['quote']}")
        return
    errors = check(kb)
    facts = [f for e in kb["entries"] for f in e["facts"]]
    print(f"버전 {kb['version']} | 항목 {len(kb['entries'])}개 {dict(Counter(e['type'] for e in kb['entries']))} | "
          f"사실 {len(facts)}개 (법 {sum(f['source'].startswith('law:') for f in facts)}) | 연결 {dict(Counter(e['handoff'] for e in kb['entries']))}")
    print("\n".join(errors) if errors else "검사 통과: 모든 구절이 저장된 원문에 있음")
    raise SystemExit(bool(errors))


if __name__ == "__main__":
    main()
