"""온라인(OpenAI) / 오프라인(로컬) 제공자 토글 설정.

환경변수 PROVIDER 로 전환:
  - openai : OpenAI 클라우드 (기본값) — 인터넷 필요
  - local  : faster-whisper(전사) + Ollama(교정/분석, OpenAI 호환 API) — 폐쇄망

각 모델/엔드포인트는 환경변수로 개별 override 가능하며, 미지정 시 제공자별 기본값을 쓴다.
"""
from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

PROVIDER = os.getenv("PROVIDER", "openai").strip().lower()
_LOCAL = PROVIDER == "local"

# --- 채팅(교정/분석) 모델명 ---
CORRECT_MODEL = os.getenv("CORRECT_MODEL") or (
    "qwen2.5:7b-instruct" if _LOCAL else "gpt-4o-mini"
)
ANALYZE_MODEL = os.getenv("ANALYZE_MODEL") or (
    "qwen2.5-vl:7b" if _LOCAL else "gpt-4o"
)

# --- 교정/분석용 OpenAI 호환 엔드포인트 ---
# local 기본값은 Ollama. openai면 기본 엔드포인트(None) 사용.
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL") or (
    "http://localhost:11434/v1" if _LOCAL else None
)
# openai 모드: .env의 실제 키. local 모드: 더미("ollama") 허용.
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY") or ("ollama" if _LOCAL else None)

# --- 전사(②) 설정 ---
# openai 모드: whisper-1 API. local 모드: faster-whisper.
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "large-v3")        # faster-whisper 모델명/경로
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "auto")          # cuda | cpu | auto
WHISPER_COMPUTE = os.getenv("WHISPER_COMPUTE", "default")     # float16 | int8 | int8_float16 | default

# 메타데이터 표기용 전사 라벨
TRANSCRIBE_LABEL = f"faster-whisper/{WHISPER_MODEL}" if _LOCAL else "whisper-1"


def is_local() -> bool:
    return _LOCAL


def make_chat_client():
    """교정/분석용 OpenAI 호환 클라이언트 생성.

    online → api.openai.com / local → Ollama(localhost). 호출 코드는 동일하게 사용.
    """
    from openai import OpenAI

    kwargs: dict = {}
    if OPENAI_BASE_URL:
        kwargs["base_url"] = OPENAI_BASE_URL
    if OPENAI_API_KEY:
        kwargs["api_key"] = OPENAI_API_KEY
    return OpenAI(**kwargs)
