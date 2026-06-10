"""⑥ 메타데이터 통합."""
from __future__ import annotations

import json
import os

from . import config


def build_metadata(
    filename: str, duration: float, scenes: list[dict], out_path: str
) -> dict:
    """장면 분석 결과를 최종 metadata.json 구조로 통합해 저장한다."""
    meta = {
        "source": {
            "filename": filename,
            "duration": round(duration, 3),
        },
        "provider": config.PROVIDER,
        "models": {
            "transcribe": config.TRANSCRIBE_LABEL,
            "correct": config.CORRECT_MODEL,
            "analyze": config.ANALYZE_MODEL,
        },
        "scene_count": len(scenes),
        "scenes": [
            {
                "scene_id": s["scene_id"],
                "start": s["start"],
                "end": s["end"],
                "subtitle": s.get("subtitle", ""),
                "analysis": s.get("analysis", {}),
                "keyframe": os.path.basename(s["keyframe"]),
            }
            for s in scenes
        ],
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return meta
