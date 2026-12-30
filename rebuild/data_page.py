"""지금 가진 은행 자료와 상담 기록이 어디에 어떻게 저장되어 있는지 직접 보는 화면을 만든다. 읽기만 하고 아무것도 고치지 않는다.

    .venv/Scripts/python.exe rebuild/data_page.py      → data/rebuild/results/저장된_자료.html (이 PC에만 둔다. 은행 문서 전문과 상담 기록이 들어 있다)
"""
import json
import sqlite3
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "rebuild" / "core"))
import docs  # noqa: E402
import handoff  # noqa: E402

OUT = ROOT / "data/rebuild/results/저장된_자료.html"
RECENT = 40   # 화면에 싣는 최근 상담 수


def load(p: str):
    text = (ROOT / p).read_text(encoding="utf-8")
    return json.loads(text) if p.endswith(".json") else yaml.safe_load(text)


def documents(banks: dict) -> list[dict]:
    out = []
    for kind, folder in (("대출", "loan_sources"), ("사기", "fraud_sources")):
        for x in load(f"docs/{folder}/index.json"):
            p = ROOT / "docs" / folder / "text" / f"{x['id']}.txt"
            text = p.read_text(encoding="utf-8") if p.exists() else ""
            end = x.get("유효 끝")
            out.append({"분야": kind, "은행": banks.get(x.get("bank"), x.get("bank")) or x["기관"], "제목": x.get("title") or x["내용"], "주소": x.get("url") or x["주소"], "받은 날": x.get("받은 날"), "글자 수": x.get("글자 수") or len(text),
                        "유효 끝": end, "지남": bool(end) and end < date.today().isoformat(), "조각": len(docs.pieces(text)) if kind == "대출" and text else None, "파일": p.relative_to(ROOT).as_posix(), "본문": text})
    return out


def talks() -> tuple[int, list[dict]]:
    files = sorted((ROOT / "data/rebuild/conversations").glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    return len(files), [{"파일": p.name, "말": [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x]} for p in files[:RECENT]]


def main() -> None:
    b = load("rebuild/kb/banks.yaml")["banks"]
    names = {k: v["name"] for k, v in b.items()}
    d, (n, recent) = documents(names), talks()
    try:
        c = sqlite3.connect(f"file:{(ROOT / 'data/rebuild/bank/attempts.sqlite').as_posix()}?mode=ro", uri=True)
        tries = c.execute("select count(*) from attempts").fetchone()[0]
        c.close()
    except sqlite3.Error:
        tries = 0
    fixed = load("rebuild/kb/loan_fixed.yaml")
    products = load("rebuild/kb/loan_products.yaml")
    customers = load("rebuild/bank/virtual_bank.yaml")["customers"]
    where = [
        ["은행 문서 목록", "docs/loan_sources/index.json, docs/fraud_sources/index.json", "JSON 파일", f"대출 {sum(x['분야'] == '대출' for x in d)}건, 사기 {sum(x['분야'] == '사기' for x in d)}건. 제목·주소·받은 날·유효 끝"],
        ["은행 문서 본문", "docs/loan_sources/text/, docs/fraud_sources/text/", "글 파일(txt)", "문서 하나에 파일 하나. 원본(PDF·웹페이지)은 옆의 files/에 있다"],
        ["문서 검색 색인", "data/rebuild/index/대출.npz", "숫자 배열 파일", "대출 문서를 약 500자씩 나눈 조각의 뜻을 숫자로 바꾼 것. 조각의 글은 본문 파일에서 읽는다"],
        ["은행별 전화 업무·대표번호", "rebuild/kb/banks.yaml", "YAML 파일", f"은행 {len(b)}곳"],
        ["대출 고정 답, 상품표", "rebuild/kb/loan_fixed.yaml, loan_products.yaml", "YAML 파일", "근거 문서의 원문과 함께 적어 둔 답과 상품"],
        ["사기 안내 자료", "rebuild/kb/fraud.yaml", "YAML 파일", f"항목 {len(load('rebuild/kb/fraud.yaml')['entries'])}개"],
        ["일반·카드 답변 자료", "rebuild/kb/general.yaml, card.yaml", "YAML 파일", f"일반 {len(load('rebuild/kb/general.yaml')['entries'])}개, 카드 {len(load('rebuild/kb/card.yaml')['entries'])}개. 비어 있어 상담원에게 넘긴다"],
        ["가상 고객·계좌·거래", "rebuild/bank/virtual_bank.yaml", "YAML 파일", f"만들어 낸 고객 {len(customers)}명. 이체 한도를 바꿔도 파일은 그대로이고 서버를 끄면 처음으로 돌아간다"],
        ["본인 확인 틀린 횟수", "data/rebuild/bank/attempts.sqlite", "SQLite(DB)", f"{tries}줄. 이 프로그램에서 DB를 쓰는 곳은 여기뿐이다"],
        ["상담 내용", "data/rebuild/conversations/", "JSONL 파일", f"상담 {n}건. 상담 하나에 파일 하나, 고객 말 한 번에 한 줄"],
        ["상담 상태(AI·대기·상담원·끝남)", "data/rebuild/live.json", "JSON 파일", "상담 번호마다 상태와 시각"],
    ]
    data = {"만든 때": datetime.now().isoformat(sep=" ", timespec="minutes"), "저장": where, "문서": d, "상담 수": n, "상담": [{**t, "연결": any(handoff.why(x) for x in t["말"])} for t in recent],
            "고정": fixed, "상품": products, "은행": b}
    blob = json.dumps(data, ensure_ascii=False, default=str).replace("</", "<\\/")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(PAGE.replace("__DATA__", blob), encoding="utf-8")
    print(OUT, f"{OUT.stat().st_size / 1e6:.1f}MB", Counter(x["은행"] for x in d if x["분야"] == "대출"))


PAGE = """<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>저장된 자료</title>
<style>
body{font:15px/1.6 "Malgun Gothic",sans-serif;color:#1c2430;background:#f6f7f9;margin:0}main{max-width:1180px;margin:0 auto;padding:24px 20px 60px}
h1{font-size:24px;margin:0 0 4px}p{margin:6px 0 14px;color:#4a5565}nav{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0}button{font:inherit;padding:7px 14px;border:1px solid #c9d0da;background:#fff;border-radius:6px;cursor:pointer}
button[aria-pressed=true]{background:#1f4fbf;border-color:#1f4fbf;color:#fff}.box{background:#fff;border:1px solid #dde2ea;border-radius:8px;overflow:auto}table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:8px 12px;border-bottom:1px solid #edf0f4;vertical-align:top}
th{background:#f0f3f7;position:sticky;top:0;white-space:nowrap}td.n{text-align:right;white-space:nowrap}.box>table td:nth-child(4),.box>table td:nth-child(5){white-space:nowrap}code{font:13px Consolas,monospace;overflow-wrap:anywhere}select,input{font:inherit;padding:7px 10px;border:1px solid #c9d0da;border-radius:6px;background:#fff}input{width:280px}
.row{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 12px;align-items:center}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.6 Consolas,"Malgun Gothic",monospace;margin:0;padding:14px}tr.go{cursor:pointer}tr.go:hover{background:#f3f7ff}.old{color:#b3261e}
.two{display:grid;grid-template-columns:minmax(260px,360px) 1fr;gap:14px}.two .box{max-height:72vh}.me{color:#1f4fbf;font-weight:600}@media(max-width:760px){.two{grid-template-columns:1fr}}
</style><main><h1>저장된 자료</h1><p id="made"></p><nav id="nav"></nav><section id="out"></section></main>
<script id="d" type="application/json">__DATA__</script><script>
const D=JSON.parse(document.getElementById("d").textContent),out=document.getElementById("out"),nav=document.getElementById("nav");
const el=(t,x,c)=>{const e=document.createElement(t);if(x!=null)e.textContent=x;if(c)e.className=c;return e};
const table=(head,rows)=>{const t=el("table"),h=el("tr");head.forEach(x=>h.append(el("th",x)));t.append(h);rows.forEach(r=>{const l=el("tr");r.cells.forEach(c=>l.append(c instanceof Node?c:el("td",c,typeof c==="number"?"n":"")));if(r.go){l.className="go";l.tabIndex=0;l.onclick=r.go;l.onkeydown=e=>{if(e.key==="Enter")r.go()}}t.append(l)});const b=el("div",null,"box");b.append(t);return b};
const code=x=>{const d=el("td");d.append(el("code",x));return d};
document.getElementById("made").textContent=D["만든 때"]+"에 이 PC의 파일을 읽어 만들었습니다. 은행 자료와 상담 기록은 대부분 DB가 아니라 파일로 저장됩니다.";
function places(){out.replaceChildren(table(["무엇","어디에","형식","들어 있는 것"],D["저장"].map(r=>({cells:[r[0],code(r[1]),r[2],r[3]]}))))}
function docs(){const row=el("div",null,"row"),s=el("select"),q=el("input"),n=el("span"),hold=el("div");s.setAttribute("aria-label","은행");q.placeholder="제목이나 본문에서 찾기";q.setAttribute("aria-label","찾을 말");["모든 곳",...new Set(D["문서"].map(x=>x["은행"]))].forEach(x=>s.append(el("option",x)));row.append(s,q,n);
 const draw=()=>{const k=q.value.trim(),L=D["문서"].filter(x=>(s.value==="모든 곳"||x["은행"]===s.value)&&(!k||x["제목"].includes(k)||x["본문"].includes(k)));n.textContent=L.length+"건 · 줄을 누르면 저장된 본문이 열립니다";
 hold.replaceChildren(table(["은행·기관","분야","제목","받은 날","유효 끝","글자 수","검색 조각"],L.map(x=>({cells:[x["은행"],x["분야"],x["제목"],x["받은 날"],x["지남"]?el("td",x["유효 끝"]+" (지남)","old"):x["유효 끝"]||"-",x["글자 수"],x["조각"]??"-"],go:()=>{const b=el("button","목록으로");b.onclick=()=>out.replaceChildren(row,hold);const a=el("a","원래 주소");a.href=x["주소"];a.target="_blank";a.rel="noreferrer";const t=el("div",null,"row");t.append(b,el("strong",x["은행"]+" · "+x["제목"]),a,el("code",x["파일"]));const p=el("div",null,"box");p.append(el("pre",x["본문"]||"(본문 파일 없음)"));out.replaceChildren(t,p);scrollTo(0,0)}}))))};
 s.onchange=q.oninput=draw;draw();out.replaceChildren(row,hold)}
function talk(){const w=el("div",null,"two"),v=el("div",null,"box");const show=t=>{const f=el("div");t["말"].forEach((x,i)=>{const d=el("details"),s=el("summary");s.style.padding="8px 14px";s.append(el("span",(i+1)+". 고객: "+(x["고객"]||"(없음)"),"me"),document.createElement("br"),"상담: "+(x["상담"]||"(없음)"));d.append(s,el("pre",JSON.stringify(x,null,2)));f.append(d)});v.replaceChildren(el("p","파일: "+t["파일"]+" · 한 줄을 누르면 저장된 그대로 보입니다"),f);v.firstChild.style.padding="0 14px"};
 w.append(table(["시작","첫 말","상담원"],D["상담"].map(t=>({cells:[(t["말"][0]["시각"]||"").replace("T"," ").slice(5,16),t["말"][0]["고객"]||"(없음)",t["연결"]?"연결":"-"],go:()=>show(t)}))),v);if(D["상담"][0])show(D["상담"][0]);out.replaceChildren(el("p","전체 "+D["상담 수"]+"건 가운데 최근 "+D["상담"].length+"건입니다. 시험으로 한 상담도 들어 있습니다. 이름·번호는 [이름], [전화번호]처럼 가린 뒤 저장하고, 본인 확인 창에 넣은 값과 조회한 금액은 저장하지 않습니다."),w)}
function raw(k,note){return()=>{const b=el("div",null,"box");b.append(el("pre",JSON.stringify(D[k],null,2)));out.replaceChildren(el("p",note),b)}}
const T=[["저장된 곳",places],["은행 문서",docs],["상담 내용",talk],["대출 고정 답",raw("고정","rebuild/kb/loan_fixed.yaml의 내용입니다.")],["상품표",raw("상품","rebuild/kb/loan_products.yaml의 내용입니다.")],["은행별 전화 업무",raw("은행","rebuild/kb/banks.yaml의 내용입니다.")]];
T.forEach(([n,f],i)=>{const b=el("button",n);b.setAttribute("aria-pressed",i===0);b.onclick=()=>{nav.querySelectorAll("button").forEach(x=>x.setAttribute("aria-pressed",x===b));f()};nav.append(b)});places();
</script></html>"""

if __name__ == "__main__":
    main()
