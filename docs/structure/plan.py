"""본인 확인과 업무 처리를 붙였을 때의 구조도(제안, 아직 구현 전): docs/structure/구조도_제안.svg·png.
구현해서 동작하면 이 내용을 make.py(지금 동작하는 구조)로 옮기고 이 파일은 없앤다.

    .venv/Scripts/python.exe docs/structure/plan.py
"""
import make
from make import BLUE, INK, NEW, RED, SUB, box, line, text

W, H = 1600, 1400
NEWFILL, ON = "#fff3e6", "#e8effc"


def svg() -> str:
    make.out.clear()
    text(60, 58, "FinBridge 은행 상담 에이전트: 본인 확인과 업무 처리를 더한 구조 (제안)", 32, INK, 700, "start")
    text(60, 90, "주황색은 아직 만들지 않은 부분", 18, SUB, 400, "start")

    def zone(x, w, title, sub, color, fill):
        make.out.append(f'<rect x="{x}" y="215" width="{w}" height="955" rx="20" fill="{fill}" stroke="{color}" stroke-width="2" stroke-dasharray="4 6"/>')
        text(x + 24, 250, title, 22, color, 700, "start")
        text(x + 24, 277, sub, 17, SUB, 400, "start")

    zone(40, 890, "AI가 하는 일", "가린 말만 받음", BLUE, "#fafcff")
    zone(1010, 550, "은행 쪽 프로그램", "정해진 규칙으로 처리", NEW, "#fffcf8")

    box(690, 112, 220, 62, "고객", fill=ON)
    line("M690 143 H485 V295")
    text(470, 200, "말", 19, INK, 700, "end")
    line("M910 143 H1260 V365", NEW)
    text(1275, 200, "번호 (본인 확인용)", 19, NEW, 700, "start")

    # AI
    box(285, 300, 400, 78, "입력 보호", ["말 속에 섞인 번호를 가림"], fill=ON, size=23)
    line("M485 378 V407")
    box(185, 412, 600, 88, "상위 에이전트", ["담당 · 사기 의심 · 긴급도 · 상담원 요청 판단"], fill=ON)
    make.out.append(f'<path d="M485 500 V518 M167 518 H803" fill="none" stroke="{INK}" stroke-width="3"/>')
    for i, n in enumerate(("사기", "대출", "카드", "일반")):
        x = 167 + i * 212
        line(f"M{x} 518 V543")
        box(x - 97, 548, 194, 56, n, fill=ON, size=22)
        make.out.append(f'<path d="M{x} 604 V624" fill="none" stroke="{INK}" stroke-width="3"/>')
    make.out.append(f'<path d="M167 624 H803" fill="none" stroke="{INK}" stroke-width="3"/>')
    line("M200 624 V670")
    line("M485 624 V670")
    line("M770 624 V670", NEW)
    box(70, 675, 260, 92, "질문이면", ["지식베이스로 답변"], fill=ON, size=22)
    box(355, 675, 260, 92, "상담원이 필요하면", ["고객 요청 · 사기 피해 등"], fill=ON, size=22)
    box(640, 675, 260, 92, "조회·변경이면", ["업무 이름과 금액만 전달"], NEW, NEWFILL, size=22)
    box(640, 822, 260, 92, "고객에게 재확인", ["변경할 때만 묻기"], NEW, NEWFILL, size=22)
    box(640, 969, 260, 92, "결과 안내", ["정해진 문장에 결과를 채움"], NEW, NEWFILL, size=22)

    # 은행 쪽
    box(1050, 370, 420, 92, "번호 전용 입력창", ["챗봇은 별도 칸, 전화는 키패드"], NEW, NEWFILL)
    line("M1260 462 V670", NEW)
    text(1275, 572, "AI로 보내지 않고", 18, NEW, 700, "start")
    text(1275, 598, "기록에도 남기지 않음", 18, NEW, 700, "start")
    box(1050, 675, 420, 92, "본인 확인", ["은행 자료와 비교, AI에는 결과만 알림"], NEW, NEWFILL)
    line("M1260 767 V817", NEW)
    box(1050, 822, 420, 92, "규칙 검사", ["허용 업무 · 한도 범위 · 사기 의심 여부"], NEW, NEWFILL)
    line("M1260 914 V964", NEW)
    box(1050, 969, 420, 92, "업무 처리", ["조회: 입금자·거래내역 / 변경: 이체 한도"], NEW, NEWFILL)
    line("M1235 1061 V1090", NEW)
    line("M1285 1095 V1066", NEW)
    box(1050, 1095, 420, 58, "가상 은행 자료 (고객·계좌·거래)", stroke=NEW, size=21)

    # 두 영역 사이
    line("M900 721 H1045", NEW)
    line("M1050 852 H905", NEW)
    text(970, 842, "변경이면", 16, NEW, 700)
    line("M900 890 H1045", NEW)
    text(970, 912, "동의", 16, NEW, 700)
    line("M1050 1015 H905", NEW)

    # 상담원
    line("M485 767 V1200")
    make.out.append(f'<path d="M1470 721 H1520 M1470 868 H1520" fill="none" stroke="{RED}" stroke-width="3"/>')
    line("M1520 721 V1200", RED)
    text(1506, 1192, "확인 실패 · 범위 초과 · 사기 의심", 17, RED, 700, "end")
    box(80, 1205, 1440, 62, "상담원(사람) 연결", stroke=INK, fill=ON, size=23)
    box(80, 1285, 1440, 58, "대화 상태와 기록: 가린 대화 · 담당 · 본인 확인 여부 · 처리 결과 (번호 원문은 저장하지 않음)", stroke=INK, fill="#fff4d6", size=20)

    for x, c, f, s in ((80, BLUE, ON, "지금 있음 (지식베이스 답변은 사기만, 상담원 연결은 안내 말만)"), (690, NEW, NEWFILL, "새로 만들 부분")):
        make.out.append(f'<rect x="{x}" y="1362" width="34" height="20" rx="5" fill="{f}" stroke="{c}" stroke-width="2.5"/>')
        text(x + 44, 1379, s, 18, INK, 400, "start")
    return make.wrap(W, H)


if __name__ == "__main__":
    make.save(svg(), "구조도_제안", W, H)
