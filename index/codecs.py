"""Variable-byte integers and strings. Shared by the index writer and reader."""


def write_uint(out: bytearray, value: int) -> None:
    """Little-endian groups of 7 bits; the high bit means another byte follows."""
    if value < 0:
        raise ValueError("unsigned integers only")
    while value > 0x7F:
        out.append(value & 0x7F | 0x80)
        value >>= 7
    out.append(value)


def read_uint(buf, pos: int) -> tuple[int, int]:
    """(value, position after it)."""
    value = shift = 0
    while True:
        byte = buf[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, pos
        shift += 7


def write_str(out: bytearray, text: str) -> None:
    data = text.encode("utf-8", "surrogatepass")
    write_uint(out, len(data))
    out += data


def read_str(buf, pos: int) -> tuple[str, int]:
    size, pos = read_uint(buf, pos)
    return bytes(buf[pos:pos + size]).decode("utf-8", "surrogatepass"), pos + size
