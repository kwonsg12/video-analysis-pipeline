"""GPT JSON 호출 공용 헬퍼.

OpenAI Chat API는 드물게 finish_reason=stop 이면서 content=None 을 반환한다(일시적).
이 경우 동일 요청을 재시도하면 대개 성공한다. 파싱 실패도 동일하게 재시도한다.
"""
from __future__ import annotations

import json


def chat_json(client, model: str, messages: list, retries: int = 3) -> dict | None:
    """response_format=json_object 로 호출해 dict를 반환한다.

    content가 None이거나 JSON 파싱에 실패하면 재시도한다.
    모든 시도가 실패하면 None을 반환한다(호출 측에서 폴백 처리).
    """
    for _ in range(retries):
        resp = client.chat.completions.create(
            model=model,
            response_format={"type": "json_object"},
            messages=messages,
        )
        content = resp.choices[0].message.content
        if content:
            try:
                return json.loads(content)
            except json.JSONDecodeError:
                pass
    return None
