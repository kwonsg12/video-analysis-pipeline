# 폐쇄망(오프라인) 배포 절차서

`PROVIDER=local` 모드를 **인터넷이 차단된 서버**에서 구동하기 위한 반입·설치·검증 가이드.
핵심 난관은 코드가 아니라 **"런타임에 아무것도 다운로드할 수 없다"** 는 제약이다.
필요한 모든 것(파이썬 패키지·ffmpeg·Whisper 모델·LLM/VLM 모델)을
**인터넷 되는 PC에서 미리 받아 → 외장매체로 옮겨 → 오프라인 서버에서 로컬 설치**한다.

> 전제: 개발/스테이징 PC와 **오프라인 타깃 서버의 OS·CPU 아키텍처·파이썬 버전이 동일**해야 한다.
> (예: 둘 다 Windows x64 + Python 3.12) 다르면 wheel 호환이 깨진다.

---

## 0. 오프라인 모드 구성 요약

| 단계 | 실행 주체 | 외부망 |
|---|---|---|
| ① 오디오 추출 | ffmpeg (로컬 바이너리) | ❌ |
| ② 자막 전사 | faster-whisper (로컬 모델) | ❌ |
| ③ 자막 교정 | Ollama LLM @ `localhost:11434` | ❌ |
| ④ 장면 감지 | PySceneDetect (로컬) | ❌ |
| ⑤ 장면 분석 | Ollama VLM @ `localhost:11434` | ❌ |
| ⑥ 통합 | 로컬 | ❌ |

→ 모든 통신이 **localhost 내부에서만** 발생. 외부 IP로 나가는 트래픽이 없어야 정상.

---

## 1. 하드웨어 사전 요건 (타깃 서버)

| 등급 | 사양 | 비고 |
|---|---|---|
| 권장 | NVIDIA GPU VRAM ≥12GB, RAM ≥32GB, 디스크 여유 ≥40GB | whisper-large + 7B LLM + 7B VLM |
| 최소 | NVIDIA VRAM 8GB | 양자화·순차 실행 |
| CPU only | GPU 없음 | 동작은 하나 영상당 수 분, 소형 모델 권장 |

GPU 사용 시 **CUDA 런타임 + cuDNN** 이 필요하다(아래 4-D 참고).

---

## 2. 반입 산출물 체크리스트

스테이징 PC에서 아래를 모아 한 폴더(`offline_bundle/`)에 담아 반입한다.

| # | 항목 | 대략 크기 | 비고 |
|---|---|---|---|
| 1 | Python 설치 파일 | ~30MB | 타깃에 파이썬 없을 경우 |
| 2 | `wheels/` (pip 패키지 전체) | ~300MB | requirements 의존성 포함 |
| 3 | `ffmpeg/` 포터블 빌드 | ~150MB | ffmpeg.exe + ffprobe.exe |
| 4 | `whisper-model/` (faster-whisper) | ~3GB (large-v3) | CTranslate2 변환 모델 |
| 5 | Ollama 설치 파일 | ~700MB | OllamaSetup.exe |
| 6 | `ollama-models/` (LLM+VLM 블롭) | ~10GB | 모델별 상이 |
| 7 | 본 프로젝트 소스 | ~1MB | `hello/` 전체 |

---

## 3. 스테이징 PC(인터넷 O)에서 준비

### 3-A. 파이썬 패키지 다운로드 (소스 빌드 없이 wheel만)
```powershell
cd offline_bundle
# 타깃과 동일 OS/파이썬에서 실행할 것
pip download -r ..\hello\requirements.txt -d wheels
# GPU(CUDA)용 ctranslate2 가속 라이브러리도 함께 (GPU 타깃일 때)
pip download nvidia-cublas-cu12 nvidia-cudnn-cu12 -d wheels
```

### 3-B. ffmpeg 포터블 빌드
- gyan.dev 또는 공식 빌드의 `ffmpeg-*-full_build.zip` 다운로드 → 압축 해제 →
  `bin\ffmpeg.exe`, `bin\ffprobe.exe` 를 `offline_bundle\ffmpeg\` 에 복사.
  (실시간 DeckLink가 아닌 파일 배치 처리에는 decklink 빌드 불필요.)

### 3-C. faster-whisper 모델 사전 다운로드
```powershell
pip install huggingface-hub
# large-v3 (정확도 우선). 더 가벼우면 Systran/faster-whisper-medium 등
huggingface-cli download Systran/faster-whisper-large-v3 `
  --local-dir offline_bundle\whisper-model\large-v3
```
→ 타깃에서 `WHISPER_MODEL` 에 이 폴더 경로를 지정한다.

### 3-D. Ollama + 모델
1. **Ollama 설치 파일**(OllamaSetup.exe) 다운로드 → `offline_bundle\`.
2. 스테이징 PC에 Ollama 설치 후 모델 받기:
```powershell
ollama pull qwen2.5:7b-instruct
ollama pull qwen2.5-vl:7b
```
3. 모델 저장소를 통째로 복사 (Windows 기본 경로):
```powershell
Copy-Item -Recurse "$env:USERPROFILE\.ollama\models" offline_bundle\ollama-models
```
   (manifests + blobs 폴더가 함께 있어야 함)

### 3-E. 프로젝트 소스
- `hello\` 폴더 전체를 `offline_bundle\hello\` 로 복사
  (단, `.env`·`outputs\`·`node_modules\`·캐시는 제외).

---

## 4. 오프라인 타깃 서버(인터넷 X)에서 설치

USB로 `offline_bundle\` 반입 후:

### 4-A. 파이썬 + 패키지 (오프라인 설치)
```powershell
# (파이썬 미설치 시) python-installer 실행하여 설치
cd offline_bundle\hello
python -m venv .venv; .\.venv\Scripts\Activate.ps1
# 인터넷 없이 로컬 wheel만으로 설치
pip install --no-index --find-links ..\wheels -r requirements.txt
```

### 4-B. ffmpeg PATH 등록
```powershell
# offline_bundle\ffmpeg 를 PATH에 추가 (사용자 환경변수)
$ff = (Resolve-Path ..\ffmpeg).Path
[Environment]::SetEnvironmentVariable("Path", $env:Path + ";" + $ff, "User")
# 새 셸에서 확인
ffmpeg -version; ffprobe -version
```

### 4-C. Ollama 설치 + 모델 배치
```powershell
# OllamaSetup.exe 실행하여 설치
# 반입한 모델을 Ollama 저장소로 복사
Copy-Item -Recurse ..\ollama-models\* "$env:USERPROFILE\.ollama\models\"
# Ollama 서비스 기동 (보통 설치 시 자동 실행)
ollama list      # qwen2.5:7b-instruct, qwen2.5-vl:7b 보여야 함
```
> 모델 저장 위치를 바꾸려면 `OLLAMA_MODELS` 환경변수로 지정 가능.

### 4-D. (GPU 사용 시) CUDA/cuDNN
- faster-whisper의 GPU 추론은 cuBLAS/cuDNN이 필요하다.
- 3-A에서 받은 `nvidia-cublas-cu12`·`nvidia-cudnn-cu12` wheel이 venv에 설치돼 있으면 대개 해결.
- 안 되면 NVIDIA CUDA Toolkit 런타임을 오프라인 설치 파일로 반입해 설치.
- CPU만 쓸 경우: `.env`에서 `WHISPER_DEVICE=cpu`, `WHISPER_COMPUTE=int8`.

### 4-E. `.env` 설정
```ini
PROVIDER=local
OPENAI_BASE_URL=http://localhost:11434/v1
OPENAI_API_KEY=ollama
CORRECT_MODEL=qwen2.5:7b-instruct
ANALYZE_MODEL=qwen2.5-vl:7b
WHISPER_MODEL=C:\offline_bundle\whisper-model\large-v3
WHISPER_DEVICE=cuda
WHISPER_COMPUTE=float16
```
> CPU 전용이면 `WHISPER_DEVICE=cpu`, `WHISPER_COMPUTE=int8` 로.

### 4-F. 실행
```powershell
uvicorn app:app --host 127.0.0.1 --port 8000
```

---

## 5. 오프라인 검증

### 5-A. 의존성·모델 인식 확인
```powershell
ollama list                          # 두 모델 표시
python -c "from pipeline import config; print(config.PROVIDER, config.WHISPER_MODEL)"
```

### 5-B. 외부망 차단 상태에서 end-to-end
1. (가능하면) 네트워크 어댑터를 끄거나 방화벽으로 외부 아웃바운드를 차단.
2. 브라우저 `http://127.0.0.1:8000` → 짧은 테스트 영상 업로드.
3. 6단계 완료 후 `original.srt` / `corrected.srt` / `metadata.json` 다운로드 확인.
4. `metadata.json` 의 `"provider": "local"` 및 모델명이 로컬 모델인지 확인.

### 5-C. 외부 트래픽이 없는지 확인
```powershell
# 분석 도중 외부(비 localhost) 연결이 잡히지 않아야 정상
Get-NetTCPConnection -State Established |
  Where-Object { $_.RemoteAddress -notin @('127.0.0.1','::1') }
```
→ 결과가 비어 있으면 완전 오프라인 동작 확인.

---

## 6. 자주 막히는 지점

| 증상 | 원인 / 해결 |
|---|---|
| `pip install` 시 외부 접속 시도/실패 | `--no-index` 누락. 반드시 `--no-index --find-links wheels` |
| wheel 설치 호환 오류 | 스테이징과 타깃의 OS/파이썬/아키텍처 불일치. 동일 환경에서 재다운로드 |
| ffmpeg/ffprobe 못 찾음 | PATH 미등록 또는 셸 미재시작. 4-B 재확인 |
| faster-whisper가 모델 다운로드 시도 | `WHISPER_MODEL`이 이름이라 HF 접속 시도. **로컬 폴더 절대경로**로 지정 |
| Ollama 모델 안 보임 | `manifests`/`blobs`가 함께 복사됐는지, 경로가 `.ollama\models`인지 확인 |
| GPU인데 느림/CPU로 동작 | cuDNN 미설치. 4-D 처리, `WHISPER_DEVICE=cuda` 확인 |
| VRAM 부족(OOM) | 모델을 순차 로딩하거나 더 작은 양자화 모델 사용 |

---

## 7. 온라인 ↔ 오프라인 전환

코드 변경 없이 `.env`의 `PROVIDER` 만 바꾸면 된다.
- `PROVIDER=openai` → 클라우드(개발·테스트용)
- `PROVIDER=local` → 폐쇄망(운영)

동일 코드베이스가 두 환경을 모두 지원한다. (구조: `pipeline/config.py`)
