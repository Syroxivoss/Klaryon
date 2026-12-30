"""Limited masking of common contact strings in extracted text."""

from collections.abc import Callable, Iterator
from heapq import merge
from ipaddress import AddressValueError, IPv6Address
import re


_EMAIL = re.compile(
    r"(?<![\w.+-])[\w.+-](?:[\w.+-]|['’%](?=\w)){0,63}"
    r"@[\w-]{1,63}(?:\.[\w-]{1,63}){1,6}\b"
)
# A full stop can abut an address after HTML nodes are joined. Do not
# start halfway through a longer number or directly after a numeric field.
_IPV4 = re.compile(r"(?<!\d)(?<!\d\.)(?:\d{1,3}\.){3}\d{1,3}(?!\d)")
_HOST = (r"[0-9a-fA-F]{0,4}:[0-9a-fA-F:]{1,38}(?:\.[0-9]{1,3}){0,3}"
         r"(?:%[\w-]{1,64}(?:\.[\w-]{1,16}){0,3})?")
_IPV6 = re.compile(
    rf"\[(?P<host>{_HOST})\]|"
    r"(?:(?<![\w:\[])|(?<=[^0-9a-fA-F:]:)|(?i:(?<=\bipv6:)))"
    rf"(?P<plain>{_HOST})(?![\w:]|\.\d)"
)


# Only the matching view omits formatting controls. Word joiners can be
# significant in prose and source code, so preserve the original spelling.
_CONTROLS = "\u00ad\u200b\u200c\u200d\u200e\u200f\u2060\ufeff"
_IGNORED = re.compile(f"[{_CONTROLS}]")
_SPECIAL = re.compile(f"[{_CONTROLS}\uff01-\uff5e]")
_WIDTH = {i: i - 0xFEE0 for i in range(0xFF01, 0xFF5F)}
_FOLD = {**_WIDTH, **dict.fromkeys(map(ord, _CONTROLS))}
_Span = tuple[int, int, str]
_Replacement = Callable[[re.Match[str]], str | None]


def _address6(match: re.Match[str]) -> str | None:
    raw = (match["host"] or match["plain"]).partition("%")[0]
    suffix = ""
    if match["plain"] and raw.endswith(":") and not raw.endswith("::"):
        raw = raw[:-1]
        suffix = ":"
    colons = raw.count(":")
    if raw == "::" or ("::" not in raw and colons < 6):
        return None
    # Short pairs such as a::b and slices such as values[::1] are ambiguous.
    if colons < 6 and not any(c.isdigit() for c in raw):
        return None
    if colons == 2:
        if len(raw.partition(":")[0]) < 4 and raw != "::1":
            return None
        if match.start():
            before = match.start() - 1
            while before >= 0 and match.string[before] in _CONTROLS:
                before -= 1
            if before >= 0:
                prev = match.string[before]
                if match["host"] and (prev.isalnum() or prev in "_]"):
                    return None
                if match["plain"] and prev == "[":
                    return None
    try:
        IPv6Address(raw)
    except AddressValueError:
        return None
    return "[IP]" + suffix


def _address4(match: re.Match[str]) -> str | None:
    return "[IP]" if all(int(s) < 256 for s in match[0].split(".")) else None


def _spans(text: str, pattern: re.Pattern[str], replacement: _Replacement) -> Iterator[_Span]:
    for match in pattern.finditer(text):
        if value := replacement(match):
            # Preserve a trailing colon in its original width and position.
            if value == "[IP]:":
                yield match.start(), match.end() - 1, "[IP]"
            else:
                yield match.start(), match.end(), value


def _original_positions(text: str, spans: Iterator[_Span]) -> Iterator[_Span]:
    """Map back in one forward pass without allocating an index per character."""
    ignored = (m.start() for m in _IGNORED.finditer(text))
    skip = next(ignored, len(text))
    offset = 0
    for left, right, value in spans:
        while skip <= left + offset:
            offset += 1
            skip = next(ignored, len(text))
        start = left + offset
        while skip < right + offset:
            offset += 1
            skip = next(ignored, len(text))
        yield start, right + offset, value


def _resolve(joined: Iterator[_Span], separate: Iterator[_Span]) -> Iterator[_Span]:
    """Prefer a complete joined address unless it cuts into a separate one."""
    current = next(separate, None)
    for left, right, value in joined:
        while current and current[1] <= left:
            yield current
            current = next(separate, None)
        if current is None or current[0] >= right:
            yield left, right, value
        elif left <= current[0] and current[1] <= right:
            covered = current
            current = next(separate, None)
            if current and current[0] < right:
                # Prefer separate contacts unless a complete IP contains
                # both fragments of a split IPv4-mapped IPv6 address.
                if current[1] > right or not (value == covered[2] == current[2] == "[IP]"):
                    yield covered
                    continue
                second = current
                current = next(separate, None)
                if current and current[0] < right:
                    yield covered
                    yield second
                    continue
            yield left, right, value
    if current:
        yield current
    yield from separate


def _candidates(view: str) -> Iterator[_Span]:
    """Find complete addresses before resolving overlapping spellings."""
    streams = []
    if "@" in view:
        streams.append(_spans(view, _EMAIL, lambda _: "[EMAIL]"))
    if "::" in view or view.count(":") >= 6:
        streams.append(_spans(view, _IPV6, _address6))
    if view.count(".") >= 3:
        streams.append(_spans(view, _IPV4, _address4))
    end = 0
    for left, right, value in merge(*streams, key=lambda row: row[0]):
        # An IPv4 suffix can already belong to a complete IPv6 match.
        if left >= end:
            yield left, right, value
            end = right


def _formatted(text: str) -> tuple[str, int]:
    view = text.translate(_FOLD)
    spans = _candidates(view)
    if len(view) != len(text):
        separate = _candidates(text.translate(_WIDTH))
        spans = _resolve(_original_positions(text, spans), separate)
    start = count = 0
    parts = []
    for left, right, value in spans:
        parts.extend((text[start:left], value))
        start = right
        count += 1
    if not count:
        return text, 0
    parts.append(text[start:])
    return "".join(parts), count


def mask(text: str) -> tuple[str, int]:
    """Replace recognized contacts and count occurrences. Coverage is partial."""
    if not text.isascii() and ("@" in text or ":" in text or text.count(".") >= 3
                               or "＠" in text or "：" in text or "．" in text):
        if _SPECIAL.search(text):
            return _formatted(text)

    n = 0
    if "@" in text:
        text, n = _EMAIL.subn("[EMAIL]", text)
    if ":" in text and ("::" in text or text.count(":") >= 6):
        def ipv6(m: re.Match[str]) -> str:
            nonlocal n
            if replacement := _address6(m):
                n += 1
                return replacement
            return m[0]

        # Handle an IPv4 suffix as part of its complete IPv6 address.
        text = _IPV6.sub(ipv6, text)
    if text.count(".") < 3:
        return text, n

    def ipv4(m: re.Match[str]) -> str:
        nonlocal n
        if replacement := _address4(m):
            n += 1
            return replacement
        return m[0]

    return _IPV4.sub(ipv4, text), n
