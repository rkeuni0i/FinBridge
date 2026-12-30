"""은행별 긴 문서(상품설명서·상품 안내)에서 질문에 맞는 조각을 찾는다.

1. 문서를 약 500자 조각으로 나눈다(은행 보관용·고객용으로 두 번 실린 본문은 한 번만). PDF 조각에는 쪽 번호를 붙인다.
2. 고른 은행과 공통 자료의 조각만 남긴다. 다른 은행 조각과 유효기간이 지난 문서는 검색에 들어가지 않는다.
3. 뜻 검색(이 PC에서 도는 임베딩)과 단어 검색(BM25, 두 글자씩)을 순위로 합친다.

    .venv/Scripts/python.exe rebuild/core/docs.py hana "중도상환수수료가 있나요?"
"""
import hashlib
import json
import math
import re
import sys
import threading
from collections import Counter
from datetime import date
from functools import lru_cache
from pathlib import Path

import numpy as np

import db

ROOT = Path(__file__).resolve().parents[2]
SRC = {"대출": ROOT / "docs" / "loan_sources"}   # 문서에서 답을 찾는 담당
FOLDER = {**SRC, "사기": ROOT / "docs" / "fraud_sources"}   # 받아 둔 원본. 프로그램은 sync()로 DB에 넣은 것을 읽는다
CACHE = ROOT / "data" / "rebuild" / "index"
MODEL = "intfloat/multilingual-e5-small"
SIZE, OVERLAP, COMMON = 500, 100, "공통"
_lock = threading.Lock()


def flat(s: str) -> str:
    return re.sub(r"\s+", "", s)


def once(lines: list[str]) -> list[str]:
    """뒤쪽이 앞의 되풀이면(은행 보관용 뒤의 고객용) 거기서 자른다."""
    seen, dup = set(), []
    for x in lines:
        dup.append(flat(x) in seen if len(x) >= 25 else None)
        seen.add(flat(x))
    for i in range(len(lines) * 2 // 5, len(lines) * 7 // 10):
        tail = [d for d in dup[i:] if d is not None]
        if dup[i] and len(tail) >= 40 and sum(tail) / len(tail) > .85:
            return lines[:i]
    return lines


def pieces(text: str) -> list[tuple[int, str]]:
    """(첫 줄이 있는 쪽, 글). 본문의 \\f는 PDF의 새 쪽 표시다. 표가 조각 사이에서 잘리면 뒤 조각에도 표의 제목 줄을 되풀이한다."""
    out, cur, page, head, prev = [], [], 1, [], []
    for line in once(text.split("\n")):
        page += line.startswith("\f")
        line = line.lstrip("\f")
        if " | " not in line:
            head, prev = [], [*prev, line][-2:]
        elif not head:
            head = [x for x in prev if len(x) <= 60] + [line]
        elif len(head) < 5 and not re.search(r"\d", line) and line.count(" | ") == head[-1].count(" | "):
            head.append(line)
        for x in (line[i:i + SIZE] for i in range(0, len(line), SIZE)):
            if cur and sum(len(t) for _, t in cur) + len(x) > SIZE:
                out.append(cur)
                keep = []
                for c in reversed(cur):   # 앞 조각의 끝 100자는 뒤 조각에도 둔다
                    if sum(len(t) for _, t in keep) + len(c[1]) > OVERLAP:
                        break
                    keep.insert(0, c)
                if head and x == line and line not in head:
                    keep = [(page, h) for h in head] + [c for c in keep if c[1] not in head]
                else:   # 제목 없이 숫자만 남은 표 줄은 겹쳐 두지 않는다
                    while keep and " | " in keep[0][1]:
                        keep.pop(0)
                cur = keep
            cur.append((page, x))
    if cur:
        out.append(cur)
    return [(c[0][0], "\n".join(t for _, t in c)) for c in out]


def split(text: str) -> list[str]:
    return [t for _, t in pieces(text)]


def index(field: str) -> list[dict]:
    """문서 목록(본문 빼고). field: 대출 | 사기. DB를 준비하지 않은 PC에서는 비어 있다."""
    if not db.ready():
        return []
    with db.conn() as c:
        return [r[0] for r in c.execute("select info from documents where field = %s order by seq", (field,)).fetchall()]


@lru_cache(maxsize=None)
def chunks(agent: str) -> tuple[dict, ...]:
    if not db.ready():
        return ()
    with db.conn() as c:
        rows = c.execute("select d.id, p.n, d.bank, d.title, d.url, d.valid_until, p.body, p.page from pieces p join documents d on d.id = p.doc_id where d.field = %s order by d.seq, p.n", (agent,)).fetchall()
    return tuple({"id": f"{i}.{n}", "bank": bank, "title": title, "url": url, "until": until and str(until), "text": text, **({"page": page} if ".pdf" in url.lower() else {})}
                 for i, n, bank, title, url, until, text, page in rows)


@lru_cache(maxsize=1)
def _encoder():
    from sentence_transformers import SentenceTransformer
    try:   # 한 번 받은 뒤에는 인터넷에 묻지 않는다
        return SentenceTransformer(MODEL, device="cpu", local_files_only=True)
    except OSError:
        return SentenceTransformer(MODEL, device="cpu")


def embed(texts: list[str], kind: str) -> np.ndarray:
    with _lock:
        return _encoder().encode([f"{kind}: {t}" for t in texts], normalize_embeddings=True, batch_size=32)


@lru_cache(maxsize=None)
def vectors(agent: str) -> np.ndarray:
    """조각마다 저장해 둔 임베딩. 순서는 chunks와 같다."""
    with db.conn() as c:
        rows = c.cursor(binary=True).execute("select p.vector from pieces p join documents d on d.id = p.doc_id where d.field = %s order by d.seq, p.n", (agent,)).fetchall()
    return np.array([r[0] for r in rows], dtype=np.float32)


def sync(field: str) -> tuple[int, int]:
    """받아 둔 문서(index.json, text/)를 DB에 맞춘다. fetch.py가 끝날 때 부른다. 조각의 임베딩은 새로 생기거나 바뀐 것만 계산한다. 돌려주는 것: (문서 수, 조각 수)."""
    rows = json.loads((FOLDER[field] / "index.json").read_text(encoding="utf-8"))
    docs_, parts = [], []
    for seq, r in enumerate(rows):
        f = FOLDER[field] / "text" / f"{r['id']}.txt"
        body = f.read_text(encoding="utf-8") if f.exists() else ""
        title, url = r.get("title") or r["내용"], r.get("url") or r["주소"]
        docs_.append((r["id"], field, seq, r.get("bank") or r["기관"], title, url, r.get("받은 날"), r.get("유효 끝"), len(body), json.dumps(r, ensure_ascii=False, default=str), body))
        if field in SRC and body:
            parts += [(r["id"], n, page, t, hashlib.sha256(f"{MODEL}\0{title}\n{t}".encode()).hexdigest(), f"{title}\n{t}") for n, (page, t) in enumerate(pieces(body), 1)]
    with db.conn() as c:
        have = dict(c.execute("select key, vector from pieces").fetchall())
    if (old := CACHE / f"{field}.npz").exists():   # DB로 옮기기 전에 계산해 둔 것
        with np.load(old) as z:
            have = {**dict(zip(z["keys"].tolist(), z["vectors"].tolist())), **have}
    todo = {p[4]: p[5] for p in parts if p[4] not in have}
    if todo:
        have.update(zip(todo, embed(list(todo.values()), "passage").tolist()))
    with db.conn() as c:
        c.execute("delete from documents where field = %s", (field,))
        cur = c.cursor()
        cur.executemany("insert into documents values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)", docs_)
        cur.executemany("insert into pieces values (%s, %s, %s, %s, %s, %s)", [(*p[:5], have[p[4]]) for p in parts])
    for f in (chunks, vectors, _terms, _set):
        f.cache_clear()
    return len(docs_), len(parts)


def grams(s: str) -> list[str]:
    return [w[i:i + 2] for w in re.findall(r"[가-힣]+|[a-z]+|\d+(?:\.\d+)?", s.lower()) for i in range(max(1, len(w) - 1))]


@lru_cache(maxsize=None)
def _terms(agent: str) -> tuple[Counter, ...]:
    return tuple(Counter(grams(f"{c['title']} {c['text']}")) for c in chunks(agent))


def bm25(query: str, docs: list[Counter], k1: float = 1.2, b: float = .75) -> np.ndarray:
    n = np.array([sum(d.values()) for d in docs])
    score = np.zeros(len(docs))
    for w in set(grams(query)):
        tf = np.array([d[w] for d in docs])
        df = (tf > 0).sum()
        if df:
            score += math.log(1 + (len(docs) - df + .5) / (df + .5)) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * n / n.mean()))
    return score


def scope(agent: str, bank: str | None) -> list[int]:
    """고른 은행과 공통 자료만. 은행이 적어 둔 유효기간이 지난 문서는 쓰지 않는다."""
    today = str(date.today())
    return [i for i, c in enumerate(chunks(agent)) if (bank is None or c["bank"] in (bank, COMMON)) and (c["until"] or today) >= today]


def count(agent: str) -> int:
    """담당이 찾아볼 수 있는 문서 수(목록 기준)."""
    return len(index(agent)) if agent in SRC else 0


def body(doc_id: str) -> str:
    """문서 한 건의 저장한 본문. 없는 문서면 KeyError."""
    with db.conn() as c:
        row = c.execute("select body from documents where id = %s", (doc_id,)).fetchone()
    if not row:
        raise KeyError(doc_id)
    return row[0]


def source(doc_id: str) -> dict:
    """대출 문서 한 건의 정보와 저장한 본문."""
    with db.conn() as c:
        row = c.execute("select info, body from documents where id = %s and field = any(%s)", (doc_id, list(SRC))).fetchone()
    if not row:
        raise KeyError(doc_id)
    return {**row[0], "text": row[1]}


SHORT = 25   # 이보다 짧은 말은 이어지는 말일 수 있어 앞말과 함께 찾는다
NAMED = re.compile(r"(신용|마이너스|한도|비상금|전세|전월세|버팀목|주택\s*담보|부동산\s*담보|아파트\s*담보|집\s*담보|담보|보금자리|디딤돌|모기지|중도금|자동차)\s*(보증금\s*)?(자금\s*)?(대출|통장|론)|주담대|버팀목|보금자리론|디딤돌|모기지|전세\s*자금|전세(?=[은는이도]?요?\W*$)")
EMPTY = re.compile(r"(그럼|그러면|그리고|아니\S*|네|예|저는|제가|혹시|대출|은|는|이|가|도|을|를|로|요|은요|는요|이요|도요|이에요|예요|이고요|입니다|인데요|이면요?|(은|는|도)?(요|얼마\S*|어때\S*|어떻게|어떤가요|돼요|되나요|되죠|있나요|있어요|없나요|없어요|해요|하나요|같아요|같나요|마찬가지\S*|똑같\S*|뭐예요|경우\S*))?")


def alone(text: str) -> bool:
    """앞말을 붙이지 않고 이 말만으로 찾아도 되는지. 짧아도 대출 종류와 물은 것이 함께 있으면 된다.
    "서류는요?"(종류 없음)와 "전세대출은요?"(물은 것 없음)는 앞말이 있어야 뜻이 통한다."""
    if len(text) >= SHORT:
        return True
    rest = NAMED.sub(" ", text)
    return rest != text and any(not EMPTY.fullmatch(w) for w in re.findall(r"[가-힣a-zA-Z0-9]+", rest))


WORDS = [   # 고객이 쓰는 말과 문서에 적힌 말이 달라 못 찾는 것. (고객 말, 찾을 때만 덧붙이는 문서의 말)
    (re.compile(r"(?=.*연체)(?=.*(?:재\s*신청|다시\s*(?:대출|신청|받|빌)|새로\s*(?:대출|신청|받|빌)|새\s*대출|신규))", re.S), "연체정보 해제기록 대출 신규 제한"),
]


def in_words(query: str) -> str:
    return " ".join([query, *(w for p, w in WORDS if p.search(query))])


def search(agent: str, bank: str | None, query: str, k: int = 8, how: str = "합침", skip: re.Pattern | None = None) -> list[dict]:
    """how: 뜻 | 단어 | 합침. bank가 None이면 거르지 않는다(비교 시험용). skip: 제목이 여기에 걸리는 문서는 뺀다."""
    idx = [i for i in scope(agent, bank) if not (skip and skip.search(chunks(agent)[i]["title"]))]
    if not idx:
        return []
    ranks = []
    if how != "단어":
        ranks.append(np.argsort(-(vectors(agent)[idx] @ embed([query], "query")[0]), kind="stable"))
    if how != "뜻":
        ranks.append(np.argsort(-bm25(query, [_terms(agent)[i] for i in idx]), kind="stable"))
    score = np.zeros(len(idx))
    for r in ranks:
        score[r] += 1 / (60 + np.arange(len(idx)))
    return distinct(agent, [idx[i] for i in np.argsort(-score, kind="stable")], k)


COMMON_MAX = 2   # 공공기관 문서가 고른 은행의 문서를 밀어내지 않게 한다
NEAR = 12        # 이 순위 안의 조각은 바로 뒤에 이어지는 표(요율표 등)도 함께 준다


def distinct(agent: str, order: list[int], k: int) -> list[dict]:
    """순위대로 k개. 다른 문서의 거의 같은 글(글자 80% 이상 겹침)은 앞의 것만 남긴다."""
    all_, out = chunks(agent), []

    def add(i: int) -> None:
        c, s = all_[i], _set(agent, i)
        if len(out) < k and (c["bank"] != COMMON or sum(all_[o]["bank"] == COMMON for o in out) < COMMON_MAX) \
                and all(all_[o]["id"].rsplit(".", 1)[0] == c["id"].rsplit(".", 1)[0] or len(s & _set(agent, o)) < .8 * min(len(s), len(_set(agent, o))) for o in out):
            out.append(i)
    for rank, i in enumerate(order):
        add(i)
        for j in (i + 1, i + 2) if rank < NEAR else ():
            if j >= len(all_) or all_[j]["id"].rsplit(".", 1)[0] != all_[i]["id"].rsplit(".", 1)[0] or " | " not in all_[j]["text"]:
                break
            add(j)
        if len(out) == k:
            break
    return [all_[i] for i in out]


@lru_cache(maxsize=None)
def _set(agent: str, i: int) -> frozenset[str]:
    t = flat(chunks(agent)[i]["text"])
    return frozenset(t[j:j + 4] for j in range(max(1, len(t) - 3)))


if __name__ == "__main__":
    for c in search("대출", sys.argv[1], " ".join(sys.argv[2:])):
        print(f"\n[{c['id']}] {c['title']}\n{c['text'][:300]}")
