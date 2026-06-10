# 영상 자동 분석 파이프라인 — 구현 계획

## Context (왜 만드는가)

영상 파일 1개를 업로드하면 **음성 → 자막 → 자막 교정 → 장면 분할 → 장면별 분석 → 메타데이터 통합**까지
자동으로 수행하는 웹 페이지를 만든다. 결과물은 **원본 SRT / 교정 SRT / 장면 메타데이터 JSON**.

현재 디렉터리(`C:\Users\User\Desktop\hello`)는 무관한 Node 크롤러 + 정적 HTML만 있는 사실상
빈 프로젝트이며, `ffmpeg`·Python 패키지가 아직 설치돼 있지 않다. 따라서 신규(greenfield) Python 프로젝트로 구성한다.

### 핵심 제약
- **타임코드 수정 금지**: 자막 교정(③)·장면 분석(⑤) 어느 단계에서도 SRT 타임스탬프를 변경하지 않는다. GPT는 **텍스트만** 고치고, 타임코드는 파싱한 값을 그대로 재출력한다. 교정 후 검증으로 타임코드 불변을 보장한다.
- **API 키는 `.env`**: `OPENAI_API_KEY`를 `.env`에서 로드(`python-dotenv`). 코드/리포지토리에 키를 하드코딩하지 않으며 `.env`는 `.gitignore`에 추가.

### 기술 선택 (기본값)
| 항목 | 선택 | 이유 |
|---|---|---|
| 음성 전사 (②) | **OpenAI Whisper API (`whisper-1`)** | 설치/GPU 불필요, `.env` 키만으로 동작. 25MB 초과 시 ffmpeg로 분할 후 타임코드 오프셋 보정 |
| 장면 분할 (④) | **PySceneDetect (ContentDetector)** | 콘텐츠 기반 컷 감지, 타임코드 정확 |
| 장면 분석 (⑤) | **키프레임 이미지(gpt-4o Vision) + 해당 구간 자막 텍스트** | 시각 정보 + 발화 맥락을 함께 제공해 정확도 최대화 |
| 자막 교정 (③) | **gpt-4o-mini** | 텍스트 교정은 경량 모델로 충분, 비용 절감 |
| 백엔드/프론트 | **FastAPI + 단일 정적 HTML** | Whisper·PySceneDetect·ffmpeg 모두 Python 친화적, 진행률/비동기 처리 용이 |

---

## 프로젝트 구조

```
hello/
├─ .env                    # OPENAI_API_KEY=sk-... (gitignore)
├─ .env.example            # 키 템플릿 (커밋용)
├─ .gitignore
├─ requirements.txt
├─ app.py                  # FastAPI: 업로드 → 파이프라인 실행 → 결과/다운로드
├─ pipeline/
│  ├─ __init__.py
│  ├─ runner.py            # 6단계 오케스트레이션 + 진행상황 콜백
│  ├─ audio.py             # ① ffmpeg 오디오 추출
│  ├─ transcribe.py        # ② Whisper SRT 생성 (+25MB 분할 처리)
│  ├─ correct.py           # ③ GPT 자막 교정 (타임코드 불변)
│  ├─ scenes.py            # ④ PySceneDetect 장면 분할 + 키프레임 추출
│  ├─ analyze.py           # ⑤ 장면별 GPT Vision 분석
│  ├─ metadata.py          # ⑥ 메타데이터 통합
│  └─ srt_utils.py         # SRT 파싱/직렬화/타임코드 검증
├─ static/
│  └─ index.html           # 업로드 UI + 결과 표시/다운로드
└─ outputs/
   └─ <job_id>/
      ├─ input.mp4
      ├─ audio.wav
      ├─ original.srt       # 출력 ①
      ├─ corrected.srt      # 출력 ②
      ├─ scenes/keyframe_*.jpg
      └─ metadata.json      # 출력 ③ (장면 메타데이터 통합)
```

---

## 단계별 구현 계획

### 0. 환경 셋업 → verify: `pip install` 성공, `ffmpeg -version` 동작
- `requirements.txt`: `fastapi`, `uvicorn[standard]`, `python-multipart`, `python-dotenv`, `openai`, `scenedetect[opencv]`, `opencv-python`
- **사전 요구**: 시스템에 `ffmpeg` 설치 필요(미설치 상태). winget `ffmpeg` 또는 수동 설치 후 PATH 등록. README에 명시.
- `.env.example` 작성, `.env` 로딩은 앱 시작 시 `load_dotenv()`.

### 1. `srt_utils.py` — SRT 공용 유틸 → verify: 파싱→직렬화 라운드트립이 원본과 바이트 동일
- `parse_srt(text) -> list[Block]` : `Block = {index, start, end, text}` (start/end는 문자열 타임코드 그대로 보존)
- `serialize_srt(blocks) -> str`
- `assert_timecodes_unchanged(before, after)` : 블록 수·각 start/end 동일 검증(③ 제약 보증용)

### 2. `audio.py` — ① 오디오 추출 → verify: `audio.wav` 생성, 길이 == 영상 길이
- `extract_audio(video_path) -> wav_path` : `ffmpeg -i input -vn -ac 1 -ar 16000 audio.wav` (Whisper 권장 16kHz mono)

### 3. `transcribe.py` — ② Whisper 자막 → verify: `original.srt`가 유효 SRT, 타임코드 단조 증가
- 25MB 이하: `client.audio.transcriptions.create(model="whisper-1", file=..., response_format="srt")`
- 25MB 초과: ffmpeg로 N분 단위 분할 → 청크별 전사 → **청크 오프셋만큼 타임코드 가산**하여 병합(여기서의 오프셋은 분할 보정이며 본문 교정과 무관)

### 4. `correct.py` — ③ 자막 교정 (타임코드 불변) → verify: `assert_timecodes_unchanged(original, corrected)` 통과
- `original.srt` 파싱 → 블록 텍스트만 배치로 GPT(`gpt-4o-mini`)에 전달
- 프롬프트: "오타·띄어쓰기·문장부호만 교정, 의미 변경/요약/번역 금지, 블록 순서·개수 유지, 타임코드 언급 금지"
- 반환 텍스트를 **원본 타임코드에 다시 끼워** `corrected.srt` 생성 → 검증 함수 통과 필수

### 5. `scenes.py` — ④ 장면 감지 + 키프레임 → verify: 장면 수 ≥ 1, 각 장면 start<end, 키프레임 파일 존재
- PySceneDetect `ContentDetector`로 컷 리스트 추출 → `[{scene_id, start, end}]`
- 각 장면 중간 지점 프레임을 ffmpeg로 추출 → `scenes/keyframe_{id}.jpg`

### 6. `analyze.py` — ⑤ 장면별 GPT 분석 → verify: 모든 장면에 분석 객체 채워짐
- 각 장면의 **키프레임 이미지(base64) + 해당 시간구간과 겹치는 교정 자막 텍스트**를 gpt-4o Vision에 전달
- 출력(JSON): `description`(시각 설명), `tags`(키워드), `mood`, `on_screen_text`(있으면)
- 자막 구간 매칭: 장면 [start,end]와 겹치는 SRT 블록 텍스트 결합 (srt_utils 사용)

### 7. `metadata.py` — ⑥ 통합 → verify: `metadata.json` 스키마 유효, 장면 수 일치
```json
{
  "source": {"filename": "...", "duration": 123.4, "language": "ko"},
  "models": {"transcribe": "whisper-1", "correct": "gpt-4o-mini", "analyze": "gpt-4o"},
  "scenes": [
    {"scene_id": 1, "start": "00:00:00,000", "end": "00:00:12,500",
     "subtitle": "...", "analysis": {"description": "...", "tags": [...], "mood": "...", "on_screen_text": "..."},
     "keyframe": "scenes/keyframe_1.jpg"}
  ]
}
```

### 8. `runner.py` + `app.py` — 오케스트레이션 & 웹 → verify: 브라우저 업로드 → 3개 결과 다운로드
- `runner.run(video_path, job_id, progress_cb)` : 위 ①~⑥ 순차 실행, 단계별 진행상황 콜백
- `app.py` 엔드포인트:
  - `GET /` → `static/index.html`
  - `POST /analyze` (multipart 영상) → `job_id` 생성, 파이프라인 실행
  - `GET /result/{job_id}` → metadata.json
  - `GET /download/{job_id}/{name}` → original.srt / corrected.srt / metadata.json
- 긴 처리 시간 고려: FastAPI `BackgroundTasks` + 진행률 폴링(`GET /status/{job_id}`)으로 단순 비동기 처리

### 9. `static/index.html` → verify: 파일 선택→업로드→진행률→결과 링크 표시
- 영상 파일 선택, 업로드, 진행 단계 표시(①~⑥), 완료 시 원본 SRT·교정 SRT·메타데이터 JSON 다운로드 버튼

---

## 최종 검증 (End-to-End)
1. `.env`에 `OPENAI_API_KEY` 설정, `ffmpeg` 설치 확인
2. `pip install -r requirements.txt`
3. `uvicorn app:app --reload` → 브라우저 `http://127.0.0.1:8000`
4. 짧은 테스트 영상(예: 30초~1분) 업로드
5. 확인 항목:
   - `original.srt` / `corrected.srt` 생성, **두 파일의 타임코드가 완전히 동일**(제약 충족)
   - `metadata.json`의 `scenes`가 영상 장면 수와 합리적으로 일치, 각 장면에 description/tags 존재
   - 키프레임 이미지가 장면 내용과 대응

## 미해결/확인 필요
- **ffmpeg 미설치**: 설치 안내를 README에 포함하거나 사용자가 직접 설치 필요.
- **비용**: Whisper API + gpt-4o Vision(장면당 1회 호출)은 영상 길이·장면 수에 비례해 과금됨. 장기적으로 로컬 `faster-whisper`로 전환 가능(요청 시).
- **언어**: 한국어 영상 가정. 자동 언어 감지 사용, 필요 시 옵션화.
