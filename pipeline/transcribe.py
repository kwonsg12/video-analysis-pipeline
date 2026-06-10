"""② Whisper 자막 전사.

제공자(config.PROVIDER)에 따라 분기한다:
  - openai : whisper-1 API. 25MB 제한 초과 시 시간 단위로 분할 전사 후
             각 청크 타임코드에 시작 오프셋을 가산해 병합한다.
             (오프셋 가산은 분할 보정이며 자막 본문 교정과는 무관.)
  - local  : faster-whisper. 로컬 추론이라 크기 제한이 없어 분할이 필요 없다.
"""
from __future__ import annotations

import os

from openai import OpenAI

from . import config
from .ffmpeg_utils import extract_audio_segment, probe_duration
from .srt_utils import (
    Block,
    parse_srt,
    seconds_to_timecode,
    serialize_srt,
    timecode_to_seconds,
)

MODEL = "whisper-1"  # openai 모드 전사 모델
SIZE_LIMIT_MB = 24.0  # 25MB 제한에 여유


def _transcribe_file(client: OpenAI, audio_path: str) -> str:
    with open(audio_path, "rb") as f:
        return client.audio.transcriptions.create(
            model=MODEL, file=f, response_format="srt"
        )


def _shift_blocks(blocks: list[Block], offset_sec: float, start_index: int) -> list[Block]:
    shifted: list[Block] = []
    for i, b in enumerate(blocks):
        new_start = seconds_to_timecode(timecode_to_seconds(b.start) + offset_sec)
        new_end = seconds_to_timecode(timecode_to_seconds(b.end) + offset_sec)
        shifted.append(
            Block(index=start_index + i, start=new_start, end=new_end, text=b.text)
        )
    return shifted


def _transcribe_local(audio_path: str) -> str:
    """faster-whisper로 로컬 전사 (폐쇄망). import는 local 모드에서만 수행."""
    from faster_whisper import WhisperModel

    model = WhisperModel(
        config.WHISPER_MODEL,
        device=config.WHISPER_DEVICE,
        compute_type=config.WHISPER_COMPUTE,
    )
    segments, _info = model.transcribe(audio_path)
    blocks: list[Block] = []
    for i, seg in enumerate(segments, start=1):
        blocks.append(Block(
            index=i,
            start=seconds_to_timecode(seg.start),
            end=seconds_to_timecode(seg.end),
            text=seg.text.strip(),
        ))
    return serialize_srt(blocks)


def transcribe(client: OpenAI, audio_path: str, work_dir: str) -> str:
    """오디오를 전사해 SRT 문자열을 반환한다."""
    if config.is_local():
        return _transcribe_local(audio_path)

    size_mb = os.path.getsize(audio_path) / (1024 * 1024)
    if size_mb <= SIZE_LIMIT_MB:
        return _transcribe_file(client, audio_path)

    # 25MB 초과 → 분할 전사
    total = probe_duration(audio_path)
    # 크기 비례로 청크 길이 산정 (여유 위해 0.9배)
    chunk_sec = max(60.0, total * (SIZE_LIMIT_MB / size_mb) * 0.9)

    merged: list[Block] = []
    start = 0.0
    chunk_idx = 0
    while start < total:
        seg_path = os.path.join(work_dir, f"chunk_{chunk_idx}.wav")
        dur = min(chunk_sec, total - start)
        extract_audio_segment(audio_path, start, dur, seg_path)
        srt = _transcribe_file(client, seg_path)
        blocks = parse_srt(srt)
        merged.extend(_shift_blocks(blocks, start, len(merged) + 1))
        os.remove(seg_path)
        start += chunk_sec
        chunk_idx += 1

    return serialize_srt(merged)
