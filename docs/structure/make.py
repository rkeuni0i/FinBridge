"""지금 동작하는 구조도를 만든다: docs/structure/구조도.svg → 구조도.png (설치된 Edge나 Chrome으로 그림).
지식베이스 숫자와 준비 상태는 rebuild/kb/에서 읽는다. 시험 화면의 '구조도' 탭은 열 때마다 svg()로 새로 그린다.
흐름이 바뀌면(새 모듈, 새 연결) 이 파일의 그림도 함께 고친다.

    .venv/Scripts/python.exe docs/structure/make.py
"""
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "rebuild" / "core"))
import agent_kb  # noqa: E402
import docs  # noqa: E402

W, H = 1600, 1360
INK, SUB, BLUE, RED, GRAY, NEW = "#1c2330", "#5d6876", "#2b64d6", "#b3261e", "#9aa4b2", "#c2620a"
out = []


def text(x, y, s, size=20, color=INK, weight=400, anchor="middle"):
    out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{s}</text>')


DASH = ' stroke-dasharray="9 7"'


def box(x, y, w, h, title, lines=(), stroke=BLUE, fill="#fff", dash=False, size=24):
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{fill}" stroke="{stroke}" stroke-width="3"{DASH if dash else ""}/>')
    top = y + h / 2 - (len(lines) * 26) / 2 + size * .36
    text(x + w / 2, top, title, size, INK, 700)
    for i, l in enumerate(lines):
        text(x + w / 2, top + 28 + i * 26, l, 18, SUB)


def line(d, color=INK, dash=False):
    m = {INK: "k", BLUE: "b", RED: "r", GRAY: "g", NEW: "n"}[color]
    out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="3" marker-end="url(#{m})"{DASH if dash else ""}/>')


def svg() -> str:
    out.clear()
    kb = {s["담당"]: s for s in agent_kb.summary()}
    load = lambda f: yaml.safe_load((HERE.parents[1] / "rebuild/kb" / f).read_text(encoding="utf-8"))  # noqa: E731
    tasks, banks = load("tasks.yaml")["tasks"], load("banks.yaml")["banks"]
    look = sum(t["kind"] == "조회" for t in tasks.values() if t.get("ready"))
    on = "#e8effc"

    text(60, 58, "FinBridge 은행 상담 에이전트: 지금 동작하는 구조", 32, INK, 700, "start")
    text(60, 90, f"{date.today()} 기준", 18, SUB, 400, "start")
    box(690, 110, 220, 58, "고객 말")
    line("M800 168 V198")
    box(560, 203, 480, 82, "입력 보호", ["번호·비밀번호·이름·상세 주소를 가림"])
    line("M800 285 V315")
    box(520, 320, 560, 118, "상위 에이전트 (Decision 2)", ["담당 · 사기 의심 · 긴급도 · 새 용건 · 상담원 요청 판단", "이어지는 말은 담당 유지, 새 용건이면 담당 변경"], fill=on, size=26)
    line("M520 379 H385")
    box(80, 330, 300, 98, "되묻기", ["용건을 모를 때 한 번만"])
    line("M1080 379 H1215", RED)
    box(1220, 330, 300, 98, "상담원에게 넘김", ["고객이 상담원을 찾으면 바로"], RED)

    # 담당 넷
    out.append(f'<path d="M800 438 V468 M250 468 H1355" fill="none" stroke="{INK}" stroke-width="3"/>')
    for x, w, n, s in ((250, 340, "사기", "의심되면 담당이 누구든 먼저"), (625, 330, "대출", "상품·조건·연체 질문과 조회"), (990, 330, "카드", "분실·도난은 긴급"), (1355, 330, "일반", "예금·이체 등")):
        line(f"M{x} 468 V498")
        box(x - w / 2, 503, w, 86, f"{n} 에이전트", [s], fill=on)

    # 사기
    line("M250 589 V633", BLUE)
    box(80, 638, 340, 100, "모르는 출금·대출이면", ["본인 확인 뒤 거래를 보여 주고", "아는 거래인지 먼저 물음"], size=22)
    line("M250 738 V783", BLUE)
    box(80, 788, 340, 86, "사기 지식베이스", [f"항목 {kb['사기']['항목']}개 · 사실 {kb['사기']['사실']}개"], NEW, "#fff4d6", size=22)
    line("M250 874 V919", BLUE)
    box(80, 924, 340, 100, "사실로만 답변", ["Gemini 3.8 Flash", "예방 질문은 답하고 원래 담당으로"], fill=on, size=22)

    # 대출·카드·일반: 업무인지 질문인지
    for x in (625, 990, 1355):
        line(f"M{x} 589 V633", BLUE)
    box(460, 638, 1060, 100, "전화 업무인지 질문인지 판단 (Decision 2)", [f"업무 {len(tasks)}가지 가운데 고름. 대출이면 대표 질문인지도 함께 봄"], fill=on)
    line("M625 738 V783", BLUE)
    box(460, 788, 330, 86, "대출 질문", [f"상품표 · 고정 답 · 문서 {docs.count('대출')}건 검색"], NEW, "#fff4d6", size=22)
    line("M625 874 V919", BLUE)
    box(460, 924, 330, 100, "근거를 확인하고 답변", ["문서 답은 문장마다 근거·숫자 확인", "걸리면 멈추고 상담원에게"], fill=on, size=22)
    empty = [n for n in ("카드", "일반") if not kb[n]["준비됨"]]
    c, dash = (GRAY, True) if empty else (BLUE, False)
    line("M935 738 V783", c, dash)
    box(820, 788, 230, 86, "카드·일반 질문", [f"{'·'.join(empty)} 자료가 비어 있음" if empty else "지식베이스"], c, "#f6f7f9" if empty else on, dash, 22)
    line("M935 874 V919", c, dash)
    box(820, 924, 230, 100, "상담원 연결 안내" if empty else "사실로만 답변", ["자료를 채우면 답변"] if empty else [], c, "#f6f7f9" if empty else on, dash, 22)
    line("M1300 738 V783", BLUE)
    box(1080, 788, 440, 86, "전화 업무", [f"은행 규칙표({len(banks)}곳)에서 전화로 되는지 확인"], NEW, "#fff4d6", size=22)
    line("M1190 874 V919", BLUE)
    line("M1410 874 V919", BLUE)
    box(1080, 924, 215, 100, "본인 확인 뒤 처리", [f"조회 {look}가지", "이체 한도 낮추기"], size=20)
    box(1305, 924, 215, 100, "그 밖의 업무", ["방문·앱 방법 안내", "또는 상담원 연결"], size=20)

    box(80, 1062, 1440, 74, "대화 상태와 기록 (모든 담당이 함께 씀)", ["담당 · 긴급도 · 가린 앞 대화 · 처리 결과. 본인 확인 번호와 조회한 금액은 AI에 보내지 않고 저장하지 않음"], NEW, "#fff4d6", size=21)
    line("M330 1136 V1171")
    line("M1270 1136 V1171")
    box(80, 1176, 500, 108, "고객 페이지 (/)", ["답과 근거 · 상품 카드·버튼·수식 · 본인 확인창", "상담원이 받으면 이 창에서 이어서 대화"], size=21)
    box(1020, 1176, 500, 108, "상담원 페이지 (/staff)", ["실시간 상담함 · 앞선 상담 정리 · 답장", "추천 답변 1~2개와 관련 자료 · 상담 현황 · 지식"], RED, size=21)
    line("M580 1213 H1015", RED)
    line("M1020 1249 H585", RED)
    text(800, 1202, "고객 말 (상담 중에는 AI가 답하지 않음)", 18, RED, 700)
    text(800, 1275, "상담원의 답장 · AI가 할 수 있는 새 문의는 맡기기", 18, RED, 700)
    for x, k, f, d, s in ((80, BLUE, on, "", "AI가 하는 일"), (250, BLUE, "#fff", "", "프로그램 · 화면"), (450, NEW, "#fff4d6", "", "자료 · 기록"), (610, RED, "#fff", "", "상담원"), (740, GRAY, "#f6f7f9", ' stroke-dasharray="6 4"', "자료 준비 중")):
        out.append(f'<rect x="{x}" y="1312" width="34" height="20" rx="5" fill="{f}" stroke="{k}" stroke-width="2.5"{d}/>')
        text(x + 44, 1329, s, 18, INK, 400, "start")
    text(1520, 1329, "아직 없음: 여러 질문 나눠 처리, 음성 상담, 상담원 로그인", 18, SUB, 400, "end")

    return wrap(W, H)


def wrap(w: int, h: int) -> str:
    """모아 둔 그림 조각(out)을 SVG 하나로 묶는다."""
    marks = "".join(f'<marker id="{i}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5.5" markerHeight="5.5" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{c}"/></marker>'
                    for i, c in (("k", INK), ("b", BLUE), ("r", RED), ("g", GRAY), ("n", NEW)))
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="Pretendard, Malgun Gothic, sans-serif"><defs>{marks}</defs><rect width="{w}" height="{h}" fill="#fff"/>{"".join(out)}</svg>'


def save(picture: str, name: str, w: int, h: int) -> None:
    (HERE / f"{name}.svg").write_text(picture, encoding="utf-8")
    exe = next(p for p in (Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"), Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")) if p.exists())
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:   # 한글 경로를 못 쓰는 경우가 있어 임시 폴더에 그린 뒤 옮긴다
        page, shot = Path(t) / "p.html", Path(t) / "p.png"
        page.write_text(f'<meta charset="utf-8"><style>body{{margin:0}}svg{{display:block}}</style>{picture}', encoding="utf-8")
        subprocess.run([str(exe), "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={Path(t) / 'u'}", "--force-device-scale-factor=2",
                        f"--window-size={w},{h}", f"--screenshot={shot}", page.as_uri()], check=True, timeout=40, capture_output=True)
        for _ in range(40):   # Edge는 그림을 다 쓰기 전에 끝나기도 한다
            if shot.exists() and shot.stat().st_size:
                break
            time.sleep(0.5)
        time.sleep(0.5)
        shutil.copyfile(shot, HERE / f"{name}.png")
    print(HERE / f"{name}.png")


if __name__ == "__main__":
    save(svg(), "구조도", W, H)
