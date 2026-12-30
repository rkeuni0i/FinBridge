"""뜸을 들이는 말 알아보기(2026-12-30 사용자 의견). 음성 모델은 1초쯤 쉬면 말이 끝난 것으로 보고 "제가", "대출을"을 따로 준다.
끝나지 않은 말이면 음성 상담(voice.py)이 이어질 말을 기다렸다가 합친다. 규칙만 쓰고 모델은 부르지 않는다."""
import array
import math
import re

WAIT = {"끊김": 3.0, "이어질 듯": 1.5}   # 받아쓴 글이 온 뒤 더 기다리는 시간(초)
NUDGE = "네, 듣고 있습니다. 이어서 말씀해 주세요."
AFTER_NUDGE = 7.0     # 이어서 말해 달라고 한 뒤 기다리는 시간. 그 말을 들려주는 시간(약 3초)이 들어 있다
SPEAKING = 2.5        # 목소리가 들렸으면 그 말을 받아쓴 글이 올 때까지 이만큼 더 기다린다(말이 끝나고 글이 오기까지 1.0~1.2초)
LONGEST = 20.0        # 주변 소리가 이어져도 이보다 오래 기다리지 않는다


class Ear:
    """마이크 소리(16비트)의 크기로 지금 말하는 중인지 본다. 음성 모델은 자기가 말할 때만 고객이 말을 시작했다고 알려 준다(12-30 확인)."""

    def __init__(self):
        self.floor, self.loud = 200.0, 0

    def hears(self, sound: bytes) -> bool:
        x = array.array("h", sound[:len(sound) // 2 * 2])
        level = math.sqrt(sum(v * v for v in x) / len(x)) if x else 0.0
        self.floor = max(20.0, min(level, self.floor * 1.005))   # 조용한 때의 크기. 주변이 시끄러워지면 천천히 따라간다
        self.loud = min(self.loud + 1, 8) if level > max(350.0, self.floor * 3) else max(self.loud - 1, 0)
        return self.loud >= 4   # 딸깍 소리처럼 짧은 것은 말로 보지 않는다(한 조각 0.04초)

_filler = r"제가|저는|저|저기|저기요|그게|그|어|음|아|그러니까|그럼|그러면|그런데|근데|있잖아요|혹시|이제|뭐지|네|예"
EMPTY = re.compile(rf"(?:(?:{_filler})\s+)*(?:{_filler})")
_yes = re.compile(r"(?:(?:네|예|아|어|음)\s+)*(?:네|예)")
CUT = re.compile(r"\S(?:을|를|은|는|이|가|에|에서|에게|한테|까지|부터|으로|랑)")
SOFT = re.compile(r"\S*(?:데|데요|거든요|니까|지만|려고|(?:하|받|[가-힣](?<=[았었였겠했봤됐갔왔냈줬렸졌])|되|있|없|싶|보|가|오)고|(?:아|어|해|여|라|워|려|가|와|져|돼)서|(?:으|하|되|이|보|가|오|라|다|리|지|내)면)")


def words(text: str) -> str:
    return " ".join(re.sub(r"[.,…~!]+", " ", text).split())


def empty(text: str) -> bool:
    """용건이 하나도 없는 말인가. '네'처럼 대답일 수 있는 말은 아니다."""
    w = words(text)
    return bool(EMPTY.fullmatch(w)) and not _yes.fullmatch(w)


def unfinished(text: str) -> str | None:
    """덜 끝난 말이면 '끊김'(조사로 끝나거나 군말뿐) 또는 '이어질 듯'(-는데, -고), 끝난 말이면 None."""
    if text.rstrip().endswith("?"):
        return None
    w = words(text)
    last = w.split(" ")[-1]
    if empty(text) or re.fullmatch(r"\S*" + CUT.pattern, last):
        return "이어질 듯" if last.endswith("때문에") else "끊김"
    return "이어질 듯" if SOFT.fullmatch(last) or re.search(r"(?:\.\.|…|,)\s*$", text) else None
