"""지금 지식베이스와 DB가 어디에 연결되고 언제 쓰이는지: docs/structure/구조도_자료연결.svg·png. 개수는 실제 파일에서 읽는다.

    .venv/Scripts/python.exe docs/structure/data_map.py
"""
import json

import yaml

import make
import docs  # noqa: E402  rebuild/core/docs.py
from make import BLUE, GRAY, INK, NEW, RED, SUB, box, line, text

ROOT = make.HERE.parents[1]
W, ROW, TOP = 1800, 112, 205
ON, OFF, DB = "#e8effc", "#f6f7f9", "#fff4d6"


def rows() -> list[tuple]:
    kb = {s["담당"]: s for s in make.agent_kb.summary()}
    load = lambda p: yaml.safe_load((ROOT / "rebuild" / p).read_text(encoding="utf-8"))  # noqa: E731
    tasks, banks = load("kb/tasks.yaml")["tasks"], load("kb/banks.yaml")["banks"]
    people = load("bank/virtual_bank.yaml")["customers"]
    cases = [c for b in banks.values() for c in b["cases"]]
    ready, wired = sum(bool(t.get("ready")) for t in tasks.values()), sum(bool(c.get("tasks")) for c in cases)
    official = len(json.loads((ROOT / "docs" / "fraud_sources" / "index.json").read_text(encoding="utf-8")))

    def empty(n):
        return (("담당이 " + n + "이고", "업무가 아닌 질문일 때"), n + " 에이전트", (n + " 지식베이스", f"{kb[n]['파일'].split('/')[-1]} · 아직 비어 있음", f"사기 항목 {len(kb[n]['가져다 씀'])}개를 함께 쓰도록 적어 둠"), ("채우면 보냄", "지금은 상담원 안내"), "off")
    # (언제, 쓰는 곳, (자료 이름, 파일, 내용), AI에게 보내는 것, 종류)
    return [
        (("고객이 말할 때마다", "가장 먼저"), "상위 에이전트", ("분류 기준", "top4 · turn · urgency.yaml", "담당 4개, 사기 의심, 긴급도, 상담원 요청 기준"), ("보냄", "판단 모델이 읽음"), "kb"),
        (("사기가 의심되거나", "예방 방법을 물을 때"), "사기 에이전트", ("사기 지식베이스", f"fraud.yaml · 항목 {kb['사기']['항목']}개, 사실 {kb['사기']['사실']}개", f"공식 자료 {official}건과 법령에서 옮기고 출처를 붙임"), ("보냄", "답변 모델이 읽음"), "kb"),
        (("모르는 출금·대출이라고", "말했을 때"), "사기 에이전트", ("확인 단계", "fraud_check.yaml · virtual_bank.yaml", "본인 확인 뒤 거래를 읽어 주고 아는 거래인지 물음"), ("고객 말만 보냄", "거래 내용은 안 보냄"), "kb"),
        (("대출 대표 질문이면", "업무 판단과 한 번에 고름"), "대출 에이전트", ("고정 답", f"loan_fixed.yaml · 은행별 답 {sum(map(len, load('kb/loan_fixed.yaml')['answers'].values()))}개", "문장마다 문서 원문이 붙음. 기간이 지난 문서면 쓰지 않음"), ("질문 목록만 보냄", "답은 프로그램이 말함"), "kb"),
        (("신용대출 상품, 받은 때별", "수수료율을 묻거나 버튼을 누를 때"), "대출 에이전트", ("상품표와 조건 규칙", f"loan_products.yaml · 신용대출 상품 {sum(map(len, load('kb/loan_products.yaml')['credit']['products'].values()))}개", "카드·버튼·수식 화면(A2UI)을 프로그램이 조립. 값마다 문서 원문이 붙음"), ("안 보냄", "프로그램이 답함"), "kb"),
        (("이자를 못 낼 때를 묻고", "본인 확인을 마친 뒤"), "대출 에이전트", ("고객의 대출 + 연체 기준", "virtual_bank.yaml · loan_fixed.yaml", "가진 대출의 종류·금액·금리에 맞는 기준만 말함"), ("안 보냄", "'안내함'만 기록"), "db"),
        (("담당이 대출이고", "그 밖의 질문일 때"), "대출 에이전트", ("대출 문서 (RAG)", f"loan_sources · 공식 문서 {docs.count('대출')}건", "고른 은행과 공공기관 문서에서 조각 20개를 찾음"), ("찾은 조각만 보냄", "답변 모델이 읽음"), "kb"),
        (("대출 답에 숫자가 있을 때", "문장이 끝날 때마다"), "숫자 확인", ("답변 근거 조각", "그 문장이 근거로 댄 조각만", "값·단위·짝(가계/기업 등)은 규칙으로, 뜻은 판단 모델로"), ("문장과 근거를 보냄", "판단 모델이 읽음"), "kb"),
        *(empty(n) for n in ("카드", "일반")),
        (("담당이 일반·카드·대출이면", "말할 때마다"), "업무 판단", ("업무 목록", f"tasks.yaml · 업무 {len(tasks)}가지", f"직접 처리 {ready}가지, 나머지는 안내·연결"), ("보냄", "판단 모델이 읽음"), "kb"),
        (("업무로 판단됐을 때", "전화로 되는지 확인"), "업무 안내", ("은행 규칙표", f"banks.yaml · 은행 {len(banks)}곳, 케이스 {len(cases)}개", f"챗봇이 쓰는 것은 {wired}개, 나머지는 문서에만 나옴"), ("안 보냄", "프로그램이 읽음"), "kb"),
        (("조회·변경을 시작할 때", "번호 전용 입력창"), "본인 확인", ("가상 은행 자료: 고객 · 계좌", f"virtual_bank.yaml · 고객 {len(people)}명", "계좌번호, 이름, 생년월일, 비밀번호와 비교"), ("안 보냄", "프로그램만 봄"), "db"),
        (("본인 확인이 틀릴 때마다", "새 상담에서도 이어짐"), "본인 확인", ("틀린 횟수 DB", "attempts.sqlite", "3번 틀리면 30분 막음. 번호 원문은 저장 안 함"), ("안 보냄", "프로그램만 봄"), "db"),
        (("본인 확인을 마친 뒤", "(변경은 동의한 뒤)"), "업무 처리", ("가상 은행 자료: 거래 · 한도 · 대출", "virtual_bank.yaml", "바꾼 한도는 서버를 다시 켜면 처음 값으로 돌아감"), ("안 보냄", "프로그램만 봄"), "db"),
        (("고객이 말할 때마다", "앞 대화를 이어 볼 때"), "모든 에이전트", ("상담 상태", "서버 메모리", "담당, 긴급도, 가린 앞 대화. 다시 켜면 상담함의 상담만 기록에서 이어 감"), ("앞 대화만 보냄", "번호는 가린 상태"), "db"),
        (("답할 때마다 저장", "'상담 현황'에서 읽음"), "기록", ("대화 기록", "conversations/ · 상담마다 파일 하나", "가린 말과 처리 결과. 조회한 이름·금액은 없음"), ("추천 답변 때만 보냄", "가린 최근 대화만"), "db"),
        (("상담원에게 넘어갈 때와", "상담원 상담 중 고객 말마다"), "상담원 도우미", ("대출 문서 · 사기 지식 · 은행 규칙표", "loan_sources · fraud.yaml · banks.yaml", "새 문의인지 업무 목록으로 먼저 보고, 맞는 자료로 추천 답변 1~2개를 만듦"), ("찾은 자료를 보냄", "가린 대화와 함께, 답변 모델이 읽음"), "kb"),
        (("상담이 오갈 때마다", "두 페이지가 함께 봄"), "실시간 상담함", ("상담함 상태", "live.json", "AI·대기·상담원 가운데 누구 차례인지와 시각만. 대화 내용은 없음"), ("안 보냄", "이 PC에만 있음"), "db"),
    ]


def size() -> tuple[int, int]:
    return W, TOP + ROW * len(rows()) + 70


def svg() -> str:
    make.out.clear()
    data = rows()
    text(60, 58, "지식베이스와 DB 연결: 지금 어디에 연결되고 언제 쓰나", 32, INK, 700, "start")
    text(60, 92, "위에서 아래로 상담이 진행되는 순서. 화살표는 자료를 읽거나 쓰는 방향", 19, SUB, 400, "start")
    for x, s in ((215, "언제"), (560, "쓰는 곳"), (1115, "지식베이스 · DB"), (1635, "AI 모델에 보내나")):
        text(x, 160, s, 22, INK, 700)
    make.out.append(f'<path d="M60 178 H1740" stroke="{INK}" stroke-width="2"/>')
    for i, (when, who, (name, file, what), sent, kind) in enumerate(data):
        y = TOP + i * ROW
        c, fill, off = {"kb": (BLUE, ON, False), "off": (GRAY, OFF, True), "db": (NEW, DB, False)}[kind]
        text(215, y + 40, when[0], 19, INK, 700)
        text(215, y + 66, when[1], 18, SUB)
        box(430, y + 8, 260, 76, who, stroke=GRAY if off else INK, fill="#fff", dash=off, size=22)
        both = name in ("틀린 횟수 DB", "상담 상태", "상담함 상태") or "한도" in name
        if who == "기록":
            line(f"M690 {y + 46} H790", c, off)
        else:
            line(f"M800 {y + 46} H695", c, off)
            if both:
                line(f"M740 {y + 46} H795", c, off)
        box(800, y, 630, 92, name, stroke=c, fill=fill, dash=off, size=22, lines=(f"{file}", what))
        text(1635, y + 40, sent[0], 20, RED if sent[0] in ("보냄", "찾은 조각만 보냄", "문장과 근거를 보냄", "찾은 자료를 보냄", "추천 답변 때만 보냄") else INK, 700)
        text(1635, y + 66, sent[1], 18, SUB)
    y = TOP + ROW * len(data) + 22
    for x, c, f, d, s in ((60, BLUE, ON, "", "지식베이스 · 규칙 (사람이 채우는 파일)"), (470, GRAY, OFF, ' stroke-dasharray="6 4"', "아직 비어 있음"), (670, NEW, DB, "", "고객 자료 · 상태 · 기록 (상담 중 읽고 쓰는 것)")):
        make.out.append(f'<rect x="{x}" y="{y}" width="34" height="20" rx="5" fill="{f}" stroke="{c}" stroke-width="2.5"{d}/>')
        text(x + 44, y + 17, s, 18, INK, 400, "start")
    return make.wrap(*size())


if __name__ == "__main__":
    make.save(svg(), "구조도_자료연결", *size())
