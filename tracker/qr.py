"""A very small QR code writer: text up to 53 bytes, version 3 (29 x 29), error correction L, one fixed mask.
Enough for the address shown by "Open on your phone", without any extra package."""

SIZE, DATA, ECC = 29, 55, 15
MASK = 0  # (row + column) % 2 == 0


def _ecc(data):
    exp, log, x = [0] * 512, [0] * 256, 1
    for i in range(255):
        exp[i], log[x] = x, i
        x = (x << 1) ^ (0x11D if x & 0x80 else 0)
    for i in range(255, 512):
        exp[i] = exp[i - 255]
    gen = [1]
    for i in range(ECC):
        nxt = gen + [0]
        for j, c in enumerate(gen):
            if c:
                nxt[j + 1] ^= exp[log[c] + i]
        gen = nxt
    rest = list(data) + [0] * ECC
    for i in range(len(data)):
        lead = rest[i]
        if lead:
            for j, c in enumerate(gen):
                if c:
                    rest[i + j] ^= exp[log[lead] + log[c]]
    return rest[len(data):]


def matrix(text):
    """The code as a list of rows of 0 / 1 (1 = dark), without the white border."""
    raw = text.encode("utf-8")
    if len(raw) > DATA - 2:
        raise ValueError("too long for this QR code")
    bits = "0100" + format(len(raw), "08b") + "".join(format(b, "08b") for b in raw) + "0000"
    data = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    data += [(0xEC, 0x11)[i % 2] for i in range(DATA - len(data))]
    stream = "".join(format(b, "08b") for b in data + _ecc(data)) + "0" * 7

    grid = [[None] * SIZE for _ in range(SIZE)]
    for top, left in ((0, 0), (0, SIZE - 7), (SIZE - 7, 0)):  # three corner squares and their white margin
        for r in range(-1, 8):
            for c in range(-1, 8):
                if 0 <= top + r < SIZE and 0 <= left + c < SIZE:
                    ring = max(abs(r - 3), abs(c - 3))
                    grid[top + r][left + c] = int(ring != 2 and ring != 4)
    for r in range(20, 25):  # the small alignment square
        for c in range(20, 25):
            grid[r][c] = int(max(abs(r - 22), abs(c - 22)) != 1)
    for i in range(8, SIZE - 8):
        grid[6][i] = grid[i][6] = (i + 1) % 2
    grid[SIZE - 8][8] = 1

    fmt = (0b01 << 3) | MASK  # level L
    rem = fmt << 10
    for i in range(4, -1, -1):
        if rem >> (i + 10) & 1:
            rem ^= 0x537 << i
    fmt = ((fmt << 10) | rem) ^ 0x5412
    bit = lambda i: fmt >> i & 1  # noqa: E731
    for i in range(6):
        grid[i][8] = bit(i)
        grid[8][5 - i] = bit(9 + i)
    grid[7][8], grid[8][8], grid[8][7] = bit(6), bit(7), bit(8)
    for i in range(8):
        grid[8][SIZE - 1 - i] = bit(i)
    for i in range(8, 15):
        grid[SIZE - 15 + i][8] = bit(i)

    k, up, col = 0, True, SIZE - 1
    while col > 0:
        if col == 6:
            col -= 1
        for r in (range(SIZE - 1, -1, -1) if up else range(SIZE)):
            for c in (col, col - 1):
                if grid[r][c] is None:
                    grid[r][c] = int(stream[k]) ^ int((r + c) % 2 == 0)
                    k += 1
        up, col = not up, col - 2
    return grid
