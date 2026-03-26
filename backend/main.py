"""
FastAPI backend for Peaceful Quran Reels generator.
Runs video generation in a thread pool and streams progress via WebSocket.
"""
import asyncio
import os
import queue
import threading
import uuid
from pathlib import Path

import aiofiles
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import requests as _requests

import quran_api
import video_gen
from text_render import chunk_verse
from video_gen import get_audio_duration

_ASSETS_DIR = Path(__file__).parent.parent / "assets"

load_dotenv()

app = FastAPI(title="Peaceful Quran Reels")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory job store: job_id → thread-safe Queue
_jobs: dict[str, queue.Queue] = {}
_outputs: dict[str, str] = {}   # job_id → output file path


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class GenerateRequest(BaseModel):
    surah: int
    start_verse: int
    end_verse: int
    video_source: str = "local"     # "local" | "pexels" | "greenscreen"
    pexels_query: str = "nature"
    include_basmala: bool = False
    translation: str = quran_api.DEFAULT_TRANSLATION
    selected_video: str | None = None
    english_font: str = video_gen.DEFAULT_ENGLISH_FONT
    encoding_profile: str = video_gen.DEFAULT_ENCODING_PROFILE
    translation_overrides: dict[str, list[str]] | None = None   # verse_number → [chunk0_translation, …]
    timing_overrides: dict[str, list[float]] | None = None       # verse_number → [chunk0_start_s, chunk1_start_s, …]


class GenerateResponse(BaseModel):
    job_id: str


# ---------------------------------------------------------------------------
# REST endpoints
# ---------------------------------------------------------------------------

@app.get("/api/surahs")
async def get_surahs():
    """Return list of all 114 surahs (name + verse count)."""
    try:
        data = await asyncio.to_thread(quran_api.fetch_surah_list)
        return {"surahs": data}
    except Exception as e:
        return {"error": str(e)}, 500


@app.get("/api/audio/{global_number}")
async def get_verse_audio(global_number: int):
    """Serve the cached Alafasy MP3 for a verse (downloads on first request)."""
    cache_dir = _ASSETS_DIR / "audio_cache"
    dest = cache_dir / f"alafasy_{global_number}.mp3"
    if not dest.exists():
        url = f"{quran_api.AUDIO_CDN}/{global_number}.mp3"
        r = await asyncio.to_thread(_requests.get, url, timeout=30)
        r.raise_for_status()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(r.content)
    return FileResponse(str(dest), media_type="audio/mpeg")


@app.post("/api/preview-verses")
async def preview_verses(req: GenerateRequest):
    """Return verses pre-chunked with proportional start times and audio URLs."""
    try:
        verses = await asyncio.to_thread(
            quran_api.fetch_verses,
            req.surah, req.start_verse, req.end_verse,
            req.include_basmala, req.translation,
        )
        # Download audio to get accurate durations (cached after first fetch)
        cache_dir = _ASSETS_DIR / "audio_cache"
        audio_files = await asyncio.to_thread(
            quran_api.download_audio_files, verses, str(cache_dir), None
        )
        audio_durations = [get_audio_duration(f) for f in audio_files]

        result = []
        for v, vdur in zip(verses, audio_durations):
            raw = chunk_verse(v.arabic, v.translation)
            # Apply any existing translation overrides
            if req.translation_overrides:
                ovr = req.translation_overrides.get(str(v.verse_number))
                if ovr:
                    raw = [(ar, ovr[i] if i < len(ovr) else en)
                           for i, (ar, en) in enumerate(raw)]

            # Compute proportional start times for each chunk
            ar_counts = [max(1, len(ar.split())) for ar, _ in raw]
            total_wc  = sum(ar_counts)
            starts, t = [], 0.0
            for wc in ar_counts:
                starts.append(round(t, 2))
                t += vdur * wc / total_wc

            result.append({
                "verse_number":  v.verse_number,
                "global_number": v.global_number,
                "duration":      round(vdur, 2),
                "chunks": [
                    {
                        "chunk_index":   i,
                        "arabic":        ar,
                        "translation":   en,
                        "default_start": starts[i],
                    }
                    for i, (ar, en) in enumerate(raw)
                ],
            })
        return {"verses": result}
    except Exception as e:
        from fastapi import HTTPException
        raise HTTPException(400, str(e))


@app.post("/api/generate", response_model=GenerateResponse)
async def start_generation(req: GenerateRequest):
    """Kick off reel generation in a background thread."""
    job_id = str(uuid.uuid4())
    q: queue.Queue = queue.Queue()
    _jobs[job_id] = q

    pexels_key = os.getenv("PEXELS_API_KEY", "")

    def run():
        loop = asyncio.new_event_loop()

        def progress(message: str, percent: int):
            q.put({"status": "progress", "message": message, "percent": percent})

        try:
            output_path = video_gen.generate(
                surah=req.surah,
                start_verse=req.start_verse,
                end_verse=req.end_verse,
                video_source=req.video_source,
                pexels_query=req.pexels_query,
                pexels_api_key=pexels_key,
                job_id=job_id,
                progress_cb=progress,
                include_basmala=req.include_basmala,
                translation=req.translation,
                selected_video=req.selected_video,
                english_font_name=req.english_font,
                encoding_profile=req.encoding_profile,
                translation_overrides=req.translation_overrides,
                timing_overrides=req.timing_overrides,
            )
            _outputs[job_id] = output_path
            q.put({"status": "complete", "percent": 100,
                   "message": "Reel ready!", "job_id": job_id})
        except Exception as e:
            q.put({"status": "error", "message": str(e), "percent": 0})
        finally:
            loop.close()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()

    return GenerateResponse(job_id=job_id)


@app.get("/api/output/{job_id}")
async def download_output(job_id: str):
    """Download the generated reel."""
    path = _outputs.get(job_id)
    if not path or not os.path.exists(path):
        from fastapi import HTTPException
        raise HTTPException(404, "Output not found")
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=f"peaceful_quran_reel.mp4",
        headers={"Content-Disposition": "attachment; filename=peaceful_quran_reel.mp4"},
    )


@app.get("/api/local-videos")
async def list_local_videos():
    """List videos available in the local_videos folder."""
    local_dir = Path(__file__).parent.parent / "assets" / "local_videos"
    exts = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
    files = []
    if local_dir.is_dir():
        files = [f.name for f in local_dir.iterdir() if f.suffix.lower() in exts]
    return {"videos": files}


@app.get("/api/translations")
async def get_translations():
    """Return the list of available English translations."""
    return {"translations": [
        {"id": k, "label": v}
        for k, v in quran_api.TRANSLATIONS.items()
    ]}


@app.get("/api/encoding-profiles")
async def get_encoding_profiles():
    """Return available encoding profiles."""
    return {"profiles": [
        {"id": "default",     "label": "Default (fast, CRF 20)"},
        {"id": "recommended", "label": "Recommended — Social Media (12 Mbps, High profile, safe zones)"},
        {"id": "2k",          "label": "2K Portrait (1440×2560, 25 Mbps, High profile, safe zones)"},
    ]}


@app.get("/api/fonts")
async def get_fonts():
    """Return the list of selectable English translation fonts."""
    return {"fonts": list(video_gen.ENGLISH_FONTS.keys())}


@app.get("/api/health")
async def health():
    pexels_configured = bool(os.getenv("PEXELS_API_KEY"))
    return {"status": "ok", "pexels_configured": pexels_configured}


# ---------------------------------------------------------------------------
# WebSocket — real-time progress streaming
# ---------------------------------------------------------------------------

@app.websocket("/ws/{job_id}")
async def ws_progress(websocket: WebSocket, job_id: str):
    await websocket.accept()

    q = _jobs.get(job_id)
    if q is None:
        await websocket.send_json({"status": "error", "message": "Job not found"})
        await websocket.close()
        return

    try:
        while True:
            try:
                # Poll the sync queue every 0.25 s without blocking the event loop
                msg = await asyncio.to_thread(_safe_get, q, timeout=30)
                if msg is None:
                    # Keepalive ping
                    await websocket.send_json({"status": "ping"})
                    continue
                await websocket.send_json(msg)
                if msg.get("status") in ("complete", "error"):
                    break
            except asyncio.TimeoutError:
                await websocket.send_json({"status": "ping"})
    except WebSocketDisconnect:
        pass
    finally:
        await websocket.close()
        # Clean up job entry (keep output ref for download)
        _jobs.pop(job_id, None)


def _safe_get(q: queue.Queue, timeout: float = 30):
    """Block for up to timeout seconds. Returns None on timeout."""
    try:
        return q.get(timeout=timeout)
    except queue.Empty:
        return None
