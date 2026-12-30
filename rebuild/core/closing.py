"""마무리하는 말("네, 알겠습니다", "감사합니다")에 정해진 문장으로 답한다(2026-12-30 사용자 요청). 모델을 부르지 않는다.

물은 것이 없는 말이라 문서에서 답을 찾으면 늘 실패하고 상담원에게 넘어갔다. 다른 말이 섞이면 맞지 않으므로 질문이나 새 용건은 여기서 끝나지 않는다.
"""
import re

MORE = "더 문의하실 내용이 있으신가요?"
BYE = "네, 상담을 마치겠습니다. 이용해 주셔서 감사합니다."
WAIT = "네, 상담원을 연결하고 있습니다. 이 창에서 잠시만 기다려 주세요."
ONCE = "네, 한 가지만 확인하겠습니다. "
_ASKED = (MORE, "더 필요하신 일이 있으면 말씀해 주세요.")   # 이 말 뒤의 '없어요'나 '감사합니다'는 상담을 마친다는 뜻이다

_yes = r"네네?|넵|넹|예|아|음|응"
_small = rf"{_yes}|아하|그럼|그러면|이제|잘|정말|너무|많이|도움이|됐어요|됐습니다|되었습니다|안내|설명|답변|친절한|친절하게|자세한|자세히|해\s?주셔서|주셔서"
_thanks = r"알겠(?:습니다|어요|네요)|알았(?:어요|습니다)|감사(?:합니다|해요|드려요|드립니다)|고마(?:워요|웠어요)|고맙습니다|이해(?:했어요|했습니다|됐어요|됐습니다)|그렇군요|그렇구나"
_bye = r"수고하세요|수고하셨습니다|수고하십시오|안녕히\s?계세요|들어가세요|끊을게요|끊겠습니다"
_none = r"아니요|아니오|아뇨|아니에요|없어요|없습니다|없네요|괜찮아요|괜찮습니다|됐어요|됐습니다|그게\s?다예요|다\s?됐어요"
_gap = r"[\s,.!~]*"
_only = lambda core: re.compile(rf"{_gap}(?:(?:{core}){_gap})+")  # noqa: E731
YES, SOFT, END = _only(_yes), _only(f"{_small}|{_thanks}|{_bye}"), _only(f"{_small}|{_thanks}|{_bye}|{_none}|더|이제|더는|문의할|궁금한|건|것은|거는|내용은")
THANKS, GOODBYE, NONE = re.compile(_thanks), re.compile(_bye), re.compile(_none)


def reply(text: str, last: str, waiting: bool, harm: str) -> str | None:
    """마무리하는 말이면 할 답, 아니면 None. last: 바로 앞 상담 쪽의 말, waiting: 상담원을 기다리는 중인가, harm: 피해가 있는지 묻는 말."""
    if not last:
        return None
    done, thanks, bye = last.endswith(_ASKED), SOFT.fullmatch(text) and THANKS.search(text), SOFT.fullmatch(text) and GOODBYE.search(text)
    if last.endswith(harm):   # 피해가 있는지 아직 듣지 못했다. 한 번만 다시 묻는다
        return ONCE + harm if (thanks or bye) and not last.startswith(ONCE) else MORE_AFTER if thanks or bye else None
    if YES.fullmatch(text):
        return WAIT if waiting else "네, 말씀해 주세요." if done else None if last.rstrip().endswith("?") else MORE_AFTER
    if not (thanks or bye or done and END.fullmatch(text) and NONE.search(text)):
        return None
    if waiting:
        return WAIT
    if done or bye:
        return BYE
    return None if last.endswith("연결해 드릴까요?") else MORE_AFTER   # 연결해 달라는 뜻일 수 있다


MORE_AFTER = "네, " + MORE
