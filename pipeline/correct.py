"""③ GPT 자막 교정 (타임코드 불변).

원본 SRT를 블록으로 파싱한 뒤 텍스트만 GPT에 전달해 교정한다.
타임코드는 원본 블록 값을 그대로 재사용하며, 교정 후 검증으로 불변을 보장한다.
"""
from __future__ import annotations

import json

from openai import OpenAI

from . import config
from .gpt_utils import chat_json
from .srt_utils import (
    Block,
    assert_timecodes_unchanged,
    parse_srt,
    serialize_srt,
)

BATCH = 40  # 한 번에 교정할 블록 수

_SYSTEM = (
    "당신은 자막 교정 전문가입니다. 입력은 자막 텍스트 배열(JSON)입니다. "
    "각 항목의 오타, 띄어쓰기, 문장부호만 자연스럽게 교정하세요. "
    "규칙: (1) 의미 변경/요약/번역 금지 (2) 항목 개수와 순서를 그대로 유지 "
    "(3) 빈 문자열은 빈 문자열로 유지 (4) 타임코드는 입력에 없으며 생성하지 마세요. "
    '반드시 {"texts": [...]} 형태의 JSON만 출력하세요.'
)


def _correct_batch(client: OpenAI, texts: list[str]) -> list[str]:
    data = chat_json(client, config.CORRECT_MODEL, [
        {"role": "system", "content": _SYSTEM},
        {"role": "user", "content": json.dumps({"texts": texts}, ensure_ascii=False)},
    ])
    out = data.get("texts", []) if isinstance(data, dict) else []
    if not isinstance(out, list) or len(out) != len(texts):
        # 길이 불일치 시 원본 유지 (타임코드/구조 보존 우선)
        return texts
    return [str(t) for t in out]


def correct_srt(client: OpenAI, srt_text: str) -> str:
    """SRT를 교정해 새 SRT 문자열을 반환한다. 타임코드는 보존된다."""
    blocks = parse_srt(srt_text)
    corrected_texts: list[str] = []
    for i in range(0, len(blocks), BATCH):
        batch_texts = [b.text for b in blocks[i:i + BATCH]]
        corrected_texts.extend(_correct_batch(client, batch_texts))

    corrected_blocks = [
        Block(index=b.index, start=b.start, end=b.end, text=corrected_texts[i])
        for i, b in enumerate(blocks)
    ]
    # 타임코드 수정 금지 제약 검증
    assert_timecodes_unchanged(blocks, corrected_blocks)
    return serialize_srt(corrected_blocks)
