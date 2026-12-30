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
import voice  # noqa: E402

W, H = 1600, 2790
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


def voice_part(top: int, left: int, right: int, program: str = BLUE) -> None:
    """음성 상담이 도는 순서. 높이는 620. 자세한 구조도도 함께 쓴다. program: 프로그램이 하는 일의 테두리 색."""
    ai, wide = "#e8effc", right - left
    text(left, top, "음성 상담 (시험)", 26, INK, 700, "start")
    text(right, top, f"동시에 {voice.MOST}건까지(상담원 통화 포함) · AI와 {voice.LIMIT // 60}분, 상담원 통화까지 더해 {voice.CALL // 60}분", 18, SUB, 400, "end")

    text(left, top + 42, "AI와 상담할 때", 20, BLUE, 700, "start")
    gap, y, h = 42, top + 60, 124
    w = (wide - gap * 5) / 6
    steps = (("고객 목소리", ["브라우저 마이크"], program, "#fff"), ("받아쓰기", ["Gemini Live 1", "덜 끝난 말은 합침"], BLUE, ai),
             ("답 만들기", ["맨 위 '고객 말'부터", "글 상담과 같음"], BLUE, ai), ("답 읽기", ["Gemini Live 1", "조회 내용은 뺌"], BLUE, ai),
             ("읽은 말 확인", ["답과 다른 말은 막고", "틀린 숫자면 끊음"], program, "#fff"), ("고객에게", ["소리로 들려주고", "글은 대화창에"], program, "#fff"))
    for i, (title, lines, stroke, fill) in enumerate(steps):
        x = left + i * (w + gap)
        box(x, y, w, h, title, lines, stroke, fill, size=22)
        if i:
            line(f"M{x - gap} {y + h / 2} H{x - 5}")
    back = y + h + 34
    line(f"M{right - w / 2} {y + h} V{back} H{left + w / 2} V{y + h + 5}")
    text((left + right) / 2, back + 26, "이어서 듣기. 읽는 도중에 고객이 말하거나 버튼을 누르면 멈춤. 첫 안내는 미리 만들어 둔 소리로 바로 틂", 18, INK, 700)

    y = top + 300
    text(left, y, "상담원과 통화할 때 (상담원이 상담을 받고 통화를 연결하면. AI는 답하지 않음)", 20, RED, 700, "start")
    side, mid, x = wide * .22, wide * .34, left + wide * .33
    a, b = y + 20, y + 180
    box(left, a, side, 96, "고객", ["고객 페이지 · 휴대폰"], program, size=22)
    box(x, a, mid, 96, "두 목소리를 이어 줌", ["서버가 바로 전달, AI를 거치지 않음"], program, size=22)
    box(right - side, a, side, 96, "상담원", ["상담원 페이지"], RED, size=22)
    for p, q in ((left + side, x), (x + mid, right - side)):
        line(f"M{p + 5} {a + 32} H{q - 5}", RED)
        line(f"M{q - 5} {a + 64} H{p + 5}", RED)
    line(f"M{x + mid / 2} {a + 96} V{b - 5}")
    box(x, b, mid, 96, "양쪽 말을 따로 받아쓰기", ["Gemini Live 1 · 끊겨도 통화는 이어짐"], BLUE, ai, size=22)
    line(f"M{x + mid} {b + 48} H{right - side - 5}")
    box(right - side, b, side, 96, "가려서 기록", ["상담원 페이지에 한 마디씩", "고객 말로 추천 답변"], NEW, "#fff4d6", size=22)
    line(f"M{left + side / 2} {a + 96} V{b - 5}")
    box(left, b, side, 96, "상담원이 마치면", ["AI가 이어받아", "다시 듣고 답을 읽음"], program, size=22)


def model_names() -> dict:
    """역할마다 지금 쓰는 모델 이름. rebuild/kb/models.yaml에서 읽는다."""
    kb = yaml.safe_load((HERE.parents[1] / "rebuild/kb/models.yaml").read_text(encoding="utf-8"))
    return {k: " ".join(w.capitalize() if w[0].isalpha() else w for w in v["model"].split("/")[-1].split("-")) for k, v in kb.items()}


def model_part(top: int, left: int, right: int, program: str = BLUE) -> None:
    """인터페이스마다 어떤 모델이 어떤 일을 하는지. 높이는 715."""
    ai, m, wide, gap = "#e8effc", model_names(), right - left, 42
    text(left, top, "인터페이스마다 연결된 모델", 26, INK, 700, "start")
    text(right, top, "파란 칸이 AI 모델. 이름은 models.yaml에서 읽음", 18, SUB, 400, "end")
    w = (wide - gap * 4) / 5
    for i, t in enumerate(("인터페이스", "듣기 · 읽어 들이기", "판단", "답 만들기", "내보내기")):
        text(left + i * (w + gap) + w / 2, top + 42, t, 20, BLUE, 700)
    rows = ((("글 상담", ["고객 페이지"], 0), ("모델 없음", ["적은 글 그대로"], 0), (m["judge"], ["담당·사기·업무 판단"], 1), (m["answer"], ["사기·대출 답변"], 1), ("모델 없음", ["대화창에 글로"], 0)),
            (("음성 상담 (시험)", ["고객 페이지 · 휴대폰"], 0), (m["voice"], ["목소리를 받아쓰기"], 1), (m["judge"], ["담당·사기·업무 판단"], 1), (m["answer_voice"], ["사기·대출 답변"], 1), (m["voice"], ["답을 소리로 읽기"], 1)),
            (("사진으로 묻기 (시험)", ["고객 페이지"], 0), (m["photo"], ["사진 속 글 옮겨 적기"], 1), (m["judge"], ["고객이 보낸 뒤 판단"], 1), (m["answer"], ["사기·대출 답변"], 1), ("모델 없음", ["대화창에 글로"], 0)),
            (("상담원 추천 답변", ["상담원 페이지"], 2), ("모델 없음", ["가린 상담 기록"], 0), ("모델 없음", ["AI가 정한 담당을 따름"], 0), (m["answer"], ["추천 답변 1~2개"], 1), ("상담원이 고름", ["고객에게 바로 가지 않음"], 2)),
            (("상담원 통화 (시험)", ["고객 ↔ 상담원 페이지"], 2), (m["voice"], ["양쪽 말을 따로 받아쓰기"], 1), ("모델 없음", ["AI가 판단하지 않음"], 0), (m["answer"], ["상담원에게 추천 답변만"], 1), ("모델 없음", ["목소리를 그대로 전달"], 0)))
    look = ((program, "#fff"), (BLUE, ai), (RED, "#fff"))
    for j, row in enumerate(rows):
        y = top + 58 + j * 106
        for i, (title, lines, kind) in enumerate(row):
            x = left + i * (w + gap)
            box(x, y, w, 84, title, lines, *look[kind], size=20)
            if i:
                line(f"M{x - gap} {y + 42} H{x - 5}")
    y = top + 620
    text(left, y, f"함께 쓰는 모델: 판단 모델이 응답하지 않으면 첫 말은 {m['judge_fallback']}가 담당을 대신 정함", 18, SUB, 400, "start")
    text(left, y + 28, f"이 PC에서 도는 모델: 대출 문서 검색 {docs.MODEL.split('/')[-1]}, 이름·주소 가리기 koelectra-ko-pii-ner", 18, SUB, 400, "start")
    text(left, y + 56, "고정 답, 상품표, 업무 안내, 마무리 인사는 답변 모델을 쓰지 않음", 18, SUB, 400, "start")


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
    box(80, 330, 300, 98, "되묻기", ["용건을 모르거나 못 알아들은 말", "다른 은행 상품이면 한 번"])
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
    box(80, 924, 340, 100, "사실로만 답변", ["예방 질문은 답하고 피해가 있는지 물음", "있으면 상담원, 없으면 원래 담당으로"], fill=on, size=22)

    # 대출·카드·일반: 업무인지 질문인지
    for x in (625, 990, 1355):
        line(f"M{x} 589 V633", BLUE)
    box(460, 638, 1060, 100, "전화 업무인지 질문인지 판단 (Decision 2)", [f"업무 {len(tasks)}가지 가운데 고름. 대출이면 대표 질문인지, 고객 상황을 말했는지도 함께 봄"], fill=on)
    line("M625 738 V783", BLUE)
    box(460, 788, 330, 86, "대출 질문", [f"상품표 · 고정 답 · 문서 {docs.count('대출')}건 검색"], NEW, "#fff4d6", size=22)
    line("M625 874 V919", BLUE)
    box(460, 924, 330, 100, "근거를 확인하고 답변", ["수수료는 고객 상황에 맞춰 AI가 씀", "문장마다 근거·숫자를 확인"], fill=on, size=22)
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
    box(80, 1176, 500, 108, "고객 페이지 (/) · 휴대폰 데모", ["음성(시험): Gemini Live 1이 듣고 읽음, 답은 Helium", "사진(시험): 문자 사진의 글을 읽어 고객 말로 보냄"], size=21)
    box(1020, 1176, 500, 108, "상담원 페이지 (/staff)", ["실시간 상담함 · 앞선 상담 정리 · 답장", "추천 답변 1~2개와 관련 자료 · 상담 현황 · 지식"], RED, size=21)
    line("M580 1213 H1015", RED)
    line("M1020 1249 H585", RED)
    text(800, 1202, "고객 말 (상담 중에는 AI가 답하지 않음)", 18, RED, 700)
    text(800, 1275, "상담원의 답장 · 음성 통화(시험) · 새 문의는 AI에게 맡기기", 18, RED, 700)
    voice_part(1350, 80, 1520)
    model_part(1990, 80, 1520)
    for x, k, f, d, s in ((80, BLUE, on, "", "AI가 하는 일"), (250, BLUE, "#fff", "", "프로그램 · 화면"), (450, NEW, "#fff4d6", "", "자료 · 기록"), (610, RED, "#fff", "", "상담원"), (740, GRAY, "#f6f7f9", ' stroke-dasharray="6 4"', "자료 준비 중")):
        out.append(f'<rect x="{x}" y="2735" width="34" height="20" rx="5" fill="{f}" stroke="{k}" stroke-width="2.5"{d}/>')
        text(x + 44, 2752, s, 18, INK, 400, "start")
    text(1520, 2752, "아직 없음: 여러 질문 나눠 처리, 상담원 로그인", 18, SUB, 400, "end")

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
