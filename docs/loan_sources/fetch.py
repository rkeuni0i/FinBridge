"""대출 담당이 쓸 공식 자료를 받아 글자만 text/<id>.txt로 저장하고 index.json에 은행·주소·받은 날·sha256을 남긴다.
본문(text/)과 받은 파일(files/)은 저장소에 올리지 않는다.

    .venv/Scripts/python.exe docs/loan_sources/fetch.py [id ...]     (id를 주면 그것만 다시 받음)
    .venv/Scripts/python.exe docs/loan_sources/fetch.py --local      (받지 않고 files/로 본문만 다시 만든다)

sources.yaml에 browser: 날짜가 있는 문서(신한은행 상품·공지)는 주소로 받을 수 없어, 그날 브라우저로 공식 화면을 열어 보이는 글을 files/에 저장했다.
다시 받으려면 화면을 다시 열어 files/의 파일과 browser 날짜를 바꾼다. 이 프로그램은 저장된 파일로 본문만 만든다.
"""
import concurrent.futures as cf
import hashlib
import html
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import quote, urlsplit

import yaml

HERE = Path(__file__).resolve().parent
TEXT, FILES = HERE / "text", HERE / "files"


ROW = "\x01"   # 이미 글로 바꾼 표의 줄바꿈


def table(inner: str) -> str:
    """표 한 행을 한 줄로 만든다. 합친 칸(colspan·rowspan)은 풀어서 되풀이해, 숫자가 어느 항목인지 줄만 봐도 알게 한다."""
    out, down = [], {}   # down: 열 번호 → (남은 행 수, 글)
    head = re.split(r"(?i)<tr\b", inner, maxsplit=1)[0]
    if cap := re.sub(r"<[^>]+>", " ", head).strip():
        out.append(cap)
    for row in re.split(r"(?i)<tr\b", inner)[1:]:
        cells, blocks = [], []
        def fill():
            while len(cells) in down:
                left, text = down[len(cells)]
                if left > 1:
                    down[len(cells)] = (left - 1, text)
                else:
                    del down[len(cells)]
                cells.append(text)
        found = re.findall(r"(?is)<t[dh]\b([^>]*)>(.*?)(?=<t[dh]\b|</t[dh]>|</tr>|$)", row)
        for attr, text in found:
            fill()
            text = re.sub(r"[^\S\x01]+", " ", re.sub(r"<[^>]+>", " ", text)).strip()
            if ROW in text:   # 안에 표가 든 칸은 그 표를 그대로 쓴다
                blocks.append(text)
                text = ""
            span = {k: min(int(v), 50) for k, v in re.findall(r"(?i)(colspan|rowspan)\s*=\s*[\"']?(\d+)", attr)}
            cols, rows = max(span.get("colspan", 1), 1), max(span.get("rowspan", 1), 1)
            again = text if len(text) <= 40 else "〃"
            for i in range(cols if len(found) > 1 or cells else 1):
                if rows > 1:
                    down[len(cells)] = (rows - 1, again)
                cells.append(again if i else text)
        if found:
            fill()
        if any(cells):
            out.append(" | ".join(cells))
        out += blocks
    return ROW + ROW.join(out) + ROW


def body(raw: bytes) -> str:
    m = re.search(rb"charset=[\"']?([\w-]+)", raw[:3000])
    t = raw.decode("cp949" if m and m.group(1).lower() in (b"euc-kr", b"ks_c_5601-1987") else "utf-8", "replace")
    t = re.sub(r"(?is)<(script|style|noscript|svg|select)\b.*?</\1>|<!--.*?-->", " ", t)
    t = re.sub(r"\s+", " ", t)   # 소스의 줄바꿈은 화면의 줄바꿈이 아니다
    n = 1
    while n:   # 안쪽 표부터 글로 바꾼다
        t, n = re.subn(r"(?is)<table\b[^>]*>((?:(?!<table\b).)*?)</table>", lambda m: table(m.group(1)), t)
    t = t.replace(ROW, "\n")
    t = re.sub(r"(?i)</?(p|div|li|tr|br|h\d|dt|dd|table|ul|section)\b[^>]*>", "\n", t)
    return html.unescape(re.sub(r"<[^>]+>", " ", t))


def get(r: dict, local: bool = False) -> str:
    f = FILES / (r["id"] + (".pdf" if ".pdf" in r["url"].lower() else ".html"))
    if local or r.get("browser"):
        if not f.exists():
            raise RuntimeError("브라우저로 저장한 파일이 없음")
        return text_of(r, f, f.read_bytes())
    cmd = ["curl", "-sL", "--fail", "-m", "40", "-A", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "-o", str(f), r["url"]]
    if subprocess.run(cmd).returncode:
        raise RuntimeError("받지 못함")
    raw = f.read_bytes()
    prd = re.search(r"spot\.wooribank.*[?&]PRD_CD=(P\d+)", r["url"])
    if prd:  # 우리은행 상품 쪽은 설명을 따로 불러오므로 화면이 하는 요청을 똑같이 보내 이어 붙인다
        page = raw.decode("utf-8", "replace")
        inet = re.search(r"INET_XUSE_CD_LIST = '([^']*)'", page)
        form = f"PRD_CD={prd.group(1)}&pPRD_CD=02&INET_XUSE_CD={inet.group(1) if inet else ''}&YYYYMMDD={date.today():%Y%m%d}"
        path = re.search(r"tabGb\) \{ +//상품설명.*?'(/pot/jcc[^']+)'", page, re.S).group(1)
        more = subprocess.run(["curl", "-sL", "--fail", "-m", "40", "-A", "Mozilla/5.0", "-H", "X-Requested-With: XMLHttpRequest",
                               "-e", r["url"], "-d", form, "https://spot.wooribank.com" + path], capture_output=True).stdout
        if "대출".encode() not in more or "오류가 발생".encode() in more:
            raise RuntimeError("상품설명을 받지 못함")
        raw += more
        f.write_bytes(raw)
    if r.get("kfb"):   # 은행연합회 공시는 화면에서 은행과 연도를 고르면 표를 따로 불러온다(화면이 하는 요청 그대로)
        raw = kfb_fee(r["kfb"], r["year"])
        f.write_bytes(raw)
    if r.get("code"):   # 아이엠뱅크 상품 쪽도 내용을 따로 불러온다(화면이 하는 요청 그대로)
        raw = im_product(r["code"]).encode()
        f.write_bytes(raw)
    return text_of(r, f, raw)


def text_of(r: dict, f: Path, raw: bytes) -> str:
    r["sha256"] = hashlib.sha256(raw).hexdigest()
    if raw[:5].startswith(b"%PDF"):
        t = subprocess.run(["pdftotext", "-enc", "UTF-8", "-layout", str(f), "-"], capture_output=True, check=True).stdout.decode("utf-8", "replace")
    else:
        t = body(raw)
    # PDF는 새 쪽의 첫 줄 앞에 \f를 남긴다(원문을 그 쪽으로 열 때 쓴다)
    t = re.sub(r"[\x00-\x08\x0e-\x1f] ?|[\ue000-\uf8ff]", "", t)   # 글꼴에만 있는 기호와 제어 문자
    pages = [[x for x in (re.sub(r"\s+", " ", x).strip(" |") for x in page.split("\n")) if x] for page in t.split("\f")]
    if raw.startswith(b"%PDF"):
        pages = [pages[0]] + [["\f" + p[0], *p[1:]] if p else ["\f"] for p in pages[1:]]
    lines = [x for page in pages for x in page]
    return "\n".join(cut(lines, *r["cut"]) if r.get("cut") else lines)


def kfb_fee(bank: str, year: int) -> bytes:
    """은행연합회 중도상환수수료율 공시. 받은 표에는 연도가 없어, 고른 기준 연도를 첫 줄에 적는다."""
    raw = subprocess.run(["curl", "-sL", "--fail", "-m", "40", "-A", "Mozilla/5.0", "-d", f"standard={year}&BankValue={bank}&SortType=",
                          "https://portal.kfb.or.kr/compare/commission_loan_search_result.php"], capture_output=True, check=True).stdout
    if not re.search(r"\d\.\d\d%", raw.decode("cp949", "replace")):
        raise RuntimeError("공시 요율을 받지 못함")
    return f'<meta charset="euc-kr"><p>기준 연도 {year}년 중도상환수수료율</p>'.encode("cp949") + raw


def im_product(code: str) -> str:
    def ask(name, **d):
        form = "_JSON_=" + quote(quote(json.dumps(d)))
        return json.loads(subprocess.run(["curl", "-sL", "--fail", "-m", "40", "-A", "Mozilla/5.0", "-d", form, f"https://www.imbank.co.kr/{name}.jct"],
                                         capture_output=True, check=True).stdout)
    top = ask("fnl_ebz_41030_loan_d001", PD_CD=code, VLD_VAL="01")
    rows = ask("fnc_ebz_official_notice_t001", PD_HLV_CD_NM=code, BIZ_DVCD="01")
    out = [f"<h1>{top['PD_NM']}</h1><p>{top['PD_SMRY_CN']}</p><p>{top['DELB_NO']}</p>"]
    out += [f"<p>{k}: {top[c] or ''}</p>" for k, c in (("대출대상", "LO_TRGET_CUST_CN"), ("대출한도", "LO_LMT_CN"), ("대출금리", "LO_INRST_CN"))]
    for g in rows["REC2"]:
        g = g["PD_GROUP_TPCD"]
        out += [f"<h2>{x['PUTUP_WRIT_CN']}</h2>" for x in rows["REC1"] if x["PD_MCLS_CD_NM"] == "ROOT" and x["PD_SCLS_CD_NM"] == g]
        out += [f"<div>{x['PUTUP_WRIT_CN'] or ''}</div>" for x in rows["REC1"] if x["PD_MCLS_CD_NM"] == g]
    if len(out) < 8:
        raise RuntimeError("상품 내용을 받지 못함")
    return '<meta charset="utf-8">' + "\n".join(out)


def cut(lines: list[str], start: str, end: str | None = None) -> list[str]:
    """메뉴가 긴 쪽에서 본문만: start로 시작하는 첫 줄부터 end로 시작하는 줄 앞까지. 표시가 없으면(쪽이 바뀌었으면) 저장하지 않는다."""
    a = next((i for i, x in enumerate(lines) if x.startswith(start)), None)
    b = len(lines) if end is None else next((i for i, x in enumerate(lines) if a is not None and i > a and x.startswith(end)), None)
    if a is None or b is None:
        raise RuntimeError("본문 표시를 찾지 못함(쪽이 바뀜)")
    return lines[a:b]


def own(lines: list[str], shared) -> list[str]:
    """여러 쪽에 똑같이 나오는 줄을 뺀다. 다만 금리표의 제목 줄과 기준일은 어느 상품이나 같으므로, 이 쪽에만 있는 표 바로 앞의 것은 남긴다."""
    out, wait = [], []
    for l in lines:
        if shared(l):
            wait = [*wait, l][-4:]
            continue
        if " | " in l and re.search(r"\d", l):
            out += [w for w in wait if " | " in w or w.startswith("기준일자")]
        wait = []
        out.append(l)
    return out


def main() -> None:
    TEXT.mkdir(exist_ok=True)
    FILES.mkdir(exist_ok=True)
    rows = yaml.safe_load((HERE / "sources.yaml").read_text(encoding="utf-8"))
    old = {r["id"]: r for r in json.loads((HERE / "index.json").read_text(encoding="utf-8"))} if (HERE / "index.json").exists() else {}
    local, ids = "--local" in sys.argv, [a for a in sys.argv[1:] if a != "--local"]
    todo = [r for r in rows if not ids or r["id"] in ids]
    texts, bad = {}, []
    with cf.ThreadPoolExecutor(6) as ex:
        for r, x in zip(todo, ex.map(lambda r: _try(r, local), todo)):
            if isinstance(x, Exception):
                bad.append(f"{r['id']}: {x}")
            else:
                texts[r["id"]] = x
    # 같은 사이트의 여러 쪽에 똑같이 나오는 줄(메뉴, 바닥글)은 뺀다
    host = defaultdict(list)
    for r in todo:
        if r["id"] in texts and ".pdf" not in r["url"].lower() and not r.get("cut") and not r.get("code") and not r.get("browser"):
            host[urlsplit(r["url"]).netloc.split(".", 1)[-1]].append(r["id"])
    for ids in host.values():
        seen = Counter(l for i in ids for l in set(texts[i].split("\n")))
        for i in ids:
            if len(ids) >= 3:
                texts[i] = "\n".join(own(texts[i].split("\n"), lambda l: seen[l] >= max(3, len(ids) * .7)))
    for r in todo:
        if r["id"] in texts:
            (TEXT / f"{r['id']}.txt").write_text(texts[r["id"]], encoding="utf-8")
            until = re.findall(r"(?:(?:심[의사]필|준법심의).{0,60}?[~∼]|유효기간\s*:?(?:\s*20[\d.\s]{6,12}[~∼])?)\s*((?:20)?\d\d)\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})", texts[r["id"]].replace("\n", " "))
            old[r["id"]] = {**r, "받은 날": str(r["browser"]) if r.get("browser") else old[r["id"]]["받은 날"] if local else str(date.today()), "글자 수": len(texts[r["id"]]),
                            "유효 끝": max(("20{}-{:0>2}-{:0>2}".format(u[0][-2:], *u[1:]) for u in until), default=None)}
    keep = {r["id"] for r in rows}
    (HERE / "index.json").write_text(json.dumps([v for k, v in old.items() if k in keep], ensure_ascii=False, indent=1), encoding="utf-8")
    sys.path.insert(0, str(HERE.parents[1] / "rebuild" / "core"))
    import docs   # 받은 것을 DB에 넣는다
    print("DB: 문서 %d건, 검색용 조각 %d개" % docs.sync("대출"))
    late = [f"유효기간 지남: {k} {v['유효 끝']}" for k, v in old.items() if k in keep and v.get("유효 끝") and v["유효 끝"] < str(date.today())]
    print(f"{len(texts)}건 저장", *bad, *late, sep="\n")


def _try(r, local):
    try:
        return get(r, local)
    except Exception as e:  # noqa: BLE001  하나가 실패해도 나머지를 받는다
        return e


if __name__ == "__main__":
    main()
