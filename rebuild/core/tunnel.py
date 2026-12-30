"""데모하는 동안만 여는 외부 https 주소. 이 PC의 cloudflared로 Cloudflare의 임시 주소(trycloudflare.com)를 받는다.

- 주소는 열 때마다 바뀌고, 닫거나 서버를 끄면 없어진다. 잊고 켜 두지 않도록 LIMIT초 뒤에 스스로 닫는다.
- 임시 주소는 서버가 화면에 밀어 주는 방식(SSE)을 지원하지 않아 고객 페이지가 새 소식을 물어본다(/api/news).
"""
import atexit
import re
import shutil
import subprocess
import threading

LIMIT = 2 * 3600
_proc: subprocess.Popen | None = None
_lock = threading.Lock()


def ready() -> bool:
    return shutil.which("cloudflared") is not None


def start(port: int, wait: float = 40) -> str:
    """https 주소의 호스트 이름. 주소가 실제로 연결된 뒤에 돌려준다."""
    global _proc
    stop()
    with _lock:
        p = _proc = subprocess.Popen([shutil.which("cloudflared"), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                     text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    host, up = [], threading.Event()

    def read() -> None:
        for line in p.stderr:   # 끝까지 읽어야 cloudflared가 멈추지 않는다
            if not host and (m := re.search(r"https://([a-z0-9-]+\.trycloudflare\.com)", line)) and "api." not in m[1]:
                host.append(m[1])
            if host and "Registered tunnel connection" in line:
                up.set()
        up.set()
    threading.Thread(target=read, daemon=True).start()
    if not up.wait(wait) or not host or p.poll() is not None:
        stop()
        raise RuntimeError("외부 주소를 열지 못했습니다. 인터넷 연결을 확인하고 다시 눌러 주세요.")
    return host[0]


def stop() -> None:
    global _proc
    with _lock:
        p, _proc = _proc, None
    if p and p.poll() is None:
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()


def alive() -> bool:
    return _proc is not None and _proc.poll() is None


atexit.register(stop)
