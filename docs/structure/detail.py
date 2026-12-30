"""지금 동작하는 구조를 처음부터 끝까지 자세히: docs/structure/구조도_상세.svg·png. 개수는 실제 파일에서 읽는다.
흐름이 바뀌면 이 파일도 함께 고친다.

    .venv/Scripts/python.exe docs/structure/detail.py
"""
import yaml

import make
import docs  # noqa: E402  rebuild/core/docs.py
from make import BLUE, GRAY, INK, NEW, RED, SUB, line, text

ROOT = make.HERE.parents[1]
W, H = 2000, 2850
AI, DATA = "#e8effc", "#fff4d6"


def ai(x, y, w, h, title, *lines, size=22):
    make.box(x, y, w, h, title, lines, BLUE, AI, size=size)


def rule(x, y, w, h, title, *lines, size=22):
    make.box(x, y, w, h, title, lines, INK, "#fff", size=size)


def data(x, y, w, h, title, *lines, size=22):
    make.box(x, y, w, h, title, lines, NEW, DATA, size=size)


def human(x, y, w, h, title, *lines, size=22):
    make.box(x, y, w, h, title, lines, RED, "#fff", size=size)


def empty(x, y, w, h, title, *lines, size=22):
    make.box(x, y, w, h, title, lines, GRAY, "#f6f7f9", True, size)


def path(d, color=INK):
    make.out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="3"/>')


def svg() -> str:
    make.out.clear()
    load = lambda f: yaml.safe_load((ROOT / "rebuild/kb" / f).read_text(encoding="utf-8"))  # noqa: E731
    tasks, banks = load("tasks.yaml")["tasks"], load("banks.yaml")["banks"]
    ready = [t for t in tasks.values() if t.get("ready")]
    look = sum(t["kind"] == "조회" for t in ready)
    fraud = next(s for s in make.agent_kb.summary() if s["담당"] == "사기")

    text(60, 58, "FinBridge 은행 상담 에이전트: 자세한 구조", 34, INK, 700, "start")
    text(60, 92, f"{make.date.today()} 기준, 지금 동작하는 것만", 19, SUB, 400, "start")

    # 1. 입력과 상위 판단
    rule(850, 110, 300, 56, "고객 말")
    line("M1000 166 V191")
    rule(700, 196, 600, 84, "입력 보호", "번호·비밀번호·상세 주소는 규칙, 놓친 이름은 PC 안의 작은 모델")
    line("M1000 280 V315")
    data(60, 335, 380, 120, "대화 상태", "담당 · 긴급도 · 가린 앞 대화", "다시 켜면 상담함의 상담만 이어 감")
    line("M440 395 H555")
    ai(560, 320, 880, 150, "1. 상위 판단 · Decision 2", "한 번에 물음: 담당 · 긴급도 · 사기 의심 · 상담원 요청 · 사기 예방 질문", "첫말이면 용건이 드러났는지, 담당이 있으면 새 용건인지도 물음", size=26)
    line("M1440 395 H1555", BLUE, True)
    ai(1560, 335, 380, 120, "판단이 실패하면", "담당이 있으면 그대로 유지", "없으면 Gemini 3.8 Flash가 분류")
    line("M1000 470 V505")
    rule(560, 510, 880, 150, "2. 담당 정하기 (규칙)", "사기 의심 → 담당이 누구든 사기  /  예방 질문 → 사기가 답하고 돌아감", "이어지는 말 → 담당 유지  /  새 용건 → 다시 분류", size=26)
    line("M560 585 H445")
    rule(60, 530, 380, 110, "되묻기", "용건을 모르거나 못 알아들으면 한 번만")
    line("M1440 585 H1555", RED)
    human(1560, 530, 380, 110, "상담원 연결", "고객이 상담원을 찾으면 바로")
    path("M1000 660 V690 M270 690 H1000")
    line("M270 690 V720")
    line("M880 690 V720")

    # 2. 사기
    rule(60, 725, 420, 72, "사기 에이전트", "사기가 의심되거나 예방 방법을 물을 때")
    line("M270 797 V820")
    rule(60, 825, 420, 142, "모르는 출금·대출이면 확인 먼저", "본인 확인 → 거래 조회 → 아는 거래인지 물음", "아는 거래 → 원래 담당 / 모르는 거래 → 상담원", "확인하는 동안 변경은 막음 (고르기만 Decision 2)")
    line("M270 967 V990", RED)
    text(285, 985, "피해·위험 신호·예방 질문", 16, RED, 700, "start")
    data(60, 995, 420, 70, "사기 지식베이스", f"항목 {fraud['항목']}개 · 사실 {fraud['사실']}개를 모두 줌")
    line("M270 1065 V1088")
    ai(60, 1093, 420, 70, "답변 · Gemini 3.8 Flash (음성은 Helium)", "사실에 있는 말만, 쓴 사실 번호도 적음")
    line("M270 1163 V1186")
    rule(60, 1191, 420, 80, "답변과 근거 보여 주기", "사실마다 적힌 상담원 연결 여부를 따름")

    # 3. 전화 업무
    ai(560, 725, 640, 100, "3. 전화 업무인지 판단 · Decision 2", f"업무 {len(tasks)}가지 가운데 고름. 대출이면 대표 질문인지도 함께 물음")
    line("M880 825 V865")
    data(560, 870, 640, 90, "은행 규칙표", f"고른 은행(6곳 가운데)에서 전화로 되는 업무인지" if len(banks) == 6 else f"고른 은행({len(banks)}곳 가운데)에서 전화로 되는 업무인지")
    path("M880 960 V980 M655 980 H1105")
    for x in (655, 880, 1105):
        line(f"M{x} 980 V1000")
    rule(560, 1005, 190, 100, "방문·앱 업무", "정해진 문장 안내", "+ 앱 열기 버튼", size=20)
    rule(770, 1005, 220, 100, "직접 처리", f"조회 {look} · 한도 낮추기", "내 대출 연체 안내", size=20)
    human(1010, 1005, 190, 100, "그 밖의 업무", "상담원 연결", size=20)
    line("M880 1105 V1145")
    rule(640, 1150, 480, 84, "번호 전용 입력창", "AI로 보내지 않고 기록에도 남기지 않음")
    line("M880 1234 V1270")
    rule(640, 1275, 480, 110, "본인 확인", "계좌번호·이름·생년월일 → 계좌 비밀번호", "3번 틀리면 30분 막음")
    line("M880 1385 V1420")
    rule(640, 1425, 480, 110, "규칙 검사", "사기 의심이면 안 함, 확인 중이면 조회만", "한도는 낮추기만, 분명한 '네'를 들은 뒤에만 변경")
    path("M1120 1330 H1195 M1120 1480 H1195", RED)
    line("M1195 1330 V1710", RED)
    text(1157, 1320, "확인 실패", 16, RED, 700)
    text(1157, 1470, "사기 의심", 16, RED, 700)
    line("M880 1535 V1570")
    rule(640, 1575, 480, 90, "업무 처리와 결과 안내", "정해진 문장에 결과를 채움 (AI가 쓰지 않음)")
    data(60, 1288, 420, 84, "틀린 횟수 DB", "고객별로 셈, 번호 원문은 저장 안 함")
    line("M640 1330 H485")
    line("M480 1330 H635")
    data(60, 1575, 420, 90, "가상 은행 자료", "고객 · 계좌 · 거래 · 한도 · 대출")
    line("M640 1620 H485")
    line("M480 1620 H635")

    # 4. 대출 질문
    line("M1200 775 H1265")
    text(1232, 803, "질문", 17, INK, 700)
    path("M1235 775 V700 H1825")
    line("M1825 700 V720")
    rule(1270, 725, 390, 122, "대출 질문", "상품·받은 때별 요율 → 상품표와 규칙", f"대표 질문 {len(load('loan_fixed.yaml')['topics']) - 2}가지 → 은행별 고정 답", "그 밖의 질문 → 아래로 (문서에서 찾기)")
    line("M1465 847 V865")
    data(1270, 870, 390, 116, f"대출 문서 {docs.count('대출')}건", "고른 은행과 공공기관 문서만", "유효기간이 지난 문서는 뺌")
    line("M1465 986 V1025")
    rule(1270, 1030, 390, 116, "4. 조각 20개 찾기", "뜻 검색 + 단어 검색", "겹치는 글은 빼고 이어진 표는 함께")
    line("M1465 1146 V1185")
    ai(1270, 1190, 390, 116, "5. 답변 · 3.8 Flash (음성은 Helium)", "문장마다 근거 번호를 적음", "3.5초 동안 말이 없으면 하나 더 요청")
    line("M1465 1306 V1345")
    ai(1270, 1350, 390, 142, "6. 문장마다 확인", "근거 번호, 연체는 대출 종류까지 (규칙)", "숫자·단위·짝이 맞는지 (규칙)", "숫자의 뜻이 맞는지 (Decision 2)")
    line("M1465 1492 V1531")
    rule(1270, 1536, 390, 129, "통과한 문장부터 화면에", "근거를 누르면 원문이 열림", "걸리면 거기서 멈추고 상담원")
    text(1465, 1690, "상품·요율은 카드·버튼·수식(A2UI)으로 보여 줌", 16, SUB, 700)

    # 5. 카드·일반 질문
    empty(1710, 725, 230, 100, "카드·일반 질문", size=21)
    line("M1825 825 V865", GRAY, True)
    empty(1710, 870, 230, 100, "지식베이스", "아직 비어 있음", size=21)
    line("M1825 970 V1185", GRAY, True)
    empty(1710, 1190, 230, 100, "상담원 연결 안내", size=21)

    # 미리 준비
    line("M1300 238 H1970 V1088 H1665", BLUE, True)
    text(1640, 226, "대출 문의로 보이면 판단과 동시에 답을 준비", 18, BLUE, 700)

    human(60, 1715, 1880, 74, "상담원(사람) 연결: 고객 요청 · 사기 피해 · 본인 확인 실패 · 근거나 숫자가 맞지 않음 · 자료 없음", "넘기는 것: 연결 까닭 · 남은 질문 · 안내한 내용 · 본인 확인 여부 (기록을 그대로 옮김, AI 요약 아님)", size=21)
    # 6. 상담원 페이지
    text(60, 1828, "상담원 페이지 (/staff): 넘어올 때와, 상담 중 고객이 말할 때마다", 20, RED, 700, "start")
    line("M232 1838 V1853", RED)
    data(60, 1858, 344, 142, "실시간 상담함", "대기 → 상담원 상담 → AI로 돌아감", "대기 중에는 AI가 계속 답하고", "상담원이 받으면 AI는 답하지 않음", size=21)
    line("M404 1929 H439")
    rule(444, 1858, 344, 142, "새 문의 확인과 자료 찾기", "다른 업무·사기 의심인지 (Decision 2)", "대출 문서 · 사기 지식 · 은행 규칙표", "자료가 없으면 정해진 첫인사만", size=21)
    line("M788 1929 H823")
    ai(828, 1858, 344, 142, "추천 답변 1~2개", "Gemini 3.8 Flash", "가린 대화와 찾은 자료만 보냄", size=21)
    line("M1172 1929 H1207")
    ai(1212, 1858, 344, 142, "문장마다 확인", "근거 · 숫자(규칙) · 뜻(Decision 2)", "걸린 문장부터 뒤는 버림", size=21)
    line("M1556 1929 H1591")
    human(1596, 1858, 344, 142, "상담원이 고쳐서 답장", "AI가 할 수 있는 새 문의: 'AI에게 맡기기'", "은행 앱에서 하는 업무: 앱 열기 버튼", "마치면 AI가 앞 대화를 이어받음", size=21)
    data(60, 2030, 1880, 62, "대화 기록: 가린 대화 · 담당 · 쓴 근거 · 처리 결과를 DB(PostgreSQL)에 저장(상담원 페이지 '상담 현황'). 번호 원문과 조회한 금액은 저장하지 않음", size=21)

    # 7. 음성 상담
    make.voice_part(2145, 60, 1940, INK)

    for x, c, f, d, s in ((60, BLUE, AI, "", "AI 모델이 하는 일"), (290, INK, "#fff", "", "프로그램(규칙)이 하는 일"), (570, NEW, DATA, "", "자료 · DB"), (730, RED, "#fff", "", "상담원"), (870, GRAY, "#f6f7f9", ' stroke-dasharray="6 4"', "아직 비어 있음")):
        make.out.append(f'<rect x="{x}" y="2762" width="34" height="20" rx="5" fill="{f}" stroke="{c}" stroke-width="2.5"{d}/>')
        text(x + 44, 2779, s, 18, INK, 400, "start")
    text(60, 2822, "답이 나오기까지(중앙값): 고정 답·상품 카드 0.42~0.50초(12-28, 5문장을 6번씩) · 화면 버튼 0.03초(12-28) · 업무 안내 0.65초(12-22) · 문서 답의 첫 문장 3.9초(12-22)", 19, INK, 700, "start")
    text(1940, 2779, "아직 없음: 여러 질문 나눠 처리, 실제 은행 연결, 상담원 로그인", 18, SUB, 400, "end")
    return make.wrap(W, H)


if __name__ == "__main__":
    make.save(svg(), "구조도_상세", W, H)
