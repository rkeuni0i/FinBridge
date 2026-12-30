"""음성 상담(시험). 고객 화면의 마이크 소리를 Gemini Live로 보내고, 상담 진행 모듈이 만든 답을 읽어 준다.

OpenRouter로 부른다(사용자 결정 12-30). OpenAI Realtime 형식의 WebSocket이고 아직 공개 시험판(alpha)이라 주소와 형식이 바뀔 수 있다.
음성 모델은 듣고 읽는 일만 한다. 답은 글 상담과 같은 chat()이 만든다.
- 모델이 받아쓴 고객 말을 chat()에 넣고, 나온 답을 '[읽기]'를 붙여 보내 읽게 한다. 함수 호출은 모델이 빠뜨릴 때가 있어 쓰지 않는다.
- 모델은 고객 말에 스스로 대답하기도 한다. 읽기 시작한 말이 우리 글과 맞을 때만 소리를 고객에게 보낸다.
- 읽는 동안 받아쓴 글에 원래 글에 없는 숫자가 나오면 바로 소리를 끊고 화면의 글을 보게 한다.
- 고객이 뜸을 들여 말이 끊기면 이어질 말을 기다렸다가 합쳐서 chat()에 넣는다(pause.py).
- 조회한 잔액, 이름 같은 개인정보는 읽을 글에 넣지 않는다. 화면에만 보인다.
- 다만 고객의 목소리는 가리지 못한 채 OpenRouter와 구글로 간다. 그래서 번호를 말하지 않게 먼저 알리고, 본인 확인은 화면의 입력창으로만 받는다.

상담원이 받으면 AI는 답하지 않고, 이 서버가 고객과 상담원의 목소리를 이어 준다. 두 사람의 말은 같은 모델로 받아써서 상담 기록과 추천 답변에 쓴다.
고객 -> 서버 16kHz, 서버 -> 고객과 상담원 -> 서버 24kHz, 서버 -> 상담원 16kHz. 모두 16비트 한 채널이다.
"""
import asyncio
import base64
import contextvars
import difflib
import hashlib
import json
import re
import threading
import time
import urllib.parse
from pathlib import Path

import yaml
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

import openrouter
import pause

ROOT = Path(__file__).resolve().parents[2]
LIMIT, CALL, MOST = 600, 1500, 2   # AI와 이어 갈 수 있는 시간(초), 상담원과의 통화까지 더한 시간(OpenRouter는 30분까지), 동시에 열 수 있는 음성 상담 수
READ = "[읽기]"
HELLO = "안녕하세요. {bank} AI 상담원입니다. 계좌번호나 비밀번호는 말씀하지 마시고, 궁금하신 내용을 말씀해 주세요."
SCREEN = "조회한 내용은 화면에 보여 드렸습니다. 화면을 확인하시고 이어서 말씀해 주세요."
SYSTEM = """당신은 은행 상담 전화의 낭독기입니다. 서울에서 나고 자란 한국인 은행 상담원의 목소리입니다. 한국어로만 말하고, 표준어 발음과 억양으로 읽습니다. 글자를 하나씩 끊지 말고 뜻이 이어지는 말끼리 붙여, 사람과 통화하듯 자연스러운 빠르기로 말합니다. 외국인 말투나 영어 억양을 쓰지 않습니다.
1. '[읽기]'로 시작하는 글을 받으면 '[읽기]' 뒤의 글을 처음부터 끝까지 한 글자도 바꾸지 않고 그대로 읽습니다. 덧붙이거나 줄이거나 설명하지 않습니다.
2. 고객의 목소리가 들리면 곧바로 '네.'라고만 말합니다. 질문이나 부탁에 다른 말로 대답하지 않습니다. 대답은 다른 시스템이 만듭니다."""
# '네.'는 고객에게 들려주지 않는다. 모델이 아무 말도 하지 않으면 OpenRouter가 받아쓴 고객 말을 5초 늦게 준다(12-30 확인)
URL = "wss://openrouter.ai/api/alpha/realtime?model="
by_voice = contextvars.ContextVar("by_voice", default=False)   # 지금 처리하는 말을 음성으로 들었는가. 서버로 켜면 agent.py가 두 벌(__main__, agent) 올라가므로 여기에 둔다
_open: dict[str, "Talk"] = {}
_staff: dict[str, object] = {}   # 통화를 연결한 상담원
BACK = "상담원 상담이 끝났습니다. 더 궁금하신 것은 제가 이어서 도와드리겠습니다."


def model() -> str:
    return yaml.safe_load((ROOT / "rebuild/kb/models.yaml").read_text(encoding="utf-8"))["voice"]["model"]


def dial():
    return connect(URL + model(), additional_headers=openrouter.headers(), max_size=None)


def setup(rate: int) -> str:
    """접속하자마자 한 번만 보낼 수 있는 설정. rate: 보낼 소리의 초당 표본 수."""
    return json.dumps({"type": "session.update", "session": {"type": "realtime", "output_modalities": ["audio"], "instructions": SYSTEM, "audio": {"input": {"format": {"type": "audio/pcm", "rate": rate}, "transcription": {}}}}}, ensure_ascii=False)


def hello_file(text: str) -> Path:
    """첫 안내의 소리(24kHz 16비트). 글, 모델, 지시문이 바뀌면 새로 만든다."""
    return ROOT / "data/rebuild/hello" / (hashlib.sha256(f"{model()}\n{SYSTEM}\n{text}".encode()).hexdigest()[:16] + ".pcm")


def spoken(m: dict) -> str | None:
    """받아쓴 말이면 그 글."""
    text = (m.get("transcript") or "").strip() if m.get("type") == "conversation.item.input_audio_transcription.completed" else ""
    return text if _letters(text) else None


def _numbers(s: str) -> list[str]:
    return [x.rstrip(".") for x in re.findall(r"\d[\d.]*", s.replace(",", ""))]


def _letters(s: str) -> str:
    return re.sub(r"[^\w]", "", s)


def ours(said: str, text: str) -> bool | None:
    """모델이 지금 하는 말이 우리가 준 글을 읽는 것인가. 아직 몇 글자 나오지 않아 모르면 None."""
    a, b = _letters(said), _letters(text)
    if len(a) < min(4, len(b)):
        return None
    return difflib.SequenceMatcher(None, a, b[:len(a)], autojunk=False).ratio() >= 0.6


def strayed(said: str, text: str) -> bool:
    """지금까지 읽은 말(said)이 읽을 글(text)에서 벗어났는가. 아직 다 나오지 않은 끝의 숫자는 보지 않는다."""
    whole = re.sub(r"[\d.,]+$", "", said)
    return bool(set(_numbers(whole)) - set(_numbers(text))) or len(said) > len(text) * 1.3 + 20


def faithful(said: str, text: str) -> bool:
    """다 읽은 뒤: 숫자가 순서까지 같고 글도 거의 같은가."""
    return _numbers(said) == _numbers(text) and difflib.SequenceMatcher(None, _letters(said), _letters(text), autojunk=False).ratio() >= 0.9


def _later(sid: str, work) -> None:
    """다른 스레드(HTTP 서버)에서 음성 상담에 일을 시킨다. 음성 상담이 아니면 아무 일도 하지 않는다."""
    talk = _open.get(sid)
    if talk:
        talk.loop.call_soon_threadsafe(lambda: talk.spawn(work(talk)))


def push(sid: str, text: str | None) -> None:
    """음성 상담 중에 글이나 버튼, 본인 확인 창으로 나온 답도 읽어 준다."""
    if text:
        _later(sid, lambda talk: talk.read(text))


def hush(sid: str) -> None:
    """고객이 버튼을 누르거나 글을 보냈다. 읽던 안내를 바로 멈춘다(12-30 사용자 요청). 새 답은 push로 온다."""
    _later(sid, lambda talk: talk.quiet())


def human(sid: str, on: bool, say: str | None = None) -> None:
    """상담원이 받았다(on) 또는 마쳤다. say: 마친 뒤 AI가 이어서 읽을 말."""
    _later(sid, lambda talk: talk.hand(on, say))


def on_line(sid: str) -> bool:
    return sid in _open


class Talk:
    """음성 상담 하나. ask(말) -> (화면에 보낼 것, 읽을 글). 상담원에게 전한 말이면 읽을 글이 None."""

    def __init__(self, ws, sid: str, ask, human: bool = False):
        self.ws, self.sid, self.ask, self.human = ws, sid, ask, human   # human: 상담원이 받은 상담인가
        self.loop = asyncio.get_running_loop()
        self.live = None
        self.text, self.tries = None, 0            # 읽어 달라고 보낸 글. 다 읽거나 끊기면 None
        self.said, self.held, self.mine, self.cut, self.asked = "", [], None, False, False   # 지금 나오는 말, 확인 전이라 붙잡아 둔 소리, 우리 글인가, 벗어나서 끊었는가, 읽어 달라고 한 뒤에 시작한 말인가
        self.hello, self.record, self.greeting = None, [], 0.0   # 저장할 첫 안내의 글과 소리, 저장된 첫 안내가 끝나는 때
        self.queue: list[str] = []
        self.turn = 0                              # 고객 말의 번호. 답을 만드는 사이 새 말이 오면 앞의 답은 화면에만 남긴다
        self.part, self.spoke, self.ear = "", 0.0, pause.Ear()   # 끝나지 않아 붙잡아 둔 고객 말, 고객 목소리가 마지막으로 들린 때
        self.asking = asyncio.Lock()
        self.tasks: set = set()
        self.log = {"읽음": 0, "다름": 0, "끊음": 0, "막은 말": 0, "합친 말": 0, "답 만든 초": [], "비용($)": 0}

    async def tell(self, kind: str, **more) -> None:
        await self.ws.send(json.dumps({"type": kind, **more}, ensure_ascii=False))

    async def send(self, kind: str, **more) -> None:
        await self.live.send(json.dumps({"type": kind, **more}, ensure_ascii=False))

    async def read(self, text: str) -> None:
        if self.human:
            return
        if self.text:   # 읽던 글이 끝나면 읽는다
            self.queue.append(text)
            return
        self.text, self.tries = text, 0
        await self.ask_to_read()

    async def quiet(self) -> None:
        if self.human:
            return
        self.turn += 1   # 만들고 있던 답도 읽지 않는다
        self.text, self.mine, self.held, self.asked, self.greeting = None, False, [], False, 0.0   # 모델이 읽던 말의 나머지는 새 답으로 보지 않는다
        self.queue.clear()
        await self.tell("stop")

    async def hand(self, on: bool, say: str | None = None) -> None:
        self.human, self.text = on, None
        self.turn += 1   # 만들고 있던 답은 읽지 않는다
        self.queue.clear()
        await self.tell("human", on=on)
        if not on:
            if staff := _staff.get(self.sid):
                await staff.close()
            await self.read(say or BACK)

    async def ask_to_read(self) -> None:
        self.tries += 1
        await self.send("conversation.item.create", item={"type": "message", "role": "user", "content": [{"type": "input_text", "text": f"{READ} {self.text}"}]})
        await self.send("response.create")

    async def greet(self, text: str) -> bool:
        """저장해 둔 첫 안내를 모델에 연결되기 전에 바로 튼다. 없으면 False(모델이 읽고, 그 소리를 저장한다)."""
        try:
            sound = hello_file(text).read_bytes()
        except OSError:
            self.hello = text
            return False
        await self.ws.send(sound)
        self.greeting = time.perf_counter() + len(sound) / 48000
        return True

    async def heard(self, text: str) -> None:
        """고객 말 한 마디를 상담 진행 모듈에 넘기고 답을 읽게 한다."""
        self.turn += 1
        turn = self.turn
        self.text = None
        self.queue.clear()
        if self.part:
            text, self.part = f"{self.part} {text}", ""
            self.log["합친 말"] += 1
        if not self.human and (kind := pause.unfinished(text)):
            self.part = text
            if await self.goes_on(turn, pause.WAIT[kind]):
                return
            if kind == "끊김" and not self.human:
                await self.read(pause.NUDGE)
                if await self.goes_on(turn, pause.AFTER_NUDGE) or pause.empty(text) and not self.human:   # 군말뿐이면 답하지 않고 다음 말에 붙인다
                    return
            turn, self.part = self.turn, ""
        if not self.human:
            await self.tell("thinking")
        async with self.asking:
            began = time.perf_counter()
            got = await asyncio.to_thread(self.ask, text[:1000])
            self.log["답 만든 초"].append(round(time.perf_counter() - began, 1))
        shown, say = got
        await self.tell("done" if say else "told", **shown)
        if say and turn == self.turn:
            await self.read(say)

    async def goes_on(self, turn: int, seconds: float) -> bool:
        """고객이 말을 이어 갔는가. 이어 갔으면 붙잡아 둔 말은 새 말을 처리하는 쪽이 가져간다. 그사이 상담원이 받으면 바로 전하도록 False."""
        began = time.perf_counter()
        while not self.human and self.turn == turn:
            now = time.perf_counter()
            if now > max(began + seconds, self.spoke + pause.SPEAKING if self.spoke > began else 0) or now > began + pause.LONGEST:
                return False
            await asyncio.sleep(0.05)
        return not self.human

    def spawn(self, work) -> None:
        t = self.loop.create_task(work)
        self.tasks.add(t)
        t.add_done_callback(self.finished)

    def finished(self, t) -> None:
        self.tasks.discard(t)
        if not t.cancelled() and t.exception() and not isinstance(t.exception(), ConnectionClosed):
            print("음성 상담 오류:", f"{type(t.exception()).__name__}: {t.exception()}"[:500], flush=True)

    async def mic(self) -> None:
        async for m in self.ws:
            if not isinstance(m, bytes):
                continue
            if self.ear.hears(m):
                self.spoke = time.perf_counter()
            if staff := _staff.get(self.sid):
                await pass_on(staff, m)
            try:
                await self.send("input_audio_buffer.append", audio=base64.b64encode(m).decode())
            except ConnectionClosed:   # 모델과 끊겨도 상담원과의 통화는 이어 간다
                if not self.human:
                    raise

    async def listen(self) -> None:
        async for m in self.live:
            await self.take(json.loads(m))

    async def take(self, m: dict) -> None:
        kind = m.get("type")
        if text := spoken(m):
            self.spawn(self.heard(text))
        elif kind == "input_audio_buffer.speech_started":   # 고객이 말을 끊었다. 읽어 달라는 글을 보낼 때도 오므로 읽는 중일 때만 본다
            if time.perf_counter() < self.greeting:
                self.greeting = 0.0
                await self.tell("stop")
            if self.text and self.mine:
                self.text = None
                await self.tell("stop")
        elif kind == "response.created":
            self.said, self.held, self.mine, self.cut, self.asked = "", [], None, False, self.text is not None
        elif kind == "response.output_audio_transcript.delta":
            self.said += m.get("delta") or ""
            await self.check()
        elif kind == "response.output_audio.delta":
            sound = base64.b64decode(m.get("delta") or "")
            if self.mine is None:
                self.held.append(sound)
            elif self.mine and self.text and not self.cut:
                await self.ws.send(sound)
                self.record.append(sound)
        elif kind == "response.done":
            await self.over((m.get("response") or {}).get("status") == "completed")
        elif kind == "openrouter.session.cost":
            self.log["비용($)"] = m.get("cost_dollars")
        elif kind == "error":
            print("음성 모델 오류:", json.dumps(m, ensure_ascii=False)[:500], flush=True)

    async def check(self) -> None:
        if self.mine is None:
            self.mine = ours(self.said, self.text) if self.text and self.asked else False
            if self.mine:
                self.record = list(self.held)
                for sound in self.held:
                    await self.ws.send(sound)
            if self.mine is not None:
                self.held = []
        if self.mine and self.text and not self.cut and strayed(self.said, self.text):
            self.cut = True
            self.log["끊음"] += 1
            await self.tell("stop")
            await self.tell("warn")

    async def over(self, completed: bool) -> None:
        """모델의 말 한 번이 끝났다."""
        said, mine, self.mine, self.held = self.said, self.mine, None, []
        self.said = ""
        if self.text and mine and completed:
            self.log["읽음"] += 1
            if not self.cut and not faithful(said, self.text):
                self.log["다름"] += 1
                await self.tell("warn")
                print("음성이 글과 다름:", json.dumps({"글": self.text, "읽음": said}, ensure_ascii=False)[:1500], flush=True)
            elif self.text == self.hello and not self.cut:
                self.hello = None
                file = hello_file(self.text)
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(b"".join(self.record))
            self.text = None
            await self.tell("listening")
        elif not mine and (said or completed):
            self.log["막은 말"] += 1
            if self.text and self.asked and completed:   # 읽어 달라고 했는데 다른 말을 했거나, 받아쓴 글이 오지 않아 확인하지 못했다
                if self.tries < 3:
                    return await self.ask_to_read()
                self.text = None
                await self.tell("silent")
                await self.tell("listening")
        if self.queue and not self.text:
            await self.read(self.queue.pop(0))

    async def run(self, bank_name: str) -> None:
        began, hello = time.perf_counter(), HELLO.format(bank=bank_name)
        greeted = not self.human and not _staff.get(self.sid) and await self.greet(hello)
        async with dial() as self.live:
            await self.live.send(setup(16000))
            await self.tell("ready")
            if _staff.get(self.sid):
                await self.joined(True)
            elif not greeted:
                await self.read(hello)
            mic, ear = asyncio.create_task(self.mic()), asyncio.create_task(self.listen())
            try:
                while not mic.done():
                    await asyncio.wait([mic, *([] if ear.done() else [ear])], timeout=5, return_when=asyncio.FIRST_COMPLETED)
                    if ear.done() and not self.human:
                        break
                    if ear.done():   # 받아쓰기만 끊겼다
                        await asyncio.sleep(0.5)
                    if time.perf_counter() - began > (CALL if self.human else LIMIT):
                        await self.tell("end", why="음성 상담 시간이 다 됐습니다. 이어서 하시려면 다시 시작해 주세요.")
                        break
                for t in (mic, ear):
                    if t.done():
                        t.result()
                if ear.done() and not mic.done():
                    raise ConnectionError("음성 모델과의 연결이 끊김")
            finally:
                for t in [mic, ear, *self.tasks]:
                    t.cancel()
                print(f"음성 상담 끝: {time.perf_counter() - began:.0f}초", json.dumps(self.log, ensure_ascii=False), flush=True)

    async def joined(self, on: bool) -> None:
        """상담원의 목소리가 연결됐다(끊겼다)."""
        await self.tell("call", on=on)
        if on and (staff := _staff.get(self.sid)):
            await staff.send(json.dumps({"type": "customer", "on": True}))


async def prepare(names: list[str]) -> None:
    """서버를 켤 때 은행마다 첫 안내의 소리를 만들어 둔다. 이미 있으면 만들지 않는다. 실패하면 첫 통화에서 모델이 바로 읽는다."""
    for text in (HELLO.format(bank=n) for n in names):
        file = hello_file(text)
        if file.exists():
            continue
        try:
            async with asyncio.timeout(40), dial() as live:
                await live.send(setup(16000))
                await live.send(json.dumps({"type": "conversation.item.create", "item": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": f"{READ} {text}"}]}}, ensure_ascii=False))
                await live.send(json.dumps({"type": "response.create"}))
                sound, said = b"", ""
                async for m in live:
                    m = json.loads(m)
                    if m["type"] == "response.output_audio.delta":
                        sound += base64.b64decode(m["delta"])
                    elif m["type"] == "response.output_audio_transcript.delta":
                        said += m.get("delta") or ""
                    elif m["type"] in ("response.done", "error"):
                        break
            if sound and faithful(said, text):
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(sound)
            else:
                print("첫 안내를 만들지 못함:", said[:100], flush=True)
        except Exception as e:  # noqa: BLE001
            print("첫 안내를 만들지 못함:", f"{type(e).__name__}: {e}"[:200], flush=True)


async def pass_on(ws, sound: bytes) -> None:
    try:
        await ws.send(sound)
    except ConnectionClosed:
        pass


async def staff_line(ws, sid: str, note) -> None:
    """상담원의 음성 연결. 목소리를 고객에게 보내고, 받아쓴 말을 note(글)로 기록한다."""
    async def tell(kind: str, **more) -> None:
        await ws.send(json.dumps({"type": kind, **more}, ensure_ascii=False))
    sounds: asyncio.Queue = asyncio.Queue(maxsize=200)

    async def write_down() -> None:
        try:
            async with dial() as live:
                await live.send(setup(24000))

                async def feed() -> None:
                    while True:
                        await live.send(json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(await sounds.get()).decode()}))
                job = asyncio.create_task(feed())
                try:
                    async for m in live:
                        if text := spoken(json.loads(m)):
                            await asyncio.to_thread(note, text)
                finally:
                    job.cancel()
        except Exception as e:  # noqa: BLE001  받아쓰지 못해도 통화는 이어 간다
            print("상담원 말을 받아쓰지 못함:", f"{type(e).__name__}: {e}"[:300], flush=True)
            await tell("nowrite")
    _staff[sid] = ws
    writer = asyncio.create_task(write_down())
    try:
        await tell("ready")
        if talk := _open.get(sid):
            await talk.joined(True)
        async for m in ws:
            if isinstance(m, bytes):
                if talk := _open.get(sid):
                    await pass_on(talk.ws, m)
                if not sounds.full():
                    sounds.put_nowait(m)
    finally:
        writer.cancel()
        _staff.pop(sid, None)
        if talk := _open.get(sid):
            try:
                await talk.joined(False)
            except ConnectionClosed:
                pass


def allowed(headers, page_port: int) -> bool:
    """이 PC에서 연 고객 페이지의 연결만 받는다. 다른 사이트가 마이크 연결이나 상담을 대신 여는 것을 막는다."""
    host, origin = urllib.parse.urlsplit("//" + (headers.get("Host") or "")).hostname, urllib.parse.urlsplit(headers.get("Origin") or "")
    return host in ("127.0.0.1", "localhost") and origin.scheme == "http" and origin.hostname in ("127.0.0.1", "localhost") and origin.port == page_port


def start(port: int, page_port: int, banks: dict, desk) -> None:
    """음성 연결을 받는 서버를 따로 연다. desk: 상담 쪽 함수 모음
    ask(상담 번호, 은행, 말) = Talk의 ask, taken(상담 번호) = 상담원이 받은 상담인가, ring(상담 번호) = 고객 화면에 통화 요청,
    note(상담 번호, 글) = 상담원이 한 말 기록, changed() = 상담원 화면에 알림."""
    async def end(ws, why: str) -> None:
        await ws.send(json.dumps({"type": "end", "why": why}, ensure_ascii=False))

    async def handle(ws) -> None:
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(ws.request.path).query).items()}
        sid, bank = q.get("id", ""), q.get("bank", "")
        if not re.fullmatch(r"[A-Za-z0-9-]{8,64}", sid) or "staff" not in q and bank not in banks:
            return await ws.close(1008, "bad request")
        try:
            if "staff" in q:
                if not desk.taken(sid):
                    return await end(ws, "먼저 상담을 받아야 통화할 수 있습니다.")
                if sid in _staff:
                    return await end(ws, "이미 통화가 연결되어 있습니다.")
                if sid not in _open:
                    desk.ring(sid)
                return await staff_line(ws, sid, lambda text: desk.note(sid, text))
            if sid in _open or len(_open) >= MOST:
                return await end(ws, "다른 음성 상담이 진행 중입니다. 잠시 뒤 다시 해 주세요.")
            talk = _open[sid] = Talk(ws, sid, lambda text: desk.ask(sid, bank, text), desk.taken(sid))
            desk.changed()
            try:
                await talk.run(banks[bank]["name"])
            finally:
                _open.pop(sid, None)
                desk.changed()
                if staff := _staff.get(sid):
                    await staff.send(json.dumps({"type": "customer", "on": False}))
        except ConnectionClosed:
            pass
        except Exception as e:  # noqa: BLE001  고객에게는 끊겼다고만 하고 까닭은 서버 기록에 남긴다
            print("음성 상담 오류:", f"{type(e).__name__}: {e}"[:500], flush=True)
            try:
                await end(ws, "음성 연결이 끊겼습니다. 글로 이어서 상담하실 수 있습니다.")
            except ConnectionClosed:
                pass

    async def main() -> None:
        def check(connection, request):
            return None if allowed(request.headers, page_port) else connection.respond(403, "forbidden\n")
        async with serve(handle, "127.0.0.1", port, process_request=check, max_size=64 * 1024):
            await prepare([b["name"] for b in banks.values()])
            await asyncio.Future()

    def run() -> None:
        try:
            asyncio.run(main())
        except OSError as e:
            print("음성 상담 주소를 열지 못함:", e, flush=True)
    threading.Thread(target=run, daemon=True).start()
