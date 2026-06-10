"""SRT 파싱/직렬화 및 타임코드 보존 유틸.

타임코드 수정 금지 제약을 위해, 블록의 start/end는 항상 원본 문자열을
그대로 보존한다. 교정 단계는 text 필드만 교체하고 타임코드는 손대지 않는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# 00:00:01,234 --> 00:00:05,678
_TIMELINE = re.compile(
    r"(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})"
)


@dataclass
class Block:
    index: int
    start: str  # "HH:MM:SS,mmm" (원본 그대로 보존)
    end: str
    text: str   # 여러 줄 가능 (\n 포함)


def parse_srt(content: str) -> list[Block]:
    """SRT 텍스트를 Block 리스트로 파싱한다."""
    blocks: list[Block] = []
    # 빈 줄(여러 개 포함)로 블록 분리
    raw_blocks = re.split(r"\r?\n\r?\n+", content.strip())
    for raw in raw_blocks:
        lines = raw.splitlines()
        if not lines:
            continue
        # 첫 줄이 인덱스 숫자가 아닐 수도 있으므로 타임라인을 탐색
        idx_line = lines[0].strip()
        m = None
        tl_pos = None
        for i, line in enumerate(lines):
            mm = _TIMELINE.search(line)
            if mm:
                m = mm
                tl_pos = i
                break
        if m is None:
            continue
        try:
            index = int(idx_line)
        except ValueError:
            index = len(blocks) + 1
        text = "\n".join(lines[tl_pos + 1:]).strip()
        blocks.append(Block(index=index, start=m.group(1), end=m.group(2), text=text))
    return blocks


def serialize_srt(blocks: list[Block]) -> str:
    """Block 리스트를 SRT 텍스트로 직렬화한다."""
    parts: list[str] = []
    for b in blocks:
        parts.append(f"{b.index}\n{b.start} --> {b.end}\n{b.text}")
    return "\n\n".join(parts) + "\n"


def timecode_to_seconds(tc: str) -> float:
    """'HH:MM:SS,mmm' -> 초(float)."""
    hh, mm, rest = tc.split(":")
    ss, ms = rest.split(",")
    return int(hh) * 3600 + int(mm) * 60 + int(ss) + int(ms) / 1000.0


def seconds_to_timecode(seconds: float) -> str:
    """초(float) -> 'HH:MM:SS,mmm'. (분할 전사 병합 시 오프셋 가산용)"""
    if seconds < 0:
        seconds = 0.0
    ms = int(round(seconds * 1000))
    hh, ms = divmod(ms, 3600_000)
    mm, ms = divmod(ms, 60_000)
    ss, ms = divmod(ms, 1000)
    return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"


def assert_timecodes_unchanged(before: list[Block], after: list[Block]) -> None:
    """교정 전/후 블록 수와 모든 타임코드가 동일한지 검증한다.

    타임코드 수정 금지 제약을 코드로 보증한다. 위반 시 ValueError.
    """
    if len(before) != len(after):
        raise ValueError(
            f"블록 수가 변경됨: {len(before)} -> {len(after)} (타임코드 보존 위반)"
        )
    for b, a in zip(before, after):
        if b.start != a.start or b.end != a.end:
            raise ValueError(
                f"타임코드가 변경됨 (블록 {b.index}): "
                f"{b.start}-->{b.end} vs {a.start}-->{a.end}"
            )


def subtitles_for_range(blocks: list[Block], start_sec: float, end_sec: float) -> str:
    """[start_sec, end_sec] 구간과 겹치는 자막 블록 텍스트를 결합한다.

    장면별 분석에서 해당 장면 시간대의 발화 맥락을 제공하는 데 사용.
    """
    out: list[str] = []
    for b in blocks:
        b_start = timecode_to_seconds(b.start)
        b_end = timecode_to_seconds(b.end)
        # 구간 겹침 판정
        if b_start < end_sec and b_end > start_sec:
            if b.text:
                out.append(b.text.replace("\n", " ").strip())
    return " ".join(out).strip()
