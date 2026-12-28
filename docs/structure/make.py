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

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "rebuild" / "core"))
import agent_kb  # noqa: E402
import docs  # noqa: E402

W, H = 1600, 1290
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
    text(60, 58, "FinBridge 은행 상담 에이전트: 지금 동작하는 구조", 32, INK, 700, "start")
    text(60, 90, f"{date.today()} 기준", 18, SUB, 400, "start")
    box(690, 115, 220, 62, "고객 말", fill="#e8effc")
    line("M800 177 V213")
    box(600, 218, 400, 82, "입력 보호", ["번호·비밀번호·이름·상세 주소를 가림"])
    line("M800 300 V336")
    box(520, 341, 560, 122, "상위 에이전트 (Decision 2)", ["담당 · 사기 의심 · 긴급도 · 새 용건 · 상담원 요청 판단", "이어지는 말은 담당 유지, 새 용건이면 담당 변경"], fill="#e8effc", size=26)
    line("M520 402 H385")
    box(80, 351, 300, 102, "되묻기", ["용건을 모를 때 한 번만"])
    line("M1080 402 H1215")
    box(1220, 351, 300, 102, "상담원에게 넘김", ["모든 담당에서 넘길 수 있음"], RED)

    xs = {"사기": 230, "대출": 610, "카드": 990, "일반": 1370}
    out.append(f'<path d="M800 463 V510 M230 510 H1370" fill="none" stroke="{INK}" stroke-width="3"/>')
    for s in agent_kb.summary():
        n, x, files = s["담당"], xs[s["담당"]], docs.count(s["담당"])
        on = s["준비됨"] or bool(files)
        c, fill = (BLUE, "#e8effc") if on else (GRAY, "#f6f7f9")
        line(f"M{x} 510 V551")
        box(x - 150, 556, 300, 92, f"{n} 에이전트", {"사기": ["모르는 출금·대출은 확인 먼저"], "카드": ["분실·도난은 긴급"], "대출": ["상품 카드 · 고정 답 · 문서 답변"], "일반": ["조회·한도 낮추기 처리"]}[n], c, fill, not on)
        line(f"M{x} 648 V748", c, not on)
        box(x - 150, 753, 300, 92, f"{n} 문서 검색 (RAG)" if files else f"{n} 지식베이스", [f"문서 {files}건 · 고른 은행과 공공기관" if files else f"항목 {s['항목']}개 · 사실 {s['사실']}개" if on else "아직 비어 있음"], c, fill, not on)
        line(f"M{x} 845 V881", c, not on)
        box(x - 150, 886, 300, 92, "문장마다 확인하고 답변" if files else "지식베이스로 답변" if on else "상담원 연결 안내", ["근거·숫자·대출 종류 확인"] if files else ["Gemini 3.8 Flash"] if on else ["전화 업무는 은행별로 안내" if n == "일반" else "전화 업무는 은행별로 안내"], c, fill, not on, 22)

    line("M1430 653 V700 H290 V653", RED)   # 사기 ⇄ 다른 담당
    for x in (670, 1050, 1430):
        line(f"M{x} 700 V653", RED)
    out.append('<rect x="585" y="710" width="430" height="28" fill="#fff"/>')
    text(800, 730, "사기 예방 질문은 사기가 잠깐 답하고 원래 담당으로 돌아감", 18, RED, 700)

    box(80, 1008, 1440, 62, "대화 상태와 기록 (모든 담당이 함께 씀): 담당 · 긴급도 · 앞 대화 · 지나온 담당", stroke=INK, fill="#fff4d6", size=21)
    line("M330 1070 V1106")
    line("M1270 1070 V1106")
    box(80, 1111, 500, 108, "고객 페이지 (/)", ["답과 근거 · 상품 카드·버튼·수식 · 본인 확인창", "상담원이 받으면 이 창에서 이어서 대화"], size=21)
    box(1020, 1111, 500, 108, "상담원 페이지 (/staff)", ["실시간 상담함 · 앞선 상담 정리 · 답장", "추천 답변 1~2개와 관련 자료 · 상담 현황 · 지식"], RED, size=21)
    line("M580 1148 H1015", RED)
    line("M1020 1184 H585", RED)
    text(800, 1137, "고객 말 (상담 중에는 AI가 답하지 않음)", 18, RED, 700)
    text(800, 1210, "상담원의 답장", 18, RED, 700)
    out.append(f'<rect x="80" y="1246" width="34" height="20" rx="5" fill="#e8effc" stroke="{BLUE}" stroke-width="2.5"/>')
    text(124, 1263, "답변까지 동작", 18, INK, 400, "start")
    out.append(f'<rect x="270" y="1246" width="34" height="20" rx="5" fill="#f6f7f9" stroke="{GRAY}" stroke-width="2.5" stroke-dasharray="6 4"/>')
    text(314, 1263, "담당 판단은 동작, 지식베이스 준비 중", 18, INK, 400, "start")
    text(1520, 1263, "아직 없음: 여러 질문 나눠 처리, 음성 상담", 18, SUB, 400, "end")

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
