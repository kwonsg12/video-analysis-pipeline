"""⑤ 장면별 분석 (비전 모델 + 구간 자막).

openai 모드: gpt-4o Vision / local 모드: Ollama VLM (config.ANALYZE_MODEL).
이미지 전달 방식이 OpenAI 호환이라 호출 코드는 동일하다.
"""
from __future__ import annotations

import base64

from openai import OpenAI

from . import config
from .gpt_utils import chat_json
from .srt_utils import Block, subtitles_for_range

_SYSTEM = (
    "당신은 영상 장면 분석가입니다. 한 장면의 대표 이미지와 그 장면 구간의 자막을 받습니다. "
    "이미지를 우선으로, 자막을 보조 맥락으로 사용해 장면을 분석하세요. "
    '반드시 다음 JSON만 출력: '
    '{"description": "장면 시각 설명(1~2문장)", "tags": ["키워드", ...], '
    '"mood": "분위기 한 단어", "on_screen_text": "화면 내 글자(없으면 빈 문자열)"}'
)


def _encode_image(path: str) -> str:
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def analyze_scene(client: OpenAI, scene: dict, subtitle: str) -> dict:
    b64 = _encode_image(scene["keyframe"])
    user_content = [
        {
            "type": "text",
            "text": f"장면 구간 자막: {subtitle or '(없음)'}",
        },
        {
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
        },
    ]
    data = chat_json(client, config.ANALYZE_MODEL, [
        {"role": "system", "content": _SYSTEM},
        {"role": "user", "content": user_content},
    ])
    if data is None:
        # 재시도까지 실패한 경우에도 파이프라인이 중단되지 않도록 폴백
        return {"description": "", "tags": [], "mood": "", "on_screen_text": ""}
    return data


def analyze_scenes(
    client: OpenAI, scenes: list[dict], corrected_blocks: list[Block], progress_cb=None
) -> list[dict]:
    """모든 장면을 분석해 각 장면에 'subtitle'과 'analysis'를 채운 리스트를 반환한다."""
    results: list[dict] = []
    total = len(scenes)
    for i, scene in enumerate(scenes, start=1):
        subtitle = subtitles_for_range(corrected_blocks, scene["start_sec"], scene["end_sec"])
        analysis = analyze_scene(client, scene, subtitle)
        enriched = dict(scene)
        enriched["subtitle"] = subtitle
        enriched["analysis"] = analysis
        results.append(enriched)
        if progress_cb:
            progress_cb(i, total)
    return results
