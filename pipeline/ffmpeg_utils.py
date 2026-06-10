"""ffmpeg / ffprobe 호출 래퍼."""
from __future__ import annotations

import json
import os
import shutil
import subprocess


class FFmpegNotFound(RuntimeError):
    pass


def ensure_ffmpeg() -> None:
    """ffmpeg / ffprobe 설치 여부를 확인한다."""
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise FFmpegNotFound(
                f"'{tool}' 를 찾을 수 없습니다. ffmpeg 설치 후 PATH에 등록하세요."
            )


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )


def probe_duration(path: str) -> float:
    """미디어 길이(초)를 반환한다."""
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "json", path,
    ]
    res = _run(cmd)
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe 실패: {res.stderr.strip()}")
    data = json.loads(res.stdout or "{}")
    return float(data.get("format", {}).get("duration", 0.0))


def extract_frame(video_path: str, time_sec: float, out_path: str) -> str:
    """video_path의 time_sec 지점 프레임 1장을 out_path(jpg)로 저장한다."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-ss", f"{time_sec:.3f}", "-i", video_path,
        "-frames:v", "1", "-q:v", "2", out_path,
    ]
    res = _run(cmd)
    if res.returncode != 0 or not os.path.exists(out_path):
        raise RuntimeError(f"프레임 추출 실패({time_sec:.3f}s): {res.stderr.strip()}")
    return out_path


def extract_audio_segment(
    src_audio: str, start_sec: float, duration_sec: float, out_path: str
) -> str:
    """오디오의 [start, start+duration] 구간을 out_path로 잘라낸다 (분할 전사용)."""
    cmd = [
        "ffmpeg", "-y", "-ss", f"{start_sec:.3f}", "-t", f"{duration_sec:.3f}",
        "-i", src_audio, "-ac", "1", "-ar", "16000", out_path,
    ]
    res = _run(cmd)
    if res.returncode != 0 or not os.path.exists(out_path):
        raise RuntimeError(f"오디오 분할 실패: {res.stderr.strip()}")
    return out_path
