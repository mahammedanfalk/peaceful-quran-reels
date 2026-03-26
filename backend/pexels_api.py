"""
Fetches and downloads HD portrait nature videos from Pexels.
Requires PEXELS_API_KEY in .env
"""
import os
import random
import requests

PEXELS_API = "https://api.pexels.com/videos"

# Nature-themed search terms that yield beautiful portrait videos
DEFAULT_NATURE_QUERIES = [
    "nature", "forest", "waterfall", "ocean waves", "mountains",
    "sunset sky", "rain", "flowers", "river", "clouds",
]


def search_videos(query: str, api_key: str, per_page: int = 10) -> list[dict]:
    """Search Pexels for portrait HD nature videos."""
    headers = {"Authorization": api_key}
    params = {
        "query": query,
        "orientation": "portrait",
        "size": "medium",       # medium = 1280px+, large = 1920px+
        "per_page": per_page,
    }
    r = requests.get(f"{PEXELS_API}/search", headers=headers, params=params, timeout=15)
    r.raise_for_status()
    return r.json().get("videos", [])


def pick_best_video_file(video: dict) -> str | None:
    """Pick the best portrait MP4 file from a Pexels video object."""
    files = video.get("video_files", [])
    # Prefer portrait HD files
    portrait_files = [
        f for f in files
        if f.get("file_type") == "video/mp4"
        and f.get("height", 0) > f.get("width", 1)  # portrait
        and f.get("quality") in ("hd", "sd")
    ]
    if not portrait_files:
        # Fall back to any mp4
        portrait_files = [f for f in files if f.get("file_type") == "video/mp4"]

    if not portrait_files:
        return None

    # Prefer 1080×1920, otherwise take highest resolution
    portrait_files.sort(key=lambda f: f.get("width", 0), reverse=True)
    return portrait_files[0]["link"]


def download_video(url: str, dest_path: str, progress_cb=None) -> str:
    """Stream-download a video file to dest_path."""
    r = requests.get(url, stream=True, timeout=60)
    r.raise_for_status()
    total = int(r.headers.get("content-length", 0))
    downloaded = 0

    with open(dest_path, "wb") as f:
        for chunk in r.iter_content(chunk_size=65536):
            f.write(chunk)
            downloaded += len(chunk)
            if progress_cb and total:
                pct = int(downloaded / total * 100)
                progress_cb(f"Downloading video… {pct}%", 35 + int(pct * 0.05))

    return dest_path


def fetch_pexels_video(query: str, api_key: str, cache_dir: str,
                       progress_cb=None) -> str:
    """
    Search Pexels, pick a random result, download and cache it.
    Returns local video file path.
    """
    os.makedirs(cache_dir, exist_ok=True)

    if progress_cb:
        progress_cb(f"Searching Pexels for '{query}'…", 32)

    videos = search_videos(query, api_key)
    if not videos:
        raise RuntimeError(f"No Pexels videos found for query: '{query}'")

    # Pick a random video from results for variety
    video = random.choice(videos)
    video_url = pick_best_video_file(video)
    if not video_url:
        raise RuntimeError("Could not find a suitable video file from Pexels results")

    video_id = video["id"]
    dest = os.path.join(cache_dir, f"pexels_{video_id}.mp4")

    if os.path.exists(dest):
        if progress_cb:
            progress_cb("Using cached Pexels video…", 40)
        return dest

    if progress_cb:
        progress_cb("Downloading nature video from Pexels…", 35)

    return download_video(video_url, dest, progress_cb)


def fetch_pexels_videos(query: str, api_key: str, cache_dir: str,
                         count: int = 3, progress_cb=None) -> list[str]:
    """
    Fetch multiple distinct Pexels videos for use as per-verse backgrounds.
    Returns a list of local file paths (may be fewer than `count` if results are limited).
    """
    os.makedirs(cache_dir, exist_ok=True)

    if progress_cb:
        progress_cb(f"Searching Pexels for '{query}'…", 32)

    videos = search_videos(query, api_key, per_page=15)
    if not videos:
        raise RuntimeError(f"No Pexels videos found for query: '{query}'")

    random.shuffle(videos)
    paths: list[str] = []

    for video in videos:
        if len(paths) >= count:
            break
        video_url = pick_best_video_file(video)
        if not video_url:
            continue
        video_id = video["id"]
        dest = os.path.join(cache_dir, f"pexels_{video_id}.mp4")
        if os.path.exists(dest):
            paths.append(dest)
            continue
        try:
            if progress_cb:
                progress_cb(f"Downloading video {len(paths)+1}/{count}…", 34)
            download_video(video_url, dest, progress_cb)
            paths.append(dest)
        except Exception:
            continue  # skip failures, try next

    if not paths:
        raise RuntimeError("Could not download any Pexels videos")

    return paths


def get_all_local_videos(local_dir: str) -> list[str]:
    """Return all video files from local folder, shuffled for variety."""
    if not os.path.isdir(local_dir):
        return []
    exts = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
    videos = [
        os.path.join(local_dir, f)
        for f in os.listdir(local_dir)
        if os.path.splitext(f)[1].lower() in exts
    ]
    random.shuffle(videos)
    return videos


def get_random_local_video(local_dir: str) -> str | None:
    """Pick a random video from the user's local videos folder."""
    videos = get_all_local_videos(local_dir)
    return videos[0] if videos else None
