import json
import re
from typing import Any

_NEXT_F_PUSH_MARKER = "self.__next_f.push("
_FLIGHT_TEXT_HEADER_RE = re.compile(rb"([0-9a-fA-F]+):T([0-9a-fA-F]+),")


def extract_flight_stream(html: str) -> str:
    # Next.js App Router serializes Server Component payloads into one or more
    # `self.__next_f.push([1, "..."])` calls; decoding via raw_decode avoids
    # brittle regexes over escaped quotes inside large HTML documents.
    decoder = json.JSONDecoder()
    chunks: list[str] = []
    pos = 0
    while True:
        idx = html.find(_NEXT_F_PUSH_MARKER, pos)
        if idx == -1:
            break
        start = idx + len(_NEXT_F_PUSH_MARKER)
        try:
            payload, end = decoder.raw_decode(html, start)
        except json.JSONDecodeError:
            pos = start
            continue
        if (
            isinstance(payload, list)
            and len(payload) >= 2
            and payload[0] == 1
            and isinstance(payload[1], str)
        ):
            chunks.append(payload[1])
        pos = end
    return "".join(chunks)


def parse_flight_text_chunks(flight_stream: str) -> dict[str, str]:
    # React Flight hoists long strings into length-prefixed UTF-8 rows
    # (`<hex_id>:T<hex_byte_len>,<bytes>`) with no trailing newline delimiter.
    raw = flight_stream.encode("utf-8")
    text_chunks: dict[str, str] = {}
    pos = 0
    length = len(raw)

    while pos < length:
        header_match = _FLIGHT_TEXT_HEADER_RE.match(raw, pos)
        if header_match:
            chunk_id = header_match.group(1).decode("ascii")
            byte_len = int(header_match.group(2), 16)
            data_start = header_match.end()
            data_end = data_start + byte_len
            if data_end > length:
                break
            text_chunks[chunk_id] = raw[data_start:data_end].decode(
                "utf-8", errors="replace"
            )
            pos = data_end
            continue

        newline = raw.find(b"\n", pos)
        if newline == -1:
            break
        pos = newline + 1

    return text_chunks


def resolve_flight_str(value: Any, text_chunks: dict[str, str]) -> str:
    if not isinstance(value, str):
        return ""
    if value.startswith("$$"):
        return value[1:]
    if value.startswith("$"):
        resolved = text_chunks.get(value[1:])
        if resolved is not None:
            return resolved
    return value
