"""사기 지식베이스에 쓸 공식 페이지를 받아 본문 글자만 text/<id>.txt로 저장하고 index.json에 주소·받은 날·sha256을 남긴다.

    .venv/Scripts/python.exe docs/fraud_sources/fetch.py [id ...]     (id를 주면 그것만 다시 받음)
"""

import hashlib
import html
import json
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
P = "https://www.fss.or.kr/fss/main/contents.do?menuNo="
PAGES = {  # id: (기관, 내용, 주소)
    "fss_action": ("금융감독원", "보이스피싱 피해 시 대처방법", P + "200365"),
    "fss_contact": ("금융감독원", "피싱 피해 시 주요 연락처", P + "200366"),
    "fss_prevent": ("금융감독원", "보이스피싱 예방요령", P + "200364"),
    "fss_types": ("금융감독원", "주요 사기유형", P + "200565"),
    "fss_system": ("금융감독원", "보이스피싱 주요제도 안내", P + "200567"),
    "fss_delay": ("금융감독원", "지연인출제도", P + "200568"),
    "fss_services": ("금융감독원", "전자금융사기 예방서비스", P + "200569"),
    "fss_refund": ("금융감독원", "피해금 환급 신청 안내", P + "200571"),
    "fss_loanscam": ("금융감독원", "대출사기 피해예방 요령", P + "200911"),
    "fss_card": ("금융감독원", "신용카드가이드", P + "200499"),
    "fine_card": ("금융감독원", "카드 상황별 알아둘 사항(파인)", "https://fine.fss.or.kr/main/prc/cd/sub/cd015.jsp"),
    "fss_selfcomp": ("금융감독원", "비대면 금융사고 자율배상 안내 보도자료", "https://www.fss.or.kr/fss/bbs/B0000188/view.do?nttId=136620&menuNo=200218"),
    "c1394_home": ("경찰청 통합대응단", "통합신고 1394 첫 화면", "https://www.counterscam112.go.kr/"),
    "c1394_guide": ("경찰청 통합대응단", "통합신고 안내", "https://www.counterscam112.go.kr/report/reportGuide.do?type=itg"),
    "c1394_faq": ("경찰청 통합대응단", "신고 자주 묻는 질문", "https://www.counterscam112.go.kr/bbs006/board/boardList.do"),
    "c1394_c10": ("경찰청 통합대응단", "안내 페이지 10", "https://www.counterscam112.go.kr/board/CONTENT_000000000010.do"),
    "c1394_c15": ("경찰청 통합대응단", "안내 페이지 15", "https://www.counterscam112.go.kr/board/CONTENT_000000000015.do"),
    "kr_1394": ("정책브리핑", "통합대응단 신고번호 1394", "https://www.korea.kr/news/policyNewsView.do?newsId=148959173"),
    "fsc_1394": ("금융위원회", "보이스피싱 피해 감소 보도자료(1394)", "https://www.fsc.go.kr/no010101/86332"),
    "kr_selfstop": ("금융위원회", "본인계좌 일괄지급정지, 대면편취 피해구제", "https://www.korea.kr/multi/visualNewsView.do?newsId=148922924"),
    "kr_action2023": ("금융위원회", "보이스피싱 대처", "https://www.korea.kr/news/policyNewsView.do?newsId=148917729"),
    "kr_blackmail": ("금융위원회", "통장협박 피해구제 개정안", "https://www.korea.kr/briefing/pressReleaseView.do?newsId=156613729"),
    "kr_simplepay": ("금융위원회", "간편송금 악용 지급정지", "https://www.korea.kr/news/policyNewsView.do?newsId=148932788"),
    "fsc_blackmail": ("금융위원회", "통장협박·간편송금 보도자료", "https://www.fsc.go.kr/no010101/81640"),
    "fsc_block_loan": ("금융위원회", "여신거래 안심차단", "https://www.korea.kr/news/policyNewsView.do?newsId=148932996"),
    "fsc_block_acct": ("금융위원회", "비대면 계좌개설 안심차단 보도자료", "https://www.fsc.go.kr/no010101/84123"),
    "fsc_block_open": ("금융위원회", "오픈뱅킹 안심차단 보도자료", "https://www.fsc.go.kr/no010101/85644"),
    "fsc_block_qna": ("금융위원회", "오픈뱅킹 안심차단 문답", "https://www.fsc.go.kr/po020201/85645"),
    "kr_block_open": ("정책브리핑", "오픈뱅킹 안심차단 도입", "https://www.korea.kr/news/policyNewsView.do?newsId=148954752"),
    "fsc_87882": ("금융위원회", "안심차단 관련 보도자료(2026)", "https://www.fsc.go.kr/no010101/87882"),
    "fsc_86238": ("금융위원회", "통신사기피해환급법 개정(2026)", "https://www.fsc.go.kr/edu/news/86238"),
    "fsc_pd": ("금융위원회", "개인정보노출자 사고예방시스템 카드뉴스", "https://www.fsc.go.kr/edu/cardnews?cnId=1527"),
    "kisa_smishing": ("KISA 보호나라", "스미싱 대응 요령", "https://www.boho.or.kr/kr/bbs/view.do?bbsId=B0000127&nttId=71544&menuNo=205021"),
    "kisa_smishing2": ("KISA 보호나라", "지인 사칭 스미싱 주의 권고", "https://www.boho.or.kr/kr/bbs/view.do?bbsId=B0000133&nttId=71676&menuNo=205020"),
    "kisa_check": ("KISA 보호나라", "스미싱 확인서비스", "https://www.boho.or.kr/kr/subPage.do?menuNo=205116"),
    "kr_usim": ("정책브리핑", "악성앱 설치 시 대처", "https://www.korea.kr/news/policyNewsView.do?newsId=148943506"),
    "kr_card": ("정책브리핑", "카드 부정사용 대처", "https://www.korea.kr/news/policyNewsView.do?newsId=148932317"),
    "kr_cardlost": ("정책브리핑", "분실 카드 부정사용 책임", "https://www.korea.kr/multi/visualNewsView.do?newsId=148900595"),
    "crefia_lost": ("여신금융협회", "카드 분실일괄신고서비스", "https://customer.crefia.or.kr/common/forward.xx?url=/customer/guard/guardCreditcardLoss"),
    "kdic_target": ("예금보험공사", "착오송금 반환지원 첫 화면", "https://fins.kdic.or.kr/"),
    "kdic_proc": ("예금보험공사", "착오송금 반환지원 절차", "https://fins.kdic.or.kr/ir/aplygudn/MtrsGvbkSprtProc/selectScrn.do"),
    "kdic_rule": ("예금보험공사", "착오송금 관련 법령·규정", "https://fins.kdic.or.kr/ir/aplygudn/MtrsRelLawoRgul/selectScrn.do"),
    "kdic_qual": ("예금보험공사", "착오송금 신청자격 확인", "https://fins.kdic.or.kr/ir/msdrpr/selectAplyQlfcIdntyRslt.do"),
    "kfb_report": ("은행연합회", "보이스피싱 피해신고", "https://portal.kfb.or.kr/voice/vphishing_report.php"),
    "kfb_system": ("은행연합회", "보이스피싱 예방 제도", "https://portal.kfb.or.kr/voice/vphishing_system2.php"),
    "kfb_respond": ("은행연합회", "보이스피싱 대응요령", "https://portal.kfb.or.kr/voice/vphishing_correspond.php"),
    "kfb_privacy": ("은행연합회", "개인정보노출자 사고예방", "https://portal.kfb.or.kr/voice/privacysys.php"),
    "kfb_effort": ("은행연합회", "은행권 보이스피싱 대응노력", "https://portal.kfb.or.kr/voice/vphishing_responding.php"),
    "c1394_prevent": ("경찰청 통합대응단", "보이스피싱 피해 예방법", "https://www.counterscam112.go.kr/bbs006/board/boardDetail.do?pstSn=33"),
    "c1394_smishing": ("경찰청 통합대응단", "스미싱 피해 예방법", "https://www.counterscam112.go.kr/bbs006/board/boardDetail.do?pstSn=34"),
    "credit4u": ("한국신용정보원", "본인신용정보 열람서비스 첫 화면", "https://www.credit4u.or.kr:2443/"),
    "kr_mule": ("정책브리핑", "모르는 돈이 들어왔을 때(사기이용계좌 예방법)", "https://www.korea.kr/news/policyNewsView.do?newsId=148906430"),
    "ecrm": ("경찰청", "사이버범죄 신고시스템", "https://ecrm.police.go.kr/minwon/main"),
}

FILES = {  # id: (기관, 내용, 첨부가 있는 게시글 주소, files/ 안의 PDF). 글자는 pdftotext -layout으로 text/<id>.txt에 뽑아 둔다
    "pdf_selfcomp": ("금융감독원", "은행권 자율배상 제도 안내(2024-06-19)", PAGES["fss_selfcomp"][2],
                     "금감원_은행권_자율배상_안내_20240619.pdf"),
    "pdf_cardstop": ("여신금융협회", "신용카드 분실·보이스피싱 일괄 신고서비스(2026-12-17)",
                     "https://www.crefia.or.kr/portal/board/boardDataDetail.do?boardid=bbs004&dataid=161965",
                     "여신금융협회_분실_보이스피싱_일괄신고_20261217.pdf"),
}


def body(raw: bytes, ctype: str) -> str:
    m = re.search(r"charset=([\w-]+)", ctype) or re.search(r"charset=[\"']?([\w-]+)", raw[:3000].decode("ascii", "ignore"))
    enc = (m.group(1) if m else "utf-8").lower()
    t = raw.decode("cp949" if enc in ("euc-kr", "ks_c_5601-1987") else enc, "replace")
    t = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1>|<!--.*?-->", " ", t)
    t = re.sub(r"(?i)<img[^>]*\balt=[\"']([^\"']{15,})[\"'][^>]*>", r"\n[그림 설명] \1\n", t)
    t = re.sub(r"(?i)</?(p|div|li|tr|br|h\d|dt|dd|td|th|table|ul|section)\b[^>]*>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    lines = [x for x in (re.sub(r"\s+", " ", s).strip() for s in t.split("\n")) if x]
    return "\n".join(dict.fromkeys(lines))  # 카드뉴스는 같은 줄이 그림 수만큼 되풀이된다


def main() -> None:
    (HERE / "text").mkdir(exist_ok=True)
    ix = HERE / "index.json"
    index = {r["id"]: r for r in json.loads(ix.read_text(encoding="utf-8"))} if ix.exists() else {}
    for k in sys.argv[1:] or PAGES:
        org, what, url = PAGES[k]
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "ko"})
            with urllib.request.urlopen(req, timeout=30) as r:
                text = body(r.read(), r.headers.get("Content-Type", ""))
        except Exception as e:  # 한 곳이 막혀도 나머지는 받는다
            print(f"{k:16s} 실패 {type(e).__name__}: {str(e)[:80]}")
            continue
        (HERE / "text" / f"{k}.txt").write_text(text, encoding="utf-8")
        index[k] = {"id": k, "기관": org, "내용": what, "주소": url, "받은 날": str(date.today()),
                    "글자 수": len(text), "sha256": hashlib.sha256(text.encode()).hexdigest()}
        print(f"{k:16s} {len(text):7d}자")
    for k, (org, what, url, name) in FILES.items():
        f = HERE / "files" / name
        index[k] = {"id": k, "기관": org, "내용": what, "주소": url, "받은 날": str(date.fromtimestamp(f.stat().st_mtime)),
                    "파일": f"files/{name}", "sha256": hashlib.sha256(f.read_bytes()).hexdigest()}
    ix.write_text(json.dumps([index[k] for k in [*PAGES, *FILES] if k in index], ensure_ascii=False, indent=1), encoding="utf-8")
    sys.path.insert(0, str(HERE.parents[1] / "rebuild" / "core"))
    import docs   # 받은 것을 DB에 넣는다
    print("DB: 문서 %d건" % docs.sync("사기")[0])


if __name__ == "__main__":
    main()
