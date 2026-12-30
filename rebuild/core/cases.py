"""조건에 맞춘 대출 답: 상품표와 규칙(rebuild/kb/loan_products.yaml)으로 답과 화면을 만든다. 모델을 부르지 않는다.

1. 대출 종류를 말하지 않으면 종류를 묻는다. 신용대출이면 그 은행 상품을 카드로 보여 주고, 고른 상품을 설명한다.
2. 중도상환수수료율이 대출받은 때마다 다른 은행이면 받은 때를 먼저 묻고, 그 기간의 요율만 말한다.
   고객이 자기 상황(만기까지 남은 기간, 갚을 금액 등)을 말했으면 여기서 고른 사실(fee_facts)로 LLM이 답을 쓴다(app/doc_answer.py fee_reply).
3. 이자를 못 낼 때를 물으면 본인 확인 뒤 고객이 가진 대출을 보고 그 종류와 금액에 맞는 기준만 말한다.

    .venv/Scripts/python.exe rebuild/core/cases.py    # 근거 구절과 숫자 검사
"""
import re
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import yaml

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import docs  # noqa: E402
import fixed  # noqa: E402
import numcheck  # noqa: E402
import task  # noqa: E402
from a2ui import View  # noqa: E402

FILE = Path(__file__).resolve().parents[1] / "kb" / "loan_products.yaml"
OFFER = "상담원에게 연결해 드릴까요?"   # doc_answer.OFFER와 같은 문장이어야 '아니요'를 알아듣는다
MINE = "overdue_mine"
VIEW_TOPICS = ("credit", "borrow")   # loan_fixed.yaml에 답 문장이 없고 여기서 답하는 대표 질문
HUMAN_SAY = "상담원 연결해 주세요"


@dataclass
class Case:
    reply: str                 # 고객에게 하는 말
    view: dict | None = None   # 화면(A2UI)
    record: str = ""           # 기록과 모델의 앞 대화에 남길 말. 화면에만 보인 내용도 글로 담는다
    facts: list = field(default_factory=list)   # 근거 조각
    ask: dict | None = None    # 고객의 대답을 기다리는 질문
    name: str = ""
    fee: dict | None = None    # 중도상환수수료 답이면 {"id": 받은 때(모르면 None), "loan": 대출 종류, "carried": 앞에서 들은 때를 이어 썼는가}


@lru_cache
def cfg() -> dict:
    return yaml.safe_load(FILE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- 근거
def sources(q: list, bank: str) -> list[dict] | None:
    """근거 조각. 구절이 문서에 없거나, 다른 은행 문서이거나, 유효기간이 지났으면 None."""
    today, out = str(date.today()), {}
    for d, quote in q:
        c = fixed._find(d, quote)
        if c is None or not fixed._mine(d, c, bank) or (c["until"] and c["until"] < today):
            return None
        out[c["id"]] = c
    return list(out.values())


def _bad(what: str, text: str, q: list, bank: str) -> list[str]:
    bad = [f"{what}: {d}에서 구절을 찾지 못함: {s[:50]}" for d, s in q if not fixed._find(d, s)]
    bad += [f"{what}: 다른 은행 문서 {d}" for d, s in q if (c := fixed._find(d, s)) and not fixed._mine(d, c, bank)]
    return bad + [f"{what}: {p}" for p in numcheck.problems(text, "\n\n".join(s for _, s in q))]


def _number_in(v: float, quotes: str) -> bool:
    return any(re.search(rf"(?<![\d.]){re.escape(s)}(?!\d)", quotes) for s in {f"{v:.2f}", f"{v:g}"})


def check() -> list[str]:
    c, bad = cfg(), []
    for bank, items in c["credit"]["products"].items():
        for p in items:
            what, quotes = f"{bank}.{p['name']}", "\n".join(s for _, s in p["q"])
            bad += dict.fromkeys(b for k in ("who", "limit", "term", "basis") for b in _bad(what, p.get(k, ""), p["q"], bank))
            bad += [f"{what}: 금리 {v}가 구절에 없음" for v in p.get("rate", []) if not _number_in(v, quotes)]
            if p.get("rate") and re.sub(r"\D", "", p["asof"]) not in re.sub(r"\D", "", quotes):
                y, m, d = p["asof"].split("-")
                bad.append(f"{what}: 기준일 {p['asof']}이 구절에 없음") if not re.search(rf"{y}\D?{m}\D?{d}", quotes) else None
            if not p.get("rate") and bank not in c["credit"]["no_rate"]:
                bad.append(f"{what}: 금리가 없는 까닭이 없음")
    for bank, n in c["credit"]["note"].items():
        bad += _bad(f"{bank}.note", n["s"], n["q"], bank)
    for bank, f in c["fee_when"].items():
        bad += [x for k in ("note", "except") if k in f for x in _bad(f"{bank}.fee.{k}", f[k]["s"], f[k]["q"], bank)]
        for p in f["periods"]:
            quotes = "\n".join(s for _, s in p["q"])
            bad += _bad(f"{bank}.{p['id']}", "", p["q"], bank)
            for name, *vals in p["rows"]:
                if not any(all(_number_in(v, line) for v in vals) for line in quotes.split("\n")):
                    bad.append(f"{bank}.{p['id']}: {name} 요율 {vals}이 한 구절에 없음")
            for a in (p.get("after"), p.get("also")):
                if a:
                    bad += _bad(f"{bank}.{p['id']}", a["s"], a["q"], bank)
            for d, s in p["q"]:   # 여러 은행이 한 표에 있는 문서는 그 은행의 줄인지 본다
                if (c0 := fixed._find(d, s)) and c0["bank"] == docs.COMMON and re.search(r"\d\.\d\d ", s) and not s.startswith(task.rules(bank)["name"][:2]):
                    bad.append(f"{bank}.{p['id']}: 다른 은행의 요율 줄: {s[:20]}")
    for bank, items in c["free"].items():
        bad += [b for x in items for b in _bad(f"{bank}.free", x["s"], x["q"], bank)]
    for bank, f in c["formula"].items():
        bad += _bad(f"{bank}.formula", f.get("small", ""), f["q"], bank)
    for bank, x in c["late"]["jeonse"].items():
        bad += _bad(f"{bank}.jeonse", x["s"], x["q"], bank)
    bad += _bad("late.small", c["late"]["small"]["s"], c["late"]["small"]["q"], "")
    for bank, top in c["late"]["max"].items():
        first = fixed.cfg()["answers"][bank]["overdue"][0]["s"]
        if f"연 {c['late']['add']}%" not in first or f"최고 연 {top}%" not in first:
            bad.append(f"{bank}.late: 가산 이자율이나 최고 이자율이 고정 답과 다름")
    return bad


# ---------------------------------------------------------------- 대출 종류와 신용대출 상품
def products(bank: str) -> list[dict]:
    """근거를 쓸 수 있는 상품만."""
    return [{**p, "근거": got} for p in cfg()["credit"]["products"].get(bank, []) if (got := sources(p["q"], bank))]


def day(iso: str) -> str:
    y, m, d = map(int, iso.split("-"))
    return f"{y}년 {m}월 {d}일"


def rate_text(p: dict) -> str | None:
    if not p.get("rate"):
        return None
    a, b = p["rate"]
    return f"연 {a:.2f}%" if a == b else f"연 {a:.2f}% ~ {b:.2f}%"


def _product_card(v: View, p: dict) -> str:
    rows = [v.text(p["name"], "title"), v.text(p["who"], "caption"), v.row(v.text("한도", "label"), v.text(p["limit"]))]
    if r := rate_text(p):
        rows.append(v.row(v.text("금리", "label"), v.text(f"{r} ({day(p['asof'])} 기준)")))
    return v.card(*rows, v.button("자세히 보기", "product", id=p["id"]))


def _line(p: dict) -> str:
    return f"{p['name']}: {p['limit']}" + (f", {rate_text(p)}({day(p['asof'])} 기준)" if p.get("rate") else "")


def kinds() -> Case:
    v = View()
    say = "어떤 대출을 알아보고 계세요? 신용대출, 주택담보대출, 전세자금대출 중에서 말씀하시거나 골라 주세요."
    view = v.done(v.row(v.button("신용대출", "kind", kind="신용"), v.button("주택담보대출", "say", text="주택담보대출은 어떤 상품이 있어요?"), v.button("전세자금대출", "say", text="전세자금대출은 어떤 상품이 있어요?")))
    return Case(say, view, say, ask={"kind": "loan_kind"}, name="대출 종류 고르기")


def credit(bank: str, more: bool = False) -> Case | None:
    got = products(bank)
    if not got:
        return None
    note, name = cfg()["credit"]["note"].get(bank), task.rules(bank)["name"]
    show = [p for p in got if bool(p.get("main")) != more]
    if not show:
        return None
    rest = len(got) - len(show)
    v, facts = View(), {}
    for p in show:
        facts.setdefault(p["근거"][0]["id"], p["근거"][0])
    says = []
    if not more:
        says.append(f"{task.josa(name, '은', '는')} {len(got)}가지 신용대출 상품을 안내하고 있습니다." + (" 대표 상품부터 보여 드릴게요." if rest else ""))
        if note and (src := sources(note["q"], bank)):
            says.append(note["s"])
            facts.update({c["id"]: c for c in src})
    else:
        says.append(f"{name}의 다른 신용대출 상품입니다.")
    if not any(p.get("rate") for p in show):
        says.append(cfg()["credit"]["no_rate"][bank])
    says.append(f"상품을 고르시면 자세히 안내해 드리겠습니다. 고객님의 한도와 금리가 궁금하시면 {OFFER}")
    foot = ([v.button(f"더보기 ({rest}개)", "products_more")] if rest and not more else [v.button("대표 상품 보기", "products")] if more else []) + [v.button("상담원 연결", "say", text=HUMAN_SAY)]
    view = v.done(*[_product_card(v, p) for p in show], v.row(*foot))
    reply = " ".join(says)
    return Case(reply, view, f"{reply.removesuffix(OFFER)}[화면에 보여 준 상품] {' / '.join(map(_line, show))} {OFFER}", list(facts.values()), {"kind": "product"}, "신용대출 상품")


def product(bank: str, pid: str) -> Case | None:
    p = next((p for p in products(bank) if p["id"] == pid), None)
    if not p:
        return None
    v = View()
    rows = [["대상", p["who"]], ["한도", p["limit"]], ["기간·상환", p["term"]]] + ([["신청", p["where"]]] if p.get("where") else [])
    if r := rate_text(p):
        rows.append(["금리", f"{r} ({day(p['asof'])} 기준" + (f". {p['basis']}" if p.get("basis") else "") + ")"])
    else:
        rows.append(["금리", cfg()["credit"]["no_rate"][bank]])
    reply = f"{p['name']} 안내입니다. 실제 한도와 금리는 심사 결과에 따라 다릅니다. {OFFER}"
    view = v.done(v.card(v.text(p["name"], "title"), v.table([], rows)), v.row(v.button("다른 상품 보기", "products"), v.button("상담원 연결", "say", text=HUMAN_SAY)))
    return Case(reply, view, f"{p['name']} 안내입니다. {' / '.join(f'{a}: {b}' for a, b in rows)}. 실제 한도와 금리는 심사 결과에 따라 다릅니다. {OFFER}", p["근거"], {"kind": "product"}, p["name"])


# ---------------------------------------------------------------- 중도상환수수료
KIND = [("신용", r"신용|비상금|마이너스|직장인"), ("부동산담보", r"주택\s*담보|주담대|부동산|아파트|집\s*담보"), ("보증서", r"전세|보증서|중도금|자동차")]


def loan_kind(text: str) -> str | None:
    hit = [k for k, pat in KIND if re.search(pat, text)]
    return hit[0] if len(hit) == 1 else None


def formula_view(bank: str, v: View) -> tuple[str, list] | None:
    f = cfg()["formula"].get(bank)
    if not f or not (src := sources(f["q"], bank)):
        return None
    return v.formula(f["name"], [f["amount"], f["rate"], {"top": f["left"], "bottom": f["total"]}], f.get("small")), src


def formula_text(bank: str) -> str:
    f = cfg()["formula"][bank]
    return f"{f['name']} = {f['amount']} × {f['rate']} × ({f['left']} ÷ {f['total']})"


HOW = re.compile(r"계산|산정|산출|어느\s*정도|구체적|정확한\s*금액|공식")   # 수수료를 어떻게 매기는지까지 물었다


def formula_say(bank: str) -> str:
    """계산 방법을 말로. 화면에는 수식이 함께 나온다."""
    f = cfg()["formula"][bank]
    return " ".join([f"{task.josa(f['name'], '은', '는')} {f['amount']}에 {task.josa(f['rate'], '을', '를')} 곱하고, {f['total']} 가운데 {f['left']}의 비율을 한 번 더 곱해 계산합니다.", *([f["small"]] if f.get("small") else [])])


def formula_only(bank: str) -> Case | None:
    """고정 답 옆에 보여 줄 계산식."""
    v = View()
    if not (got := formula_view(bank, v)):
        return None
    return Case("", v.done(v.card(v.text("계산식", "title"), got[0])), formula_text(bank), got[1])


def _periods(bank: str, ahead: bool = False) -> list[dict]:
    """받은 때별 요율. ahead: 아직 오지 않은 해를 물었을 때. 그해 요율은 모르는 것으로 둔다."""
    f = cfg()["fee_when"].get(bank)
    if not f or not all(sources(p["q"], bank) for p in f["periods"]):
        return []
    last, out = None, []
    for p in f["periods"]:   # 늦은 때부터 적혀 있다. 끝나는 날은 다음 기간이 시작하는 전날
        a = date.fromisoformat(p["from"])
        out.append({**p, "a": a, "b": last - timedelta(days=1) if last else date.max})
        last = a
    year, top = date.today().year, out[0]
    if ahead or year > top["a"].year:   # 요율은 해마다 다시 정한다. 새해 요율을 넣기 전에는 새해에 받은 대출에 지난해 요율을 말하지 않는다
        a = date(top["a"].year + 1, 1, 1)
        top.update(b=a - timedelta(days=1), label=f"{top['label'].removesuffix(' 이후')} ~ 12월 31일")
        out.insert(0, {"id": "unknown", "label": f"{a.year}년 1월 1일 이후", "a": a, "b": date.max, "q": top["q"]})
    return out


def read_when(text: str, today: date | None = None) -> tuple[date, date] | None:
    """대출받은 때로 말한 날짜의 범위. '작년'이면 그해 1월 1일~12월 31일."""
    today = today or date.today()
    y = None
    if m := re.search(r"(?<!\d)(20\d\d)\s*(?:년|[.\-/])", text):
        y = int(m[1])
    elif m := re.search(r"(?<!\d)([12]\d)\s*년(?!\s*(?:전|동안|간|짜리|만기|상환|이내|이상|거치))", text):
        y = 2000 + int(m[1])
    elif m := re.search(r"(\d{1,2}|[일이삼사오육칠팔구십])\s*년\s*전", text):
        y = today.year - (int(m[1]) if m[1].isdigit() else "일이삼사오육칠팔구십".index(m[1]) + 1)
    elif re.search(r"재작년|지지난\s*해", text):
        y = today.year - 2
    elif re.search(r"작년|지난\s*해", text):
        y = today.year - 1
    elif re.search(r"올해|금년|이번\s*(?:해|달)|지난\s*달|저번\s*달", text):
        y = today.year if not re.search(r"지난\s*달|저번\s*달", text) or today.month > 1 else today.year - 1
    if y is None:
        return None
    md = re.search(r"(?<!\d)(\d{1,2})\s*월(?:\s*(\d{1,2})\s*일)?", text) or re.search(r"20\d\d\s*[.\-/]\s*(\d{1,2})(?:\s*[.\-/]\s*(\d{1,2}))?", text)
    try:
        if md and md[2]:
            return date(y, int(md[1]), int(md[2])), date(y, int(md[1]), int(md[2]))
        if md:
            m = int(md[1])
            return date(y, m, 1), (date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)) - timedelta(days=1)
    except ValueError:
        return None
    return date(y, 1, 1), date(y, 12, 31)


def _match(bank: str, text: str) -> list[dict]:
    """말한 때가 걸치는 기간들. 읽지 못하면 빈 목록."""
    when = read_when(text)
    if not when:
        return []
    ago = re.search(r"(?<!\d)(?:\d{1,2}|[일이삼사오육칠팔구십])\s*년\s*전", text)   # '3년 전'은 '2026년 전'과 다르다
    side = None if ago else re.search(r"이전|전에|년\s*전|(이후|부터|넘어서)", text)
    a, b = when
    if side:
        a, b = (a, date.max) if side[1] else (date.min, b if re.search(r"이전", text) else a - timedelta(days=1))
    return [p for p in _periods(bank, when[0].year > date.today().year) if a <= p["b"] and b >= p["a"]]


def _year(text: str) -> int | None:
    """한 해만 말했으면 그 해. 다음 대답에서 '10월이요'처럼 달만 말해도 알아듣게 한다."""
    when = read_when(text)
    return when[0].year if when and when[0].year == when[1].year else None


RATE = re.compile(r"변동\s*금리|고정\s*금리|금리[가는]?\s*(?:변동|바뀌|고정)|변동\s*주기|개월\s*(?:마다|변동)|(?:변동|고정)(?:이에요|이요|입니다|형)")   # 금리 종류나 바뀌는 주기를 말했다


def fee_ask(bank: str, kind: str | None = None, only: list[dict] | None = None, text: str = "", rate: bool = False) -> Case | None:
    rate = rate or bool(RATE.search(text))
    got = _periods(bank)
    if not got:
        return None
    f, v = cfg()["fee_when"][bank], View()
    say = (f"{task.josa(f['word'], '은', '는')} 대출을 받으신 때에 따라 다릅니다. 언제 받으신 대출인가요?" if not only else
           f"말씀하신 때에는 요율이 바뀐 날이 있습니다. {', '.join(p['label'] for p in only)} 가운데 언제 받으셨나요?")
    calc = formula_view(bank, v) if HOW.search(text) and not only else None
    until = next((p["after"] for p in got if p.get("after")), None)
    if until and not only:   # 언제까지 내는지는 받은 때와 상관없이 같다
        say = f"{until['s']} {say}"
    if calc:   # 계산 방법을 함께 물었으면 받은 때를 묻기 전에 그것부터 답한다. 요율만 때에 따라 다르고 계산 방법은 같다
        say = f"{formula_say(bank)} {say}"
    view = v.done(v.column(*([v.text("계산식", "title"), calc[0]] if calc else []), *[v.button(p["label"], "fee_when", id=p["id"], kind=kind, **({"rate": True} if rate else {})) for p in only or got]))
    return Case(say, view, f"{say} [화면] {formula_text(bank)}" if calc else say, list({c["id"]: c for c in [*(calc[1] if calc else []), *(sources(until["q"], bank) or [] if until and not only else []), *(sources((f.get("except") or f["note"])["q"], bank) or [])]}.values()), {"kind": "fee_when", "loan": kind, "year": _year(text) if only else None, "rate": rate}, f"{f['word']}(받은 때 묻기)", {"id": None, "loan": kind})


def _rows(p: dict, kind: str | None) -> list:
    """그 대출 종류의 요율. 표의 행이 그 종류로 나뉘어 있지 않으면 pick에 적은 행을, 그것도 없으면 모두 보여 준다."""
    if not kind:
        return p["rows"]
    if at := p.get("pick", {}).get(kind):
        return [p["rows"][i] for i in at]
    return [r for r in p["rows"] if r[0].startswith(kind[:2])] or p["rows"]


def fee_answer(bank: str, pid: str, kind: str | None = None, rate: bool = False) -> Case | None:
    """rate: 고객이 금리 종류나 바뀌는 주기를 말했는가. 그때만 말로 안내하는 조건(note의 when)이 있다."""
    p = next((p for p in _periods(bank, pid == "unknown") if p["id"] == pid), None)
    if not p:
        return None
    f, v = cfg()["fee_when"][bank], View()
    if p["id"] == "unknown":
        say = f"{p['label']}에 받으신 대출의 {task.josa(f['word'], '은', '는')} 아직 공식 자료로 확인하지 못했습니다. 상담원에게 연결해 드릴까요?"
        return Case(say, v.done(v.row(v.button("상담원 연결", "say", text=HUMAN_SAY))), say, [], None, f"{f['word']}(새해 요율 없음)")
    rows = _rows(p, kind)
    what = f"{p['label']}에 받으신 " + (f"{rows[0][0].split('(')[0]}의 " if kind else "가계대출의 ")
    pct = "{:.2f}%".format
    if len(rows) == 1:
        a, b = rows[0][1:]
        say = f"{what}{task.josa(f['word'], '은', '는')} " + (f"금리 종류와 상관없이 {pct(a)}입니다." if a == b else f"{f['cols'][0]} {pct(a)}, {f['cols'][1]} {pct(b)}입니다.")
    else:
        say = f"{what}{task.josa(f['word'], '은', '는')} 아래 표와 같습니다."
    says, facts = [say], {c["id"]: c for c in sources(p["q"], bank)}
    note = f.get("note")
    maybe = note and note.get("when") == "rate"   # 신용대출 고객 가운데 금리 종류를 말한 고객에게만 말한다
    if maybe and kind not in (None, "신용"):
        note = None
    aloud = note and (rate if maybe else note.get("say")) and any(r[1] != r[2] for r in rows)   # 표의 칸 이름만으로는 뜻을 알 수 없는 은행은 표 밑이 아니라 답에서 풀어 준다
    for x in (note if aloud or not maybe or kind else None, p.get("after"), p.get("also") if kind in (None, "신용") else None, f.get("except")):
        if x and (src := sources(x["q"], bank)):
            facts.update({c["id"]: c for c in src})
            if x is not note or aloud:
                says.append(x["s"])
    parts = [v.table(["대출 종류", *f["cols"]], [[r[0], *map(pct, r[1:])] for r in rows], f"{p['label']}에 받은 대출")] + ([v.text(note["s"], "caption")] if note and not aloud and (not maybe or kind) else [])
    if got := formula_view(bank, v):
        parts += [v.text("계산식", "title"), got[0]]
        facts.update({c["id"]: c for c in got[1]})
    if (e := p.get("example")) and (not kind or kind == "부동산담보"):
        parts.append(v.formula(e["result"], e["parts"], "예: " + e["note"]))
    reply = " ".join(says)
    table = " / ".join(f"{r[0]} {f['cols'][0]} {pct(r[1])}, {f['cols'][1]} {pct(r[2])}" for r in rows)
    return Case(reply, v.done(v.card(*parts)), f"{reply} [화면] {table}. {formula_text(bank)}", list(facts.values()), {"kind": "fee_rate"} if maybe and note and kind and not aloud else None, f"{f['word']}({p['label']})", {"id": pid, "loan": kind})


def fee_facts(bank: str, pid: str | None, kind: str | None) -> list[dict]:
    """LLM에 줄 중도상환수수료 사실. 모양은 문서 조각과 같고 from에 원문 조각이 있다. 글과 숫자는 check()가 원문과 맞춰 본 것이다."""
    f, out = cfg()["fee_when"][bank], []

    def add(title: str, says: list[str], q: list) -> None:
        if src := sources(q, bank):
            out.append({"id": f"fee.{len(out)}", "title": title, "text": "\n".join(says), "from": src})
    p = next((p for p in _periods(bank) if p["id"] == pid), None) if pid else None
    if p:
        says, q = [f"{r[0]}: {f['cols'][0]} {r[1]:.2f}%, {f['cols'][1]} {r[2]:.2f}%" for r in _rows(p, kind)], list(p["q"])
        for x in (f.get("note"), p.get("also") if kind in (None, "신용") else None, f.get("except")):
            if x:
                says.append(x["s"])
                q += x["q"]
        add(f"{p['label']}에 받은 가계대출의 {f['word']}", says, q)
    if free := [x for x in cfg()["free"][bank] if sources(x["q"], bank)]:
        add("수수료를 내지 않는 때", [x["s"] for x in free], [q for x in free for q in x["q"]])
    add("계산 방법", [formula_say(bank)], cfg()["formula"][bank]["q"])
    return out


_PLAIN = re.compile(r"중도|조기|상환|수수료율?|해약금율?|요율|신용|주택|담보|부동산|아파트|전세|보증서|대출|받은|받았\S*|받음|(?:20)?\d\d\s*년|작년|올해|재작년|\d{1,2}\s*(?:월|일)|(?:고정|변동)\s*금리|알려\s*\S*|주세요|얼마\S*|[^가-힣]")


def more(text: str) -> bool:
    """받은 때, 대출 종류, 수수료를 뺀 뒤에도 말이 남는지. 남으면 고객의 상황이 들어 있을 수 있다."""
    return len(_PLAIN.sub("", text)) >= 8


# ---------------------------------------------------------------- 시작, 대답 듣기, 버튼
def begin(bank: str, topic: str, text: str, known: dict | None = None) -> Case | None:
    """대표 질문이 정해졌을 때. 여기서 답할 것이 아니면 None(고정 답이나 문서 검색으로 답한다). known: 앞에서 답한 수수료의 받은 때와 종류."""
    if topic == "borrow":
        return credit(bank) if loan_kind(text) == "신용" else kinds() if products(bank) else None
    if topic == "credit":
        return credit(bank)
    if topic == "prepay" and _periods(bank):
        hit = _match(bank, text)
        if not hit and known and known.get("id") and not read_when(text) and not re.search(r"받은\s*지|받은지", text):   # 이미 들은 때를 다시 묻지 않는다
            c = fee_answer(bank, known["id"], (loan_kind(text) if any(re.search(pat, text) for _, pat in KIND) else known["loan"]), bool(RATE.search(text)))   # 종류를 둘 이상 말했으면 하나로 정하지 않는다
            if c:
                c.fee["carried"], c.ask = True, {"kind": "fee_when", "loan": c.fee["loan"], "year": None, "rate": False}   # 받은 때가 다르다고 하면 다시 답한다
            return c
        return fee_answer(bank, hit[0]["id"], loan_kind(text), bool(RATE.search(text))) if len(hit) == 1 else fee_ask(bank, loan_kind(text), hit or None, text)
    return None


FEE = re.compile(r"(?:중도|조기)\s*상환\s*(?:수수료|해약금)")
FEE_OTHER = re.compile(r"디딤돌|보금자리|버팀목|기금|공사|카드론|햇살론|면제|연장|서류|신용\s*점수|제\s*대출|얼마\s*나와")   # 따로 정한 요율이거나 요율표로 답할 수 없는 말


def fee_direct(bank: str, text: str) -> Case | None:
    """처음부터 받은 때와 종류를 함께 말하며 수수료를 물었을 때. 대표 질문 판단은 구체적인 물음으로 보고 넘기지만 요율표로 답할 수 있다."""
    kind = loan_kind(text)
    if not (kind and len(text) <= 60 and FEE.search(text)) or FEE_OTHER.search(text):
        return None
    hit = _match(bank, text)
    return None if not hit else fee_answer(bank, hit[0]["id"], kind, bool(RATE.search(text))) if len(hit) == 1 else fee_ask(bank, kind, hit, text)


def _named(bank: str, text: str) -> list[dict]:
    """말에 이름이 나온 상품. 'Ⅱ'는 2나 투로, 끝의 '대출'은 빼고 말해도 된다."""
    flat, hit = docs.flat(text).lower(), {}
    for p in products(bank):
        name = p["name"]
        names = {name, name.removesuffix("대출").strip() if " " in name else name}
        if "Ⅱ" in name:
            names |= {n for n in (name, name.split(" ", 1)[-1])} | {n.replace("Ⅱ", x) for n in (name, name.split(" ", 1)[-1]) for x in ("2", "투")}
        if got := [n for n in (docs.flat(x).lower() for x in names) if len(n) >= 5 and n in flat]:
            hit[max(got, key=len)] = p
    return [p for n, p in hit.items() if not any(n != m and n in m for m in hit)]   # '직장인대출S'라고 하면 '직장인대출'은 뺀다


def hear(work: task.Work, bank: str, text: str) -> Case | None:
    """규칙만으로 답이 정해지는 말: 우리가 물은 것에 대한 대답이거나 fee_direct. 다른 말이면 None."""
    a = work.ask
    if not (a and a["kind"] == "fee_when") and (c := fee_direct(bank, text)):
        return c
    if not a:
        return None
    if a["kind"] == "fee_when":
        said = f"{a['year']}년 {text}" if a.get("year") and not read_when(text) and re.search(r"(?<!\d)\d{1,2}\s*월", text) else text
        hit = _match(bank, said)
        if not hit:
            return None
        kind = loan_kind(text) or a.get("loan")
        rate = bool(a.get("rate") or RATE.search(text))
        return fee_answer(bank, hit[0]["id"], kind, rate) if len(hit) == 1 else fee_ask(bank, kind, hit, said, rate)
    if a["kind"] == "fee_rate":   # 요율을 들은 뒤 자기 대출의 금리 종류를 말했다. 묻는 말이면 문서에서 답한다
        f = cfg()["fee_when"][bank]
        if len(text) > 40 or not RATE.search(text) or re.search(r"\?|뭐|무엇|어떻|얼마|차이|언제|바꾸|바꿀|전환|나요|까요", text) or not (src := sources(f["note"]["q"], bank)):
            return None
        return Case(f["note"]["s"], None, f["note"]["s"], src, None, f"{f['word']}(금리가 바뀌는 주기)")
    short = len(text) <= 25
    if a["kind"] == "loan_kind":
        return credit(bank) if short and loan_kind(text) == "신용" else None
    hit = _named(bank, text)
    if short and len(hit) == 1:   # 긴 말은 상품에 대한 질문일 수 있어 문서에서 답한다
        return product(bank, hit[0]["id"])
    return credit(bank, True) if short and re.search(r"더\s*보|다른\s*(?:상품|거|것)|나머지", text) else None


def pick(bank: str, name: str, context: dict) -> tuple[str, Case] | None:
    """화면의 버튼. (기록에 남길 고른 것, 답). 자료에 있는 값만 받는다."""
    if name in ("products", "products_more"):
        case, label = credit(bank, name == "products_more"), "다른 상품 보기"
    elif name == "kind" and context.get("kind") == "신용":
        case, label = credit(bank), "신용대출"
    elif name == "product":
        case = product(bank, str(context.get("id")))
        label = case.name if case else ""
    elif name == "fee_when":
        kind = context.get("kind") if context.get("kind") in [k for k, _ in KIND] else None
        case = fee_answer(bank, str(context.get("id")), kind, context.get("rate") is True)
        label = next((p["label"] for p in _periods(bank) if p["id"] == context.get("id")), "")
    else:
        return None
    return (label, case) if case else None


# ---------------------------------------------------------------- 고객이 가진 대출에 맞춘 연체 안내
CANNOT = re.compile(r"못\s*(?:내|낼|갚|갚을)|(?:내|갚)지\s*(?:못|않)|안\s*(?:내|갚)|연체\s*(?:하|되|될|됐|했|중|상태)|밀(?:리|려|렸|린)|늦(?:게|으면|어지)")
GENERAL = re.compile(r"일반\s*(?:적인\s*)?(?:안내|기준|내용)|본인\s*확인\s*(?:없이|안\s*하고|하지\s*않고)")


def wants_mine(work: task.Work, state, text: str) -> bool:
    """이자를 못 내는 사정을 물었고, 그 은행이 전화로 대출을 조회해 주고, 본인 확인을 더 할 수 있을 때."""
    return bool(CANNOT.search(text)) and task.case(work.bank, "loan_check")["how"] == "전화" and work.fails < task.MAX_FAILS and not task.blocked(state, False) and not GENERAL.search(text)


def mine(work: task.Work, state, bank) -> task.Result:
    work.stop()
    work.task = MINE
    if work.verified():
        return task._run(work, state, bank)
    r = task._ask_identity(work)
    r.reply += " 본인 확인을 원하지 않으시면 일반 안내만 해 드리겠습니다."
    v = View()
    r.view = v.done(v.row(v.button("본인 확인 없이 일반 안내 보기", "say", text="본인 확인 없이 일반 안내만 해 주세요")))
    return r


def _general(bank: str) -> tuple[str, list]:
    got = fixed.answer(bank, "overdue") or []
    return " ".join(x["문장"] for x in got), list({c["id"]: c for x in got for c in x["근거"]}.values())


def fact(c: dict) -> dict:
    import doc_answer
    return doc_answer.fact(fixed.AGENT, c)


def _overdue(work: task.Work, bank, head: str) -> task.Result:
    bid = work.bank or task.banks()["default"]
    loans = bank.loans(work.customer)
    if not loans:
        say, src = _general(bid)
        work.stop()
        return task.Result(f"{head} 조회되는 대출이 없어 일반 기준으로 안내해 드립니다. {say}", safe=f"본인 확인을 마치고 조회되는 대출이 없다고 말한 뒤 일반 기준을 안내함. {say}", facts=[fact(c) for c in src])
    if len(loans) > task.MAX_LOANS:
        return task.human(work, f"{head} 대출이 {task.MAX_LOANS}건을 넘어 여기서 안내해 드리기 어렵습니다.", f"이자를 못 낼 때의 안내를 원함. 대출이 {task.MAX_LOANS}건을 넘음")
    if len(loans) == 1:
        work.account = 0
    if work.account is None:
        return task.ask_loan(work, loans, head)
    x = loans[work.account]
    late, kind, small = cfg()["late"], x["kind"], x["amount"] < 50_000_000
    top, rate = late["max"][bid], round(min(x["rate"] + late["add"], late["max"][bid]), 2)
    tagged = {t: s for s in fixed.answer(bid, "overdue") or [] if (t := s.get("종류"))}
    base = next((s for s in fixed.answer(bid, "overdue") or [] if not s.get("종류")), None)
    start = tagged.get(kind)
    if kind == "전세" and (j := late["jeonse"].get(bid)) and (src := sources(j["q"], bid)):
        start = {"문장": j["s"], "근거": src}
    says, src = [f"지금 대출금리 연 {x['rate']}%에 연 {late['add']}%를 더해, 연체이자율은 연 {rate:g}%입니다."], list(base["근거"]) if base else []
    if start:
        says.append(start["문장"])
        src += start["근거"]
    else:
        says.append(f"원금에 연체이자가 붙기 시작하는 때는 공식 자료에서 {x['product'].removeprefix('가상 ')}에 맞는 기준을 확인하지 못했으니, 대출거래약정서에서 확인해 주세요.")
    if small and (got := sources(late["small"]["q"], bid)):
        says.append(f"다만 받으신 금액이 {task.won(x['amount'])}으로 '5천만 원 미만' 기준에 해당해, 만기가 되기 전에는 아직 갚을 때가 되지 않은 원금에 연체이자를 내지 않으셔도 됩니다.")
        src += got
    v = View()
    view = v.done(v.card(v.text(x["product"], "title"), v.table([], [["받은 날", day(x["opened"].isoformat())], ["받은 금액", task.won(x["amount"])], ["지금 금리", f"연 {x['rate']}%"], ["만기일", day(x["maturity"].isoformat())]]),
                         v.formula(f"연체이자율 연 {rate:g}%", [f"대출금리 {x['rate']}%", f"{late['add']}%"], f"최고 연 {top}%", op="+")), v.row(v.button("상담원 연결", "say", text=HUMAN_SAY)))
    work.stop()
    r = task.Result(f"{head} {task.loan_name(x)}({x['product']}) 기준으로 안내해 드립니다. {' '.join(says)} 이자를 내기 어려우시면 {OFFER}",
                    safe=f"본인 확인을 마치고 고객이 가진 {kind}대출에 맞춰 연체이자율과 연체 기준을 안내함. {OFFER}", facts=[fact(c) for c in {c["id"]: c for c in src}.values()])
    r.view = view
    return r


task.EXTRA[MINE] = ({"name": "내 대출의 연체 안내", "kind": "조회", "cat": "대출", "ask": "가지고 계신 대출에 맞춰 안내"}, _overdue)


if __name__ == "__main__":
    problems = check()
    print("\n".join(problems) or "문제 없음")
    print("상품", {b: f"{len(products(b))}/{len(x)}" for b, x in cfg()["credit"]["products"].items()})
    sys.exit(bool(problems))
