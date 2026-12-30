"""QR 코드 그림(SVG). 접속 키가 든 주소를 다른 사이트나 도구에 넘기지 않으려고 직접 만든다.
버전 5, 오류 복원 L 하나만 쓴다(106바이트까지). 한 덩어리라 계산이 간단하다."""
N, DATA, EC = 37, 108, 26


def _field():
    exp, x = [], 1
    for _ in range(255):
        exp.append(x)
        x = x << 1 ^ (0x11D if x & 0x80 else 0)
    return exp, {v: i for i, v in enumerate(exp)}


EXP, LOG = _field()


def _mul(a: int, b: int) -> int:
    return EXP[(LOG[a] + LOG[b]) % 255] if a and b else 0


def _codewords(text: str) -> list[int]:
    raw = text.encode()
    if len(raw) > DATA - 2:
        raise ValueError("QR에 담기에는 주소가 길다")
    bits = f"0100{len(raw):08b}" + "".join(f"{b:08b}" for b in raw) + "0000"
    data = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    data += [(0xEC, 0x11)[i % 2] for i in range(DATA - len(data))]
    gen = [1]
    for i in range(EC):   # (x - 2^0)(x - 2^1)…
        gen = [a ^ _mul(b, EXP[i]) for a, b in zip(gen + [0], [0] + gen)]
    rest = data + [0] * EC
    for i in range(DATA):
        k = rest[i]
        for j, g in enumerate(gen):
            rest[i + j] ^= _mul(g, k)
    return data + rest[DATA:]


def matrix(text: str) -> list[list[bool]]:
    m = [[None] * N for _ in range(N)]

    def put(r, c, v):
        if 0 <= r < N and 0 <= c < N:
            m[r][c] = bool(v)
    for r0, c0 in ((0, 0), (0, N - 7), (N - 7, 0)):   # 모서리 세 곳의 큰 네모와 그 둘레
        for r in range(-1, 8):
            for c in range(-1, 8):
                put(r0 + r, c0 + c, 0 <= r <= 6 and 0 <= c <= 6 and (r in (0, 6) or c in (0, 6) or 2 <= r <= 4 and 2 <= c <= 4))
    for r in range(-2, 3):
        for c in range(-2, 3):
            put(30 + r, 30 + c, max(abs(r), abs(c)) != 1)
    for i in range(8, N - 8):
        put(6, i, i % 2 == 0), put(i, 6, i % 2 == 0)
    form = 0b01000 << 10   # 오류 복원 L, 가림 무늬 0
    left = form
    for i in range(14, 9, -1):
        if left >> i & 1:
            left ^= 0x537 << i - 10
    form = (form | left) ^ 0x5412
    one = [(8, c) for c in (0, 1, 2, 3, 4, 5, 7, 8)] + [(r, 8) for r in (7, 5, 4, 3, 2, 1, 0)]
    two = [(N - 1 - i, 8) for i in range(7)] + [(8, N - 8 + i) for i in range(8)]
    for i in range(15):
        for r, c in (one[i], two[i]):
            put(r, c, form >> 14 - i & 1)
    put(N - 8, 8, 1)
    bits = iter("".join(f"{b:08b}" for b in _codewords(text)))
    up = True
    for right in (*range(N - 1, 6, -2), *range(5, 0, -2)):
        for r in (range(N - 1, -1, -1) if up else range(N)):
            for c in (right, right - 1):
                if m[r][c] is None:
                    m[r][c] = (next(bits, "0") == "1") ^ ((r + c) % 2 == 0)
        up = not up
    return m


def svg(text: str) -> str:
    d = "".join(f"M{c + 4} {r + 4}h1v1h-1z" for r, row in enumerate(matrix(text)) for c, v in enumerate(row) if v)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {N + 8} {N + 8}" shape-rendering="crispEdges" role="img" aria-label="휴대폰으로 여는 QR 코드"><path fill="#fff" d="M0 0h{N + 8}v{N + 8}H0z"/><path d="{d}"/></svg>'
