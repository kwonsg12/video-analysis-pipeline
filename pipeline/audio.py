"""① 오디오 추출."""
from __future__ import annotations

import os
import subprocess

from .ffmpeg_utils import _run


def extract_audio(video_path: str, out_path: str) -> str:
    """영상에서 오디오를 추출한다 (16kHz mono WAV — Whisper 권장)."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-vn", "-ac", "1", "-ar", "16000", out_path,
    ]
    res: subprocess.CompletedProcess = _run(cmd)
    if res.returncode != 0 or not os.path.exists(out_path):
        raise RuntimeError(f"오디오 추출 실패: {res.stderr.strip()}")
    return out_path
