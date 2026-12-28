"""고유식별정보·개인(신용)정보 탐지와 마스킹. (보안 안내서 점검항목 ⑦)

LLM 호출, 로그, 저장보다 앞에서 실행한다. AI를 쓰지 않고 정해 둔 규칙으로만 가린다.
1. 모양이 분명한 것(전화번호, 주민번호, 이메일 …)을 종류별로 가린다.
2. 남은 숫자는 거꾸로 본다. 금액·날짜·대표번호로 확인된 것만 남기고, 이어서 말한 숫자가 6자리 이상이면 모두 가린다.
   모르는 모양의 번호도 여기서 걸린다. 그래서 새로운 모양이 나와도 새지 않고, 대신 뜻 모를 긴 숫자가 가려질 수 있다.
3. 이름과 주소는 글자만으로 확실히 알 수 없다. 이름은 성씨로 시작하는 말이 이름 자리에 있을 때 가리고,
   은행 문서에 나오는 보통 낱말(not_names.txt)은 뺀다. 틀이 없는 이름은 놓칠 수 있다.
"""

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

# 보이지 않는 문자, 그림 숫자(1️⃣)에 붙는 문자
ZERO_WIDTH_RE = re.compile("[\u200b-\u200f\u2060-\u2064\ufeff\u00ad\u180e\ufe0e\ufe0f\u20e3]")
HYPHEN_RE = re.compile("[\u2010-\u2015\u2212\u2500\u30fc]")


def normalize(text: str) -> str:
    """전각 숫자, 보이지 않는 문자, 변형 하이픈으로 필터를 피하는 입력을 되돌린다."""
    text = ZERO_WIDTH_RE.sub("", unicodedata.normalize("NFKC", text))
    return HYPHEN_RE.sub("-", text)


# 한글은 \\w라서 \\b가 "번호는010..."을 못 잡는다. 숫자 기준으로 경계를 본다.
_B, _E = r"(?<![\d-])", r"(?![\d-])"
_KO_DIGIT = "공영일이삼사오육륙칠팔구"

# 숫자 사이에 넣는 것: 빈칸·점·하이픈(3개까지), "010에 1234에 5678"의 '에'
_S = r"(?:\s*에\s*|[-. )/]{0,3})"
_S1 = r"(?:\s*에\s*|[-. /]{1,3})"
_Z = r"\s?"   # 한 글자씩 띄어 말한 숫자
# 돈·기간·횟수로 이어지면 개인정보가 아니다
_UNIT = r"(?!\s*(?:원|달러|엔|유로|만|천|백|억|년|개월|월|일|번|회|퍼센트|프로|%|시|분|자리))"
# "비밀번호는", "생년월일이" 뒤에 붙는 말
_AFTER = r"(?:\s*(?:앞|뒤|네|여섯|\d)?\s*자리)?\s*(?:는|은|이|가|를|을|:)?\s*(?:제가|지금)?\s*"
_NATIVE = r"(?:하나(?!\s*(?:은행|카드|증권|원큐|금융|생명|머니))|둘|셋|넷|다섯|여섯|일곱|여덟|아홉)"
_SECRET = r"(?:비밀\s*번호|비번|핀\s*번호|패스워드|암호)"
_MARKED = r"\[비밀번호\]"
_MAIL = r"(?:네이버|지메일|구글|다음|한메일|카카오|네이트|핫메일|아웃룩|(?i:naver|gmail|google|daum|hanmail|kakao|nate|hotmail|outlook|yahoo|icloud))"
_CITY = r"(?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주|충청[남북]도|전라[남북]도|경상[남북]도)(?:특별시|광역시|특별자치시|특별자치도|시|도)?"
_ROAD = r"(?!앞으로|대로|따로|바로|그대로|별도로|새로|서로|실제로)[가-힣]{1,8}\d{0,2}(?:로|길)"

# 순서가 중요하다. 구체적인 패턴부터 지운다. (?P<v>…)가 있으면 그 부분만 가린다.
PATTERNS: list[tuple[str, re.Pattern]] = [
    ("이메일", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")),
    ("이메일", re.compile(r"[A-Za-z0-9._%+-]+\s*골뱅이\s*[A-Za-z0-9가-힣]+(?:\s*(?:닷|쩜|점|\.)\s*(?:[A-Za-z]+|컴|넷|케이알|씨오))*")),
    ("이메일", re.compile(rf"(?:(?:[A-Za-z0-9._%+-]+\s)?[A-Za-z0-9._%+-]+|(?:[A-Za-z0-9]\s){{2,}}|[가-힣]{{2,}})\s*(?:@|골뱅이|앳|(?i:\bat\b))\s*{_MAIL}(?:\s*(?:닷|쩜|점|\.|(?i:dot))\s*(?:[A-Za-z]+|컴|넷|케이알|씨오))*")),
    ("아이디", re.compile(r"(?:아이디|(?<![A-Za-z])(?i:id)|카톡|카카오톡)\s*(?:는|은|가|이|:)\s*(?P<v>[A-Za-z][A-Za-z0-9._-]{2,})")),
    ("아이디", re.compile(r"(?:아이디|(?<![A-Za-z])(?i:id))\s*(?P<v>(?=[A-Za-z_.-]*\d)[A-Za-z][A-Za-z0-9._-]{2,})")),
    ("비밀번호", re.compile(rf"{_SECRET}\s*(?:는|은|가|이|를|을|:)\s*(?P<v>(?=[!-~]*[A-Za-z!@#$%^&*])[A-Za-z0-9!@#$%^&*_+=?-]{{4,}})")),
    ("비밀번호", re.compile(rf"{_SECRET}\s*(?P<v>(?=[!-~]*[A-Za-z])(?=[!-~]*\d)[A-Za-z0-9!@#$%^&*_+=?-]{{4,}})")),
    ("비밀번호", re.compile(rf"{_SECRET}\s*(?:앞|뒤|끝|뒷)\s*(?:두|세|\d)?\s*자리(?:는|가|이|은)?\s*(?P<v>\d{{1,4}}|[{_KO_DIGIT}]{{2,4}})(?!\d|\s*(?:자리|개|번))")),
    ("비밀번호", re.compile(rf"{_SECRET}{_AFTER}(?P<v>{_NATIVE}(?:[\s,-]*{_NATIVE}){{2,7}})")),
    ("비밀번호", re.compile(rf"(?<![\d-])(?P<v>\d{{4,8}})(?:이|가)?\s*(?:제|내|저의)?\s*{_SECRET}(?=\s*(?:예요|이에요|입니다|이야|야|인데|맞))")),
    ("비밀번호", re.compile(rf"(?:비밀\s*번호|비번|핀\s*번호|인증\s*번호|보안\s*(?:코드|번호)|(?i:pin|otp|cvc|cvv)(?:\s*번호)?){_AFTER}(?P<v>\d(?:[\s-]?\d){{2,7}}(?!\d){_UNIT}|[{_KO_DIGIT}](?:[\s,-]?[{_KO_DIGIT}]){{2,7}}(?![{_KO_DIGIT}]){_UNIT})")),
    # 말이 조금 끼어든 비밀번호: '비밀번호 그거 1234인데', '인증번호 문자로 482913 왔는데'
    ("비밀번호", re.compile(rf"(?:{_SECRET}|인증\s*번호|보안\s*카드|(?<![가-힣])핀|(?<![A-Za-z])(?i:pin|otp))(?:[^\d\n]|\d{{1,2}}번){{0,18}}?(?P<v>(?!1[568]\d\d[-\s]?\d{{4}}|(?:19|20)\d\d[-./]\d)\d{{4,8}})(?![\d,]|\.\d){_UNIT}")),
    ("비밀번호", re.compile(rf"(?<={_MARKED})(?:[^\d\n]{{1,8}})(?P<v>\d{{4,8}})(?=으?로\s*(?:바꿨|바꾸|바꿔|변경|했|설정|해))")),
    # 검증번호(체크섬)는 쓰지 않는다. 2020년 10월 이후 발급된 번호에는 맞지 않아 놓치게 된다.
    # 뒷자리 첫 숫자는 외국인등록번호(5~8)까지 포함한다.
    ("주민번호", re.compile(_B + rf"\d{_Z}\d{_Z}(?:0{_Z}[1-9]|1{_Z}[0-2]){_Z}(?:0{_Z}[1-9]|[12]{_Z}\d|3{_Z}[01])[\s.\-/]{{0,3}}[1-8](?:{_Z}\d){{6}}" + _E)),
    ("생년월일", re.compile(rf"(?:생년월일|생일|주민(?:등록)?\s*번호){_AFTER}(?P<v>(?:19|20)?\d{{2}}(?:\s?[-./년]\s?)?\d{{1,2}}(?:\s?[-./월]\s?)?\d{{1,2}}(?!\d)일?)")),
    ("생년월일", re.compile(_B + r"(?:19|20)?\d{2}\s?년\s?\d{1,2}\s?월\s?\d{1,2}\s?일\s?생")),
    ("생년월일", re.compile(r"(?<!\d)(?:19\d\d|200\d)\s?년\s?\d{1,2}\s?월\s?\d{1,2}\s?일")),
    ("생년월일", re.compile(r"(?:천구백\s?)?[사오육칠팔구]십[일이삼사오육칠팔구]?\s?년\s?[일이삼사오육유칠팔구십시]{1,2}\s?월\s?[일이삼사오육칠팔구십]{1,3}\s?일")),
    ("생년월일", re.compile(r"생일(?:은|이|날은?)?\s*(?P<v>\d{1,2}\s?월\s?\d{1,2}\s?일)")),
    ("생년월일", re.compile(r"[일이삼사오육칠팔구십천백영공]{1,7}\s?년\s?[일이삼사오육유칠팔구십시]{1,2}\s?월\s?[일이삼사오육칠팔구십]{1,3}\s?일\s?생")),
    ("운전면허", re.compile(_B + r"\d{2}-\d{2}-\d{6}-\d{2}" + _E)),
    ("카드번호", re.compile(_B + rf"\d{{4}}(?:{_S1}\d{{4}}){{3}}" + _E)),
    ("카드번호", re.compile(_B + r"\d{15,16}" + _E)),
    # 국가번호를 붙인 번호: +82 10-1234-5678, 82-10-…, +82(0)10-…, +82-2-123-4567
    ("전화번호", re.compile(r"(?<![\d-])(?:\+\s?|00[\s-]?)?82[-. )]{0,3}(?:\(0\)|0)?[-. ]{0,2}1[016-9]" + rf"{_S}\d{{3,4}}{_S}\d{{4}}" + _E)),
    ("전화번호", re.compile(r"(?<![\d-])\+\s?82[-. )]{0,3}(?:\(0\)|0)?[-. ]{0,2}(?:2|[3-6]\d|70)[-. )]{0,2}\d{3,4}[-. ]{0,2}\d{4}" + _E)),
    # 숫자를 단위로 읽은 번호: 공일공 천이백삼십사 오천육백칠십팔
    ("전화번호", re.compile(rf"(?:공일공|영일영|010)(?:[\s,.-]|에(?=\s))*(?=[{_KO_DIGIT}천백십\s]*[천백십])[{_KO_DIGIT}천백십](?:(?:\s|에\s)?[{_KO_DIGIT}천백십]){{5,}}")),
    ("전화번호", re.compile(_B + rf"01[016-9]{_S}\d{{3,4}}{_S}\d{{4}}" + _E)),
    ("전화번호", re.compile(_B + r"0(?:2|[3-6]\d|70)[-. )]\s?\d{3,4}[-. ]\d{4}" + _E)),
    # 카드 번호의 일부만 말한 경우. 대표번호(15·16·18로 시작)는 가리지 않는다
    ("카드번호", re.compile(rf"카드\s*번호{_AFTER}(?P<v>(?!1[568]\d\d[- ])\d{{4}}(?:{_S}\d{{4}}){{1,2}})(?!\d)" + _UNIT)),
    ("여권번호", re.compile(r"(?<![A-Za-z0-9])[MSRODGmsrodg][\s-]?(?:\d{4}[\s-]?\d{4}|\d{3}[\s-]?[A-Za-z][\s-]?\d{4})(?![A-Za-z0-9])")),
    ("차량번호", re.compile(rf"(?<![\d{_KO_DIGIT}])\d{{2,3}}[가나다라마거너더러머버서어저고노도로모보소오조구누두루무부수우주바사아자배하허호]\s?\d{{4}}(?!\d|[{_KO_DIGIT}]{{2}}|\s*(?:원|만|천|년))")),
    ("계좌번호", re.compile(_B + r"(?=(?:\d-?){10,16}(?![\d-]))\d{2,6}-\d{2,6}-\d{2,8}(?:-\d{1,3})?" + _E)),
    # 빈칸이나 점으로 나눈 계좌번호. 날짜로 시작하면 보지 않는다
    ("계좌번호", re.compile(_B + r"(?!20\d\d[. ]{1,2}\d{1,2}[. ]{1,2}\d{1,2}(?!\d))(?=(?:\d[. ]{0,2}){10,16}(?![\d.]))\d{2,6}[. ]{1,2}\d{2,6}[. ]{1,2}\d{2,8}(?:[. ]{1,2}\d{1,3})?" + _E + _UNIT)),
    ("계좌번호", re.compile(_B + r"\d{10,14}" + _E + r"(?!\s*(?:원|달러|엔|유로))")),
    ("주소", re.compile(rf"(?:[가-힣]{{1,8}}(?:특별시|광역시|특별자치시|특별자치도|시|도)\s+)?[가-힣]{{1,5}}(?:구|군|시)\s+{_ROAD}\s?\d{{1,4}}(?:번?길\s?\d{{1,4}})?(?:-\d{{1,4}})?(?:[\s,]*\d{{1,4}}동)?(?:\s*\d{{1,4}}호)?(?!\d){_UNIT}")),
    ("주소", re.compile(rf"{_ROAD}\s?\d{{1,4}}(?:번?길\s?\d{{1,4}}(?:-\d{{1,4}})?|-\d{{1,4}})(?!\d){_UNIT}")),
    ("주소", re.compile(rf"(?:{_CITY}\s+)?(?:[가-힣]{{1,4}}(?:구|군|시)\s+){{0,2}}[가-힣]{{1,4}}(?:동|읍|면|리)\s?\d{{1,4}}(?:-\d{{1,4}}(?:\s?번지)?|\s?번지)(?!\d)")),
    ("주소", re.compile(rf"{_CITY}\s+(?:[가-힣]{{1,4}}(?:구|군|시)\s+){{1,2}}[가-힣]{{1,5}}(?:\d가|동|읍|면|리|로|길)\s?\d{{1,4}}(?:-\d{{1,4}})?(?!\d){_UNIT}")),
    ("주소", re.compile(r"(?<![가-힣])(?!그|이|저|하던)[가-힣]{2,4}대로\s?\d{1,4}(?=\s*(?:이에요|예요|이요|입니다|이고|번지|$))")),
    ("주소", re.compile(r"(?:주소|(?<![가-힣])집|사는\s?(?:곳|데)|거주지)(?:는|은|이|가)?\s*(?P<v>(?!\s|바꿔|바꾸|변경|알려|어디|어떻|어느|바로|따로|새로|다른)[가-힣0-9 -]{0,30}?[가-힣]{1,5}(?:동|읍|면|리|로|길)\s?\d{1,4}(?:-\d{1,4})?)(?=\s*(?:이에요|예요|이요|요|입니다|이고|인데|에\s?(?:살|있))|\s*$)")),
    ("주소", re.compile(r"(?:[가-힣A-Za-z]{2,}(?:아파트|빌라|오피스텔|맨션|빌딩|타워|자이|래미안|푸르지오|힐스테이트|아이파크)\s*)?(?<!\d)\d{1,4}\s?동\s*\d{1,4}\s?호")),
]

# ── 남은 숫자 ─────────────────────────────────────────────────────────────
# 이어서 말한 숫자 묶음을 통째로 읽는다. 사이에 기호, "에", "그리고", "다시" 같은 말이 끼어도 이어진 것으로 본다.
_FILL = r"(?:에서?|다시|대시|하이픈|빼기|그리고|그\s?다음(?:에|은)?|다음|이고요?|이랑|하고요?|요|음+|어+|저기|네|예|점|쉬고)"
_GAP = r"[\s\-.,/_~·*|:;()<>#&+=ㅡᅳ'\"]{0,4}"
_JOIN = rf"{_GAP}(?:{_FILL}{_GAP}){{0,2}}"
_TAIL = r"(?=[^가-힣]|$|\d|이|요|예|입|인|번|로|에|은|는|가|을|를|라|하고|다시|대시|하이픈|빼기|그|다음|고|야|점|으로|하나|둘|셋|넷|다섯|여섯|일곱|여덟|아홉)"
_ZERO = r"(?:제로|빵|땡|(?<![A-Za-z])[oO](?=\d)|(?<=\d)[oO](?![A-Za-z])|(?<=\d)[lI](?=\d))"
_DAY = re.compile(rf"(?<![\d{_KO_DIGIT}])(?:[1-9]|[12]\d|3[01])일(?=에\s|부터|까지|날|이후|\s|$)")   # '15일에'의 '일'은 숫자 1이 아니다
_TOKEN = rf"(?:\d|[{_KO_DIGIT}]{{1,3}}?(?={_NATIVE})|[{_KO_DIGIT}]{{4,}}(?![{_KO_DIGIT}])|[{_KO_DIGIT}]+(?![{_KO_DIGIT}]){_TAIL}|{_NATIVE}|{_ZERO})"
_RUN = re.compile(rf"(?:(?<!\d)(?=\d)|(?<![가-힣A-Za-z\d])|(?<=[가는은이호])(?=[{_KO_DIGIT}]{{4}})){_TOKEN}(?:{_JOIN}{_TOKEN})*")
_WORDS = re.compile(rf"[{_KO_DIGIT}]|{_NATIVE}|{_ZERO}")
_MONEY = re.compile(r"\s*(?:원|달러|엔|유로|만|천|백|억|퍼센트|프로|%|개월|년)")
_YEAR = r"20(?:1\d|[2-4]\d)"
_MD = r"(?:0?[1-9]|1[0-2]){0}(?:0?[1-9]|[12]\d|3[01])"
# 확실히 개인정보가 아닌 것: 요즘 날짜(생년월일일 수 없는 2010년 뒤), 시각, 대표번호, 쉼표로 끊은 금액
_SAFE = re.compile(
    rf"(?<!\d)(?:{_YEAR}(?P<a>[-./]\s?|\s){_MD.format('(?P=a)')}|{_YEAR}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])|(?:1\d|[2-4]\d)(?P<b>[-./]){_MD.format('(?P=b)')}"
    rf"|{_YEAR}[-./](?:0?[1-9]|1[0-2])|\d{{1,2}}:\d{{2}}(?::\d{{2}})?|1[568]\d\d[-. ]?\d{{4}}|[1-9]\d{{0,2}}(?:,\d{{3}}){{1,3}})(?!\d|-\d)")
_BIRTH = re.compile(rf"(?<![\d-])(?<!\d )(?:(?:19\d\d|200\d)[-./ ]\s?|(?:[5-9]\d|0\d)[-./ ](?=\d\d[-./ ]\d\d))(?:0?[1-9]|1[0-2])[-./ ]\s?(?:0?[1-9]|[12]\d|3[01])(?![\d-]| \d)")
LONG = 6   # 이만큼 이어지면 가린다


def _secret(part: str, money: bool) -> bool:
    """숫자만 있는 묶음을 가려야 하나."""
    n = re.findall(r"\d+", part)
    total = sum(map(len, n))
    if total < LONG:
        return False
    if re.fullmatch(r"\s*[1-9]\d\d,\s+[1-9]\d\d\s*", part):
        return False   # '876, 890'
    if len(n) == 1:
        if money:
            return n[0][0] == "0" or (total >= 10 and not n[0].endswith("000"))   # 1,234,567원은 금액, 110123456789원은 계좌번호로 본다
        return not (n[0][0] != "0" and n[0].endswith("000") and total <= 10)   # '5000000 보내려고요'
    if money and re.fullmatch(r"[1-9]\d{0,2}(?:[\s.]\d{3})+", part.strip()):
        return False   # 3 500 000원
    if all(len(x) <= 2 for x in n) and total < 10 and (re.search(r"[,~/:]", part) or all(len(x) == 2 for x in n)) and not re.search(r"(?<!\d)\d\s\d(?!\d)", part):
        return False   # '20, 30, 40대', '12/28 14:30'
    if any(x[0] == "0" and len(x) > 1 for x in n):
        return True   # 010, 02로 시작하는 묶음은 금액도 연도도 아니다
    soft = sum(len(x) for x in n if re.fullmatch(_YEAR, x) or (x[0] != "0" and x.endswith("00") and len(x) <= 7))
    soft += sum(len(re.sub(r"\D", "", x)) for x in re.findall(r"(?<![\d.-])\d{1,2}\.\d{1,3}(?![\d.-])", part))
    return total - soft >= (4 if total >= 8 else LONG)   # '2025 2026', '3000 5000', '3.81 5.44 8.54'는 남긴다


def _hide_run(m: re.Match) -> str:
    run, after = m[0], m.string[m.end():]
    money = bool(_MONEY.match(after))
    if _WORDS.search(run):   # 말로 읽은 숫자가 섞였다
        size = len(_WORDS.findall(run)) + len(re.findall(r"\d", run))
        whole = re.fullmatch(rf"[{_KO_DIGIT}]+", run)
        plain = re.sub(r"(?<![가-힣])[이일](?=\s|$)|[이일]$", " ", _DAY.sub(" ", run))
        if re.search(r"\d", plain) and not _WORDS.search(plain):   # '1000 2000 이 중에', '15일에 100,000원'
            return run if _digits(plain, money) == plain else "[번호(말)]"
        return "[번호(말)]" if size >= (LONG if whole else 7) else run   # 금액은 '삼백만'처럼 읽으므로 '원'이 뒤에 와도 가린다
    return _digits(run, money)


def _digits(run: str, money: bool) -> str:
    tail = ""
    if money and (t := re.search(r"(?<=\d\s)(?:[1-9]\d*00|[1-9]\d{0,2}(?:,\d{3})+)$", run)) and not re.fullmatch(r"[1-9]\d{0,2}(?:[\s.,]\d{3})+", run.strip()):
        run, tail, money = run[:t.start()], t[0], False   # '110-123-456789 5000원'의 5000
    out, at = [], 0
    spans = [x.span() for x in _SAFE.finditer(run)] + [(len(run), len(run))]
    for a, b in spans:
        part = run[at:a]
        if _secret(part, money and b == a):
            left = re.match(r"\D*", part)[0]
            right = re.search(r"\D*$", part)[0]
            part = f"{left}[번호]{right}"
        out += [part, run[a:b]]
        at = b
    return "".join(out) + tail


# 가린 번호 바로 앞뒤에 떨어져 남은 숫자. '[전화번호] 5678'처럼 번호의 끝부분일 수 있다
_NUM = r"\[(?:주민번호|생년월일|운전면허|카드번호|전화번호|여권번호|차량번호|계좌번호|번호|번호\(말\))\]"
_PIECE = rf"{_TOKEN}(?:{_JOIN}{_TOKEN})*"
_REST = re.compile(rf"(?P<m>{_NUM})(?P<g>{_JOIN})(?P<r>{_PIECE})|(?<![\d가-힣])(?P<r2>{_PIECE})(?P<g2>{_JOIN})(?P<m2>{_NUM})")


def _hide_rest(m: re.Match) -> str:
    piece = m["r"] or m["r2"]
    if _DAY.search(piece) and not _WORDS.search(_DAY.sub("", piece)):
        return m[0]   # '28일에 [계좌번호]'
    n = re.sub(r"\D", "", piece)
    size = len(n) + len(_WORDS.findall(piece))
    safe = size < 3 or _SAFE.search(piece) or (piece.strip().isdigit() and (n.endswith("00") or re.fullmatch(_YEAR, n))) or (m["r"] and _MONEY.match(m.string[m.end():]))
    return m[0] if safe else m["m"] or m["m2"]


# ── 이름 ─────────────────────────────────────────────────────────────────
_SURNAME = "김이박최정강조윤장임한오서신권황안송류유전홍고문양손배백허남심노하곽성차주우구민진나지엄채원천방공현함변염여추도소석선설마길연위표명기반왕금옥육인맹제모탁국"
_FULL = rf"(?:(?:남궁|황보|제갈|사공|선우|서문|독고)\s?[가-힣]{{1,2}}|[{_SURNAME}][가-힣]{{2}})"
_IS = r"(?:이며|이구요?|이라고|라고|이고요?|이에요|이예요|예요|에요|입니다|이요|인데요?|이야|이거든요?|이?라는|이?래요|이십니다)"
_NAMES = [
    # 이름을 묻고 답하는 틀. 띄어 쓴 이름, 두 글자 이름, 영어 이름도 가린다
    (False, re.compile(rf"(?:이름|성함|예금주|본명|명의자|받는\s?(?:사람|분)|보낸\s?(?:사람|분))(?:은|는|이|가|:)?\s*(?P<v>[{_SURNAME}]\s?[가-힣]\s?[가-힣]?|[가-힣]{{2,4}}?)(?=\s*(?:{_IS})(?![가-힣]))")),
    (False, re.compile(r"(?<![가-힣])(?:저는|전)\s+(?P<v>[가-힣]{2,4}?)(?=(?:이)?라고\s*(?:합니다|해요|하는데|하고요))")),
    (False, re.compile(r"(?:이름|성함|예금주)(?:은|는|이|:)?\s*(?P<v>[A-Za-z]{2,}(?:\s+[A-Za-z]+){0,3})")),
    # 이름처럼 생긴 세 글자 뒤에 이름에 붙는 말이 올 때. 보통 낱말은 뺀다
    (False, re.compile(rf"(?:이름|성함|예금주)(?:은|는|이|가)?\s*(?P<v>{_FULL})(?=(?:이?(?:세요|시고요?|신데요?|십니다)|이?고요?)(?![가-힣]))")),
    (True, re.compile(rf"(?<![가-힣])(?P<v>{_FULL})(?={_IS}(?![가-힣]))")),
    (False, re.compile(rf"(?<![가-힣])(?P<v>[김박최강조윤장임황송홍권허곽배류]\s[가-힣]\s?[가-힣])(?={_IS}(?![가-힣]))")),
    (True, re.compile(rf"(?<![가-힣])(?P<v>{_FULL})(?=(?:의\s|\s)(?:아내|남편|부인|엄마|아빠|딸|아들|가족|어머니|아버지|어머님|아버님|할머니|할아버지|검사|수사관|형사|경찰|팀장|과장|대리|차장|부장|실장|사장|이사|선생|변호사|교수|간호사))")),
    (True, re.compile(rf"(?<![가-힣])(?P<v>{_FULL})(?=\s?(?:씨|님)(?:$|[^가-힣]|[이가은는을를의께도과와한]))")),
    (True, re.compile(rf"(?<![가-힣])(?P<v>{_FULL})(?=(?:이)?(?:한테|에게|께)|\s(?:고객|명의|이름|앞으로|본인|계좌|통장))")),
    (True, re.compile(rf"(?:송금인|수취인|입금자명?|받는\s?(?:사람|분)|보낸\s?(?:사람|분)|대표자?|명의자|남편|아내|와이프|아들|딸|어머니|아버지|엄마|아빠|친구|지인|동생|직원|상담원|검사|수사관|형사|팀장|과장)(?:은|는|이|가)?\s(?P<v>{_FULL})(?=(?:이|가|은|는|을|를|이?랑|이?하고|으?로)?(?:$|[\s,.])|씨|님)")),
    (True, re.compile(rf"(?<![가-힣])(?P<v>{_FULL})(?=(?:이|가|으로|로)?\s(?:보냈|보낸|입금|송금|이체))")),
    (True, re.compile(rf"(?:예금주|성함|(?<![가-힣])이름)\s*(?P<v>{_FULL})(?=$|[\s,.])|(?:저는|저|전)\s(?P<w>{_FULL})(?=\s*$|[,.])")),
]


_BESIDE = [re.compile(rf"(?<![가-힣])(?P<v>{_FULL})(?=\s?\(?{_NUM})"), re.compile(rf"(?:{_NUM})\s?(?P<v>{_FULL})(?=$|[\s,.])")]   # 번호 바로 옆의 이름
_ENDS = re.compile(rf"(?P<a>(?:앞|뒷|뒤|가운데|중간|끝)\s*(?:(?:네|4|세|3)?\s*자리(?:는|가|은|이)?|은|는|이|가)\s*)(?P<v>\d{{3,4}}|[{_KO_DIGIT}]{{3,4}})(?!\d|\s*(?:원|만|천|자리))")
_ACCOUNT_END = re.compile(r"끝\s*(?:네|4)?\s*자리")

# 말끝이나 조사로 끝나면 이름이 아니다: '하는데', '최근에', '오래된', '이번이'
_GRAMMAR = re.compile(r"(?!.[가고경나다보서성세소시영예재정조주지채하향혜]은$|.[순영연]이$)[가-힣]*(?:[이에는은된던할을를의면게께짜달거건네요죠까씩고로가과와으더데며]|[해라와에서가나돼되셔눠워]서|잖아|[하라려다되]고|한테|으로|하라|하던|안된|지난|나머지|뭐|무엇|누구|같은|다른)$|.*[뭐무]\s?[가-힣]?$|이름|성함|본인|고객|제가|저희|남편|오빠")


def _is_word(name: str) -> bool:
    return name in not_names() or bool(_GRAMMAR.match(name))


@lru_cache(maxsize=1)
def not_names() -> frozenset[str]:
    """성씨로 시작하지만 이름이 아닌 세 글자 낱말."""
    return frozenset(x for x in (Path(__file__).parent / "not_names.txt").read_text(encoding="utf-8").split("\n") if x and x[0] != "#")


@dataclass(frozen=True)
class PiiResult:
    text: str
    counts: dict[str, int]

    @property
    def found(self) -> bool:
        return bool(self.counts)


def _hide(m: re.Match, kind: str) -> str:
    """이름 붙은 묶음이 있으면 그 부분만, 없으면 전체를 [종류]로 바꾼다."""
    name = next((g for g in m.groupdict() if m[g] is not None), None)
    if name is None:
        return f"[{kind}]"
    a, b = m.start(name) - m.start(), m.end(name) - m.start()
    return f"{m[0][:a]}[{kind}]{m[0][b:]}"


_MARK = re.compile(r"\[(이메일|아이디|비밀번호|주민번호|생년월일|운전면허|카드번호|전화번호|여권번호|차량번호|계좌번호|번호\(말\)|번호|이름|주소)\]")


def mask_pii(text: str) -> PiiResult:
    """개인정보를 [종류]로 바꾼다. 찾은 원래 값은 결과에 남기지 않는다."""
    text = normalize(text)
    counts: dict[str, int] = {}
    for kind, pattern in PATTERNS:
        text = pattern.sub(lambda m, k=kind: _hide(m, k), text)
    text = _BIRTH.sub("[생년월일]", text)
    text = _RUN.sub(_hide_run, text)
    text = _REST.sub(_hide_rest, text)
    for check, pattern in _NAMES:
        text = pattern.sub(lambda m, c=check: m[0] if (_is_word if c else _GRAMMAR.match)(next(filter(None, m.groupdict().values()))) else _hide(m, "이름"), text)
    if not re.search(r"계좌|통장", text):   # 계좌는 끝 네 자리로 고르므로 남긴다
        other = re.search(r"카드|전화|휴대|핸드폰|주민|공일공|010", text)
        text = _ENDS.sub(lambda m: m[0] if _ACCOUNT_END.match(m["a"]) and not other else f"{m['a']}[번호]", text)
    for pattern in _BESIDE:
        text = pattern.sub(lambda m: m[0] if _is_word(m["v"]) else _hide(m, "이름"), text)
    for kind in _MARK.findall(text):
        counts[kind] = counts.get(kind, 0) + 1
    return PiiResult(text, counts)
