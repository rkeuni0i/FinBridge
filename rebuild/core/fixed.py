"""대출 대표 질문의 고정 답(rebuild/kb/loan_fixed.yaml). AI는 어떤 대표 질문인지만 고르고, 답은 정해진 문장을 그대로 말한다.

    .venv/Scripts/python.exe rebuild/core/fixed.py    # 근거 구절·숫자·유효기간 검사

근거 구절이 받아 둔 문서에 없거나 문서의 유효기간이 지났으면 그 답은 쓰지 않는다(문서 검색으로 답한다).
"""
import sys
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import docs  # noqa: E402
import fraud_kb  # noqa: E402
import numcheck  # noqa: E402

FILE = Path(__file__).resolve().parents[1] / "kb" / "loan_fixed.yaml"
AGENT = "대출"


@lru_cache
def cfg() -> dict:
    return yaml.safe_load(FILE.read_text(encoding="utf-8"))


def question() -> dict:
    """업무 판단과 한 번에 묻는 질문. 답이 없는 은행도 선택지는 같게 둔다."""
    c = cfg()
    return {"type": "choice", "instructions": c["question"], "criteria": {**{k: t["option"] for k, t in c["topics"].items()}, "other": c["other"]}}


def pick(a: dict | None) -> dict | None:
    """판단 모델의 답 → {이름, 확률}. 기준보다 낮으면 고르지 않는다."""
    if not a:
        return None
    p = (a.get("probabilities") or {}).get(a["choice"], 0.0)
    return {"고름": a["choice"] if a["choice"] in cfg()["topics"] and p >= cfg()["threshold"] else None, "확률": a.get("probabilities") or {}}


@lru_cache(maxsize=None)
def _find(doc: str, quote: str) -> dict | None:
    q = docs.flat(quote)
    if doc.startswith("law:"):   # 모든 은행에 똑같이 적용되는 법 조문
        name, text = fraud_kb.law_article(doc)
        return {"id": doc, "bank": docs.COMMON, "title": f"{name} {doc.rsplit(' ', 1)[1]}", "url": "https://www.law.go.kr", "until": None, "text": text} if q in docs.flat(text) else None
    return next((c for c in docs.chunks(AGENT) if c["id"].rsplit(".", 1)[0] == doc and q in docs.flat(c["text"])), None)


def _mine(doc: str, c: dict, bank: str) -> bool:
    return c["bank"] in (bank, docs.COMMON) or doc.startswith("law:")


def answer(bank: str, topic: str, today: str | None = None) -> list[dict] | None:
    """[{문장, 근거 조각}]. 답이 없거나, 근거를 하나라도 쓸 수 없으면 None."""
    out, today = [], today or date.today().isoformat()
    for x in cfg()["answers"].get(bank, {}).get(topic, []):
        got = [_find(d, q) for d, q in x["q"]]
        if any(c is None or not _mine(d, c, bank) or (c["until"] and c["until"] < today) for (d, _), c in zip(x["q"], got)):
            return None
        out.append({"문장": x["s"], "식": bool(x.get("formula")), "종류": x.get("kind"), "근거": list({c["id"]: c for c in got}.values())})
    return out or None


def check() -> list[str]:
    bad = []
    for bank, topics in cfg()["answers"].items():
        for topic, says in topics.items():
            if topic not in cfg()["topics"]:
                bad.append(f"{bank}.{topic}: 없는 대표 질문")
            for x in says:
                for d, q in x["q"]:
                    c = _find(d, q)
                    if not c:
                        bad.append(f"{bank}.{topic}: {d}에서 구절을 찾지 못함: {q[:50]}")
                    elif not _mine(d, c, bank):
                        bad.append(f"{bank}.{topic}: 다른 은행 문서 {d}")
                evidence = "\n\n".join(c["title"] + "\n" + c["text"] for d, q in x["q"] if (c := _find(d, q)))
                bad += [f"{bank}.{topic}: {p} | {x['s'][:40]}" for p in numcheck.problems(x["s"], evidence)]
    return bad


def expiry() -> list[tuple[str, str, str]]:
    """(유효기간 끝, 은행.질문, 문서) 이른 것부터."""
    return sorted({(c["until"], f"{b}.{t}", d) for b, ts in cfg()["answers"].items() for t, xs in ts.items() for x in xs for d, q in x["q"] if (c := _find(d, q)) and c["until"]})


if __name__ == "__main__":
    problems = check()
    print("\n".join(problems) or "문제 없음")
    print(f"은행 {len(cfg()['answers'])}곳, 답 {sum(map(len, cfg()['answers'].values()))}개")
    for row in expiry()[:4]:
        print("먼저 끝나는 자료:", *row)
    sys.exit(bool(problems))
