"""바꿀 구조 제안(검토용, 아직 만들지 않음): docs/structure/구조도_변경안.svg·png. 주황색이 바뀌는 곳.

    .venv/Scripts/python.exe docs/structure/plan_change.py
"""
import make
from make import BLUE, INK, NEW, RED, SUB, box, line, text

W, H = 1600, 1330
ON, OR = "#e8effc", "#fff3e6"


def tag(x, y, n):
    make.out.append(f'<circle cx="{x}" cy="{y}" r="17" fill="{NEW}"/>')
    text(x, y + 7, str(n), 20, "#fff", 700)


def new(x, y, w, h, title, lines, n, size=22):
    box(x, y, w, h, title, lines, NEW, OR, True, size)
    tag(x + 4, y + 4, n)


def svg() -> str:
    make.out.clear()
    text(60, 58, "바꿀 구조 제안 (검토용, 아직 만들지 않음)", 32, INK, 700, "start")
    text(60, 92, "파란색은 지금 동작하는 것, 주황색 점선은 아직 없어서 새로 만들 것 (2026-12-28 기준)", 19, SUB, 400, "start")

    box(600, 118, 400, 62, "고객 말 → 입력 보호", fill=ON, size=22)
    line("M800 180 V213")
    box(520, 218, 560, 92, "상위 에이전트", ["담당 · 사기 의심 · 긴급도 · 상담원 요청 판단"], fill=ON, size=26)
    new(80, 218, 330, 92, "용건 나누기", ["두 가지를 말하면 차례로 처리"], 4)
    line("M410 264 H515", NEW, True)
    line("M1080 264 H1350 V653", INK)
    text(1215, 252, "사람을 요청하면", 18, SUB)

    make.out.append(f'<path d="M800 310 V345 M230 345 H1100" fill="none" stroke="{INK}" stroke-width="3"/>')
    for i, (n, s) in enumerate((("사기", "언제든 먼저 · 답변만 함"), ("대출", "질문 · 업무"), ("카드", "질문 · 업무"), ("일반", "질문 · 업무"))):
        x = 230 + i * 290
        line(f"M{x} 345 V373")
        box(x - 130, 378, 260, 82, n + " 에이전트", [s], fill=ON, size=22)
        make.out.append(f'<path d="M{x} 460 V495" fill="none" stroke="{INK}" stroke-width="3"/>')
    make.out.append(f'<path d="M230 495 H1240" fill="none" stroke="{INK}" stroke-width="3"/>')
    for x, d, s in ((280, "M280 495 V583", "질문이면"), (880, "M880 495 V583", "업무면"), (1240, "M1240 495 V653", "막히면")):
        line(d)
        text(x + 14, 548, s, 20, INK, 700, "start")

    # 질문
    box(80, 588, 400, 92, "지식베이스로 답변", ["사실에 있는 내용만 말함"], fill=ON)
    line("M180 775 V685", BLUE)
    line("M385 775 V685", NEW, True)
    box(80, 780, 195, 118, "사기 · 대출", ["사기 지식베이스", "대출 은행 문서"], fill=ON, size=21)
    new(290, 780, 190, 118, "카드 · 일반", ["고른 은행의", "공식 문서"], 3, 21)
    make.out.append(f'<path d="M80 634 H50 V985" fill="none" stroke="{NEW}" stroke-width="3" stroke-dasharray="9 7"/>')
    line("M50 985 H75", NEW, True)
    new(80, 940, 400, 92, "사기 답변 검사", ["숫자·전화번호 확인 (대출은 이미 함)"], 2)

    # 업무
    box(680, 588, 400, 92, "은행 규칙표", ["전화로 되는지, 메뉴와 시간"], fill=ON)
    line("M680 634 H485", NEW, True)
    text(582, 618, "사기 신고 번호", 18, NEW, 700)
    tag(582, 662, 1)
    line("M880 680 V725")
    box(680, 730, 400, 82, "본인 확인", ["계좌번호·이름·생년월일 → 비밀번호 4자리"], fill=ON, size=22)
    line("M880 812 V857")
    box(680, 862, 400, 82, "업무 처리", ["조회 5가지(대출 포함) · 이체 한도 낮추기"], fill=ON, size=22)
    line("M880 944 V979", NEW, True)
    new(680, 984, 400, 82, "카드 조회 추가", ["이용한도 · 결제금액"], 5)

    # 사람
    box(1180, 658, 340, 144, "상담원 인계", ["연결 까닭 · 남은 질문", "본인 확인 여부 · 안내한 내용", "(번호 원문은 넣지 않음)"], fill=ON, size=22)
    line("M1350 802 V857", INK)
    box(1180, 862, 340, 82, "상담원 페이지", ["추천 답변을 보고 채팅으로 답장"], stroke=INK, fill=ON, size=22)
    line("M1350 944 V979", NEW, True)
    new(1180, 984, 340, 82, "상담원 로그인", ["권한이 있는 사람만 보기"], 6)
    line("M1080 771 H1130 V730 H1175", RED)
    text(1130, 802, "확인 실패", 17, RED, 700)

    text(80, 1125, "바꾸는 까닭 (번호는 추천 순서)", 22, INK, 700, "start")
    why = ("규칙표에 은행별 사기 신고 번호가 있지만 사기 에이전트는 아직 쓰지 않는다", "사기 답변은 근거만 표시하고, 숫자가 틀려도 막지 않는다", "카드·일반은 자료가 없어 질문에 답하지 못한다",
           "두 용건을 한 번에 말하면 한 담당만 정해진다", "카드는 안내만 하고, 가상 자료에 카드가 없다", "로그인이 없어 이 PC 밖으로 열 수 없다")
    for i, s in enumerate(why):
        x, y = 97 + (i // 3) * 745, 1163 + (i % 3) * 46
        tag(x, y, i + 1)
        text(x + 28, y + 7, s, 18, INK, 400, "start")
    return make.wrap(W, H)


if __name__ == "__main__":
    make.save(svg(), "구조도_변경안", W, H)
