"""영상 자동 분석 파이프라인 — FastAPI 웹 서버."""
from __future__ import annotations

import os
import uuid

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from pipeline import runner

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUTS_DIR = os.path.join(BASE_DIR, "outputs")
STATIC_DIR = os.path.join(BASE_DIR, "static")
os.makedirs(OUTPUTS_DIR, exist_ok=True)

app = FastAPI(title="영상 자동 분석 파이프라인")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# 메모리 내 작업 상태 저장소 (단일 프로세스 가정)
JOBS: dict[str, dict] = {}

DOWNLOADABLE = {
    "original.srt": "original_srt",
    "corrected.srt": "corrected_srt",
    "metadata.json": "metadata",
}


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    with open(os.path.join(STATIC_DIR, "index.html"), encoding="utf-8") as f:
        return HTMLResponse(f.read())


def _process(job_id: str, video_path: str) -> None:
    job = JOBS[job_id]

    def progress_cb(idx: int, total: int, label: str, detail: str) -> None:
        job["step"] = idx + 1
        job["total_steps"] = total
        job["label"] = label
        job["detail"] = detail
        job["progress"] = round((idx) / total * 100)

    try:
        job["status"] = "running"
        result = runner.run(video_path, os.path.join(OUTPUTS_DIR, job_id), progress_cb)
        job["result"] = result
        job["progress"] = 100
        job["status"] = "done"
    except Exception as exc:  # noqa: BLE001 — 모든 오류를 작업 상태로 보고
        job["status"] = "error"
        job["error"] = str(exc)


@app.post("/analyze")
async def analyze(file: UploadFile, background_tasks: BackgroundTasks) -> dict:
    if not file.filename:
        raise HTTPException(400, "파일이 없습니다.")
    job_id = uuid.uuid4().hex[:12]
    job_dir = os.path.join(OUTPUTS_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)
    video_path = os.path.join(job_dir, file.filename)
    with open(video_path, "wb") as out:
        out.write(await file.read())

    JOBS[job_id] = {
        "status": "queued", "step": 0, "total_steps": len(runner.STEPS),
        "label": "", "detail": "", "progress": 0,
    }
    background_tasks.add_task(_process, job_id, video_path)
    return {"job_id": job_id}


@app.get("/status/{job_id}")
def status(job_id: str) -> dict:
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "작업을 찾을 수 없습니다.")
    return job


@app.get("/download/{job_id}/{name}")
def download(job_id: str, name: str) -> FileResponse:
    if name not in DOWNLOADABLE:
        raise HTTPException(404, "잘못된 파일명입니다.")
    path = os.path.join(OUTPUTS_DIR, job_id, name)
    if not os.path.exists(path):
        raise HTTPException(404, "파일이 아직 없습니다.")
    return FileResponse(path, filename=name)
