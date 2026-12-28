"""답에 나온 숫자가 근거 문서의 같은 항목 값인지 확인한다. 모델을 부르지 않는 규칙이다.

1. 값과 단위: '3년'의 3이 근거에 '3%'로만 있으면 틀린 것으로 본다. '1억 2천만 원'과 '120백만원'처럼 적는 법만 다른 금액은 같게 본다.
2. 짝: 답이 '가계'라고 했는데 근거에서는 그 값이 '기업' 칸에만 있으면 틀린 것으로 본다. 표는 같은 행의 이름과 같은 열의 제목까지 본다.
두 검사로 못 잡는 뜻의 차이는 app/doc_answer.py가 판단 모델(Decision 2)에 한 번 더 묻는다.
"""
import re

UNIT = {"억": 10**8, "만": 10**4, "천": 1000, "백": 100, "십": 10}
MONEY = re.compile(r"(?:\d[\d,]*(?:\.\d+)?\s*(?:[천백십](?=[\s\d천백십만]*만)|억|만|천|백)\s*(?:만\s*)?)+원?|\d[\d,]*\s*원")
KINDS = [("전화", r"(\d{2,4}-\d{3,4}(?:-\d{4})?)"), ("돈", None), ("%", r"(\d[\d,]*(?:\.\d+)?)\s*(?:%|％|퍼센트)"),
         ("개월", r"(\d+)\s*(?:개월|달)"), ("일", r"(\d+)\s*(?:영업일|일)(?!\s*\d*\s*[%회])"), ("년", r"(\d+)\s*(?:년|개년)"), ("월", r"(\d+)\s*월"),
         ("회", r"(\d+)\s*(?:회|번|차)"), ("세", r"(?:만\s*)?(\d+)\s*세"), ("시", r"(\d+)\s*(?:시간|시)"), ("점", r"(\d+)\s*점"), ("", r"(\d[\d,]*(?:\.\d+)?)")]
# 서로 바꾸면 틀리는 말. 앞에 둔 말을 먼저 찾는다('수도권 이외'가 '수도권'보다 먼저)
GROUPS = [
    [("기업", r"기업|법인"), ("가계", r"가계|개인대출")],
    [("고정", r"고정"), ("변동", r"변동")],
    [("최저", r"최저|최소"), ("최고", r"최고|최대")],
    [("수도권 이외", r"수도권\s*(?:이외|외|을 제외)|비수도권|지방"), ("수도권", r"수도권")],
    [("현금서비스", r"현금서비스|단기카드대출"), ("카드론", r"카드론|장기카드대출"), ("할부", r"할부"), ("리볼빙", r"리볼빙|이월약정")],
    [("신용", r"신용대출|신용\s*\||신용\s*$|신용(?=\s*(?:고정|변동|및|은|는|이|:|\())"), ("보증서", r"보증서"), ("담보", r"부동산|주택담보|동산")],
    [("신혼", r"신혼"), ("청년", r"청년"), ("다자녀", r"다자녀|2자녀"), ("일반", r"일반\s*가구")],
    [("이전", r"이전 (?:취급|약정|대출)"), ("이후", r"이후 (?:취급|약정|대출)")],
]
UP, DOWN = r"\s*(?:이상|초과)", r"\s*(?:이하|미만|이내|까지)"


def _money(s: str) -> int:
    total = part = 0.0
    for n, u in re.findall(r"(\d[\d,]*(?:\.\d+)?)?\s*([억만천백십])", s):
        v = float(n.replace(",", "")) if n else 0
        if u in "천백십":
            part += (v or 1) * UNIT[u]
        else:
            total += (part + v) * UNIT[u]
            part = 0.0
    if not re.search(r"[억만천백십]", s):
        return int(re.sub(r"\D", "", s))
    return round(total + part)


DATE = re.compile(r"(?<![\d.])((?:20)?\d\d)\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})(?![\d%])")


def values(text: str) -> list[tuple[str, object, int, int]]:
    """(종류, 값, 시작, 끝). 한 숫자는 한 번만 센다."""
    out, used = [], [False] * (len(text) + 1)
    for m in DATE.finditer(text):   # 2024.1.30 = 2024년 1월 30일
        if int(m[2]) <= 12 and int(m[3]) <= 31:
            used[m.start():m.end()] = [True] * (m.end() - m.start())
            out += [(k, float(m[i]) + (2000 if k == "년" and len(m[i]) == 2 else 0), m.start(i), m.end(i)) for k, i in (("년", 1), ("월", 2), ("일", 3))]
    for m in re.finditer(r"(?<!\d)(20\d\d)([01]\d)([0-3]\d)(?=\s*기준)", text):   # 20261222 기준
        used[m.start():m.end()] = [True] * (m.end() - m.start())
        out += [(k, float(m[i]), m.start(i), m.end(i)) for k, i in (("년", 1), ("월", 2), ("일", 3))]
    for m in re.finditer(r"(?<!\d)(20\d\d)\.\s?(\d{1,2})(?=월)", text):   # 2026.9월
        if not any(used[m.start():m.end()]):
            used[m.start():m.end() + 1] = [True] * (m.end() + 1 - m.start())
            out += [("년", float(m[1]), m.start(1), m.end(1)), ("월", float(m[2]), m.start(2), m.end(2))]
    for kind, pat in KINDS:
        for m in (MONEY if pat is None else re.compile(pat)).finditer(text):
            if any(used[m.start():m.end()]):
                continue
            v = _money(m[0]) if pat is None else m[1] if kind == "전화" else float(m[1].replace(",", ""))
            used[m.start():m.end()] = [True] * (m.end() - m.start())
            out.append((kind, v, m.start(), m.end()))
    return sorted(out, key=lambda x: x[2])


def _label(group, text: str) -> str | None:
    """글에서 가장 뒤에 나온 말(숫자에 가장 가까운 말)."""
    best, at = None, -1
    for name, pat in group:
        for m in re.finditer(pat, text):
            if m.end() > at and not (name == "수도권" and best == "수도권 이외" and m.start() >= at - 8):
                best, at = name, m.end()
    return best


def _labels(group, text: str) -> set[str]:
    """글에 나온 말 모두."""
    rest, found = text, set()
    for name, pat in group:
        if re.search(pat, rest):
            found.add(name)
            rest = re.sub(pat, " ", rest) if name == "수도권 이외" else rest
    return found


def plain(text: str) -> str:
    """표의 숫자 칸마다 열 제목을 붙여 줄글처럼 푼다: '신용 | 0.46%' → '신용 | 가계 고정 0.46%'."""
    out, head = [], []
    for line in text.split("\n"):
        cells = line.split(" | ")
        if len(cells) < 2:
            head = []
        elif head and len(cells) != len(head[-1]):
            head = [cells]
        elif not head or not re.search(r"\d", " ".join(cells[1:])):
            head.append(cells)
        else:
            tops = [" ".join(dict.fromkeys(h[i] for h in head if not re.search(r"\d", h[i]))) for i in range(len(cells))]
            line = " | ".join([cells[0], *[f"{t} {c}".strip() for t, c in zip(tops[1:], cells[1:])]])
        out.append(line)
    return "\n".join(out)


def _places(kind: str, value, text: str) -> list[tuple[str, str]]:
    """근거에서 그 값이 나온 자리마다 (값 앞의 설명, 값 바로 뒤). 표는 행 이름과 열 제목을 앞에 붙인다."""
    lines, out = text.split("\n"), []
    for i, line in enumerate(lines):
        for k, v, a, b in values(line):
            if v != value or not (k == kind or not k or not kind):
                continue
            if kind and not k and not line[:a].strip() and line[b:b + 1] in (".", ")"):   # '3. 2025년…'의 3은 목록 번호다
                continue
            before = line[:a]
            above = []
            if " | " in line:
                col = before.count(" | ")
                cells = line.split(" | ")
                j = i - 1
                while j >= 0 and " | " in lines[j]:
                    head = lines[j].split(" | ")
                    if len(head) == len(cells) and not re.search(r"\d", head[col]):
                        above.insert(0, head[col])
                    j -= 1
                before = cells[0] + " | " + (cells[col][:max(0, a - len(" | ".join(cells[:col])) - 3)] if col else line[:a])
                above += [x for x in lines[max(0, j - 1):j + 1]]
            else:
                above += lines[max(0, i - 2):i]
            out.append((" ".join(above) + " ¶ " + before, line[b:b + 12]))
    return out


def problems(sentence: str, evidence: str, asked: str = "") -> list[str]:
    """틀린 것으로 보이는 숫자와 까닭. 비어 있으면 통과. asked: 고객이 말한 숫자는 근거에 없어도 된다."""
    out, own = [], {(k, v) for k, v, _, _ in values(asked)}
    for kind, value, a, b in values(sentence):
        if (kind, value) in own:
            continue
        shown = sentence[a:b].strip()
        places = _places(kind, value, evidence)
        if not places:
            out.append(f"{shown}: 근거에 없음")
            continue
        for g in GROUPS:
            said = _label(g, sentence[:a])
            if not said or "각각" in sentence[:a] and len(_labels(g, sentence[:a])) > 1:   # '고정과 변동은 각각 0.46%, 0.27%'는 뜻 확인에 맡긴다
                continue
            seen = [_labels(g, before.rsplit("¶", 1)[1]) or _labels(g, before) for before, _ in places]
            if all(x and said not in x for x in seen):
                out.append(f"{shown}: 답은 '{said}', 근거는 '{'·'.join(sorted(set().union(*seen)))}'")
                break
        else:
            for mine, other in ((UP, DOWN), (DOWN, UP)):
                if re.match(mine, sentence[b:]) and all(re.match(other, after) for _, after in places):
                    out.append(f"{shown}: 이상·이하가 근거와 반대")
    return out
