"""Parse timed caption bounds for WebVTT downloads and SubRip playback."""

import math
import re

_VTT_TIME = re.compile(r"(?:(\d{2,}):)?([0-5]\d):([0-5]\d)\.(\d{3})", re.ASCII)
_SRT_TIME = re.compile(r"(?:(\d+):)?([0-5]?\d):([0-5]\d)(?:[.,](\d{1,3}))?", re.ASCII)
_SETTING = re.compile(r"[A-Za-z][\w-]*:\S+", re.ASCII)


def parse_cue_timing(line: str, *, webvtt: bool = False) -> tuple[float, float] | None:
    """Return ordered seconds or skip this cue without losing its neighbors."""
    left, arrow, right = line.partition("-->")
    if not arrow or "-->" in right:
        return None
    if webvtt:
        if not left.endswith((" ", "\t")) or not right.startswith((" ", "\t")):
            return None
        if len(left.split()) != 1:
            return None

    pattern = _VTT_TIME if webvtt else _SRT_TIME
    bounds = []
    for side in (left, right):
        # Layout settings such as "align:start position:0%" are separate
        # tokens. Their colons do not belong to the timestamp.
        tokens = side.split()
        if not tokens or any(not _SETTING.fullmatch(token) for token in tokens[1:]):
            return None
        match = pattern.fullmatch(tokens[0])
        if not match:
            return None
        hours, minutes, seconds, fraction = match.groups()
        value = float(hours or 0) * 3600 + int(minutes) * 60 + int(seconds)
        value += int((fraction or "").ljust(3, "0")) / 1000
        if not math.isfinite(value):
            return None
        bounds.append(value)
    start, end = bounds
    return (start, end) if start < end else None
