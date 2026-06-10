"""6단계 파이프라인 오케스트레이션."""
from __future__ import annotations

import os

from . import analyze, audio, config, correct, metadata, scenes, transcribe
from .ffmpeg_utils import ensure_ffmpeg, probe_duration
from .srt_utils import parse_srt

# (step_key, 표시 이름) — 진행률 계산용
STEPS = [
    ("audio", "① 오디오 추출"),
    ("transcribe", "② Whisper 자막"),
    ("correct", "③ 자막 교정"),
    ("scenes", "④ 장면 감지"),
    ("analyze", "⑤ 장면별 분석"),
    ("metadata", "⑥ 메타데이터 통합"),
]


def run(video_path: str, job_dir: str, progress_cb=None) -> dict:
    """파이프라인을 실행하고 결과 파일 경로를 반환한다.

    progress_cb(step_index, total_steps, label, detail) 형태로 진행상황을 보고한다.
    """
    def report(idx: int, detail: str = ""):
        if progress_cb:
            progress_cb(idx, len(STEPS), STEPS[idx][1], detail)

    ensure_ffmpeg()
    if not config.is_local() and not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY가 설정되지 않았습니다 (.env 확인).")

    # openai 모드: api.openai.com / local 모드: Ollama(OpenAI 호환). 교정·분석 공용.
    client = config.make_chat_client()
    os.makedirs(job_dir, exist_ok=True)
    scenes_dir = os.path.join(job_dir, "scenes")

    # ① 오디오 추출
    report(0)
    audio_path = audio.extract_audio(video_path, os.path.join(job_dir, "audio.wav"))
    duration = probe_duration(video_path)

    # ② Whisper 자막
    report(1)
    original_srt = transcribe.transcribe(client, audio_path, job_dir)
    original_path = os.path.join(job_dir, "original.srt")
    with open(original_path, "w", encoding="utf-8") as f:
        f.write(original_srt)

    # ③ 자막 교정 (타임코드 불변)
    report(2)
    corrected_srt = correct.correct_srt(client, original_srt)
    corrected_path = os.path.join(job_dir, "corrected.srt")
    with open(corrected_path, "w", encoding="utf-8") as f:
        f.write(corrected_srt)
    corrected_blocks = parse_srt(corrected_srt)

    # ④ 장면 감지
    report(3)
    scene_list = scenes.detect_scenes(video_path, scenes_dir)

    # ⑤ 장면별 분석
    report(4, f"0/{len(scene_list)}")
    enriched = analyze.analyze_scenes(
        client, scene_list, corrected_blocks,
        progress_cb=lambda i, t: report(4, f"{i}/{t}"),
    )

    # ⑥ 메타데이터 통합
    report(5)
    metadata_path = os.path.join(job_dir, "metadata.json")
    metadata.build_metadata(
        os.path.basename(video_path), duration, enriched, metadata_path
    )

    return {
        "original_srt": original_path,
        "corrected_srt": corrected_path,
        "metadata": metadata_path,
        "scene_count": len(scene_list),
    }
