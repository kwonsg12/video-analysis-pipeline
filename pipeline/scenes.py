"""④ 장면 감지 + 키프레임 추출 (PySceneDetect)."""
from __future__ import annotations

import os

from scenedetect import ContentDetector, detect

from .ffmpeg_utils import extract_frame, probe_duration
from .srt_utils import seconds_to_timecode


def detect_scenes(video_path: str, scenes_dir: str, threshold: float = 27.0) -> list[dict]:
    """장면을 감지하고 각 장면의 중간 키프레임을 추출한다.

    반환: [{scene_id, start, end, start_sec, end_sec, keyframe}] (start/end는 SRT 타임코드)
    """
    os.makedirs(scenes_dir, exist_ok=True)
    scene_list = detect(video_path, ContentDetector(threshold=threshold))

    # 컷이 전혀 없으면 영상 전체를 하나의 장면으로 처리
    if not scene_list:
        duration = probe_duration(video_path)
        spans = [(0.0, duration)]
    else:
        spans = [(s.get_seconds(), e.get_seconds()) for s, e in scene_list]

    scenes: list[dict] = []
    for i, (start_sec, end_sec) in enumerate(spans, start=1):
        mid = (start_sec + end_sec) / 2.0
        keyframe = os.path.join(scenes_dir, f"keyframe_{i}.jpg")
        extract_frame(video_path, mid, keyframe)
        scenes.append({
            "scene_id": i,
            "start": seconds_to_timecode(start_sec),
            "end": seconds_to_timecode(end_sec),
            "start_sec": round(start_sec, 3),
            "end_sec": round(end_sec, 3),
            "keyframe": keyframe,
        })
    return scenes
