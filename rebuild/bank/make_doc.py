"""은행별 전화상담 업무표(rebuild/kb/banks.yaml)를 docs/bank_phone_tasks.md로 만든다. 문서를 직접 고치지 말고 yaml을 고친다."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CATS = ("일반", "카드", "대출", "사기")
MARK = {"전화": "전화로 됨", "방문·앱": "영업점·앱", "확인 못 함": "확인 못 함"}


def build() -> str:
    d = yaml.safe_load((ROOT / "rebuild" / "kb" / "banks.yaml").read_text(encoding="utf-8"))
    tasks = yaml.safe_load((ROOT / "rebuild" / "kb" / "tasks.yaml").read_text(encoding="utf-8"))["tasks"]
    open_left = any(c["how"] == "확인 못 함" for b in d["banks"].values() for c in b["cases"])
    out = ["# 은행별 전화상담 업무 정리", "",
           f"{d['checked']}에 각 은행의 공식 페이지를 직접 읽고 정리했다. 출처가 '사용자 확인'인 칸은 공식 페이지에 없어 사용자가 알려 준 내용이다. 일반·카드·대출·사기로 나눴고, 여러 카테고리에 걸치는 업무는 해당하는 곳마다 적었다. 카테고리를 나눈 것은 Claude의 판단이다.", "",
           "- **전화로 됨**: 고객센터 전화(ARS나 상담원)로 처리할 수 있다. ARS 메뉴는 누르는 번호다.",
           "- **영업점·앱**: 영업점이나 앱에서 하라고 안내한다.",
           *["- **확인 못 함**: 공식 안내에서 찾지 못했다. **안 된다는 뜻이 아니다.** 챗봇은 이런 업무를 상담원에게 넘긴다. 물어볼 곳과 질문은 맨 아래 '직접 확인할 곳'에 있다."] * open_left,
           "- 기업은행은 전화 업무 안내를 찾지 못해 넣지 않았다. 번호와 시간은 은행이 바꿀 수 있다.",
           "- 이 문서는 `rebuild/kb/banks.yaml`로 만든다(`rebuild/bank/make_doc.py`). 챗봇도 같은 파일을 읽는다.", "",
           "## 한눈에 비교", "", "| 업무 | " + " | ".join(b["name"] for b in d["banks"].values()) + " |", "| --- |" + " --- |" * len(d["banks"])]
    for key, t in tasks.items():
        row = [next((MARK[c["how"]] for c in b["cases"] if key in c.get("tasks", ())), MARK["확인 못 함"]) for b in d["banks"].values()]
        out.append(f"| {t['name']}{' (챗봇이 직접 처리)' if t.get('ready') else ''} | " + " | ".join(row) + " |")
    out += ["", "챗봇이 직접 처리하는 업무도 그 은행에서 '전화로 됨'일 때만 처리한다. 지금은 가상 데이터에서만 동작한다."]
    for b in d["banks"].values():
        out += ["", f"## {b['name']}", "", f"대표번호 {b['tel']}" + (f" · 상담원 {b['agent']}" if b.get("agent") else "")]
        if b.get("note"):
            out += ["", f"> {b['note']}"]
        for cat in CATS:
            out += ["", f"### {b['name']} · {cat}", "", "| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |", "| --- | --- | --- | --- | --- | --- |"]
            for c in b["cases"]:
                if cat in c["cats"]:
                    src = b["sources"].get(c.get("src"))
                    note = " ".join(x for x in (c.get("guide"), c.get("note")) if x)
                    out.append(f"| {c['case']} | {MARK[c['how']]} | {c.get('path') or '–'} | {c.get('hours') or '–'} | {note or '–'} | {('[' + src['name'] + '](' + src['url'] + ')' if src.get('url') else src['name']) if src else '–'} |")
    out += ["", "## 모든 은행에 공통", "",
            "- 사기 피해를 입었으면 입금한 은행이나 송금한 은행 고객센터에 바로 전화해 피해신고와 지급정지를 신청한다. 경찰 112, 금융감독원 1332로도 신고·상담할 수 있다([국민카드 안내](https://m.kbcard.com/SVC/DVIEW/MSFM0002)).",
            "- 신한은행과 농협은행 대표번호는 [은행연합회 콜센터 목록](https://portal.kfb.or.kr/consumer/callcenter.php)에서 확인했다.",
            "", "## 직접 확인할 곳", ""]
    for title, pick in (("### 아직 확인 못 한 업무", True), ("### 답은 찾았지만 한 번 더 확인할 업무", False)):
        if pick and not open_left:
            continue
        out += [title, "", "| 은행·전화번호 | 업무 | 찾아본 결과 | 이렇게 물어보기 |", "| --- | --- | --- | --- |"]
        for b in d["banks"].values():
            out += [f"| {b['name']} {b['tel']} | {c['case']} | {c['look']} | {c['ask']} |" for c in b["cases"] if c.get("ask") and (c["how"] == "확인 못 함") == pick]
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    (ROOT / "docs" / "bank_phone_tasks.md").write_text(build(), encoding="utf-8", newline="\n")
