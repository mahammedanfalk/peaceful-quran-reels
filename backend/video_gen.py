"""
Core video generation pipeline — FFmpeg native for full CPU utilization.
All compositing runs in FFmpeg (multi-threaded C), not Python loops.
Python only handles: fetch, audio duration, Pillow PNG rendering (once per verse).
"""
import os
import random
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from mutagen.mp3 import MP3

from quran_api import VerseData
from color_utils import get_dominant_brightness, choose_text_colors
from text_render import ShapedRenderer, chunk_verse

TARGET_W  = 1080
TARGET_H  = 1920
FPS       = 30
FADE_DUR  = 0.5   # seconds for background clip fade-in / fade-out

ASSETS_DIR = Path(__file__).parent.parent / "assets"
FONTS_DIR  = ASSETS_DIR / "fonts"
OUTPUT_DIR = Path(__file__).parent.parent / "output"

ARABIC_FONT_SIZE  = 72
ENGLISH_FONT_SIZE = 38
LABEL_FONT_SIZE   = 26

# Selectable English translation fonts (display name → filename in assets/fonts/)
ENGLISH_FONTS: dict[str, str] = {
    "Playfair Display": "PlayfairDisplay-Regular.ttf",
    "Lora":             "Lora-Regular.ttf",
    "EB Garamond":      "EBGaramond-Regular.ttf",
    "Crimson Pro":      "CrimsonPro-Regular.ttf",
    "Merriweather":     "Merriweather-Regular.ttf",
    "Raleway":          "Raleway-Regular.ttf",
    "Montserrat":       "Montserrat-Regular.ttf",
}
DEFAULT_ENGLISH_FONT = "Playfair Display"

# Safe-zone margins (pixels) used by the "recommended" profile
SAFE_TOP    = 250   # avoid TikTok/IG top UI (profile pic, caption)
SAFE_BOTTOM = 400   # avoid bottom UI (buttons, captions)

# Encoding profiles
ENCODING_PROFILES: dict[str, dict] = {
    "default": {
        "video": ["-c:v", "libx264", "-preset", "fast", "-crf", "20"],
        "audio": ["-c:a", "aac", "-b:a", "192k"],
        "safe_zones": False,
        "width": 1080,
        "height": 1920,
    },
    "recommended": {
        "video": [
            "-c:v", "libx264",
            "-profile:v", "high",
            "-preset", "slow",
            "-b:v", "12000k",
            "-maxrate", "15000k",
            "-bufsize", "30000k",
        ],
        "audio": ["-c:a", "aac", "-ar", "48000", "-b:a", "128k", "-ac", "2"],
        "safe_zones": True,
        "width": 1080,
        "height": 1920,
    },
    "2k": {
        "video": [
            "-c:v", "libx264",
            "-profile:v", "high",
            "-preset", "slow",
            "-b:v", "25000k",
            "-maxrate", "30000k",
            "-bufsize", "60000k",
        ],
        "audio": ["-c:a", "aac", "-ar", "48000", "-b:a", "192k", "-ac", "2"],
        "safe_zones": True,
        "width": 1440,
        "height": 2560,
    },
}
DEFAULT_ENCODING_PROFILE = "default"

def _arabic_verse_marker(n: int) -> str:
    """Return verse number in Arabic-Indic numerals with ornate Quranic brackets ﴾N﴿."""
    arabic_digits = '٠١٢٣٤٥٦٧٨٩'
    numeral = ''.join(arabic_digits[int(d)] for d in str(n))
    return f'\uFD3E{numeral}\uFD3F'


def _is_rtl_script(text: str) -> bool:
    """Return True if the MAJORITY of alphabetic characters are Arabic/Urdu script.
    A threshold of >50 % avoids mis-classifying English text that contains a
    few Arabic words (e.g. 'Allah' written in Arabic script)."""
    arabic = len(re.findall(r'[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]', text))
    latin  = len(re.findall(r'[A-Za-z]', text))
    total  = arabic + latin
    return total > 0 and arabic / total > 0.5

def _find_ffmpeg() -> str:
    """
    Prefer the FFmpeg binary bundled with imageio-ffmpeg (works on Windows
    without requiring a system install). Fall back to system PATH.
    """
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    system = shutil.which("ffmpeg")
    if system:
        return system
    raise RuntimeError(
        "FFmpeg not found. Either:\n"
        "  pip install imageio-ffmpeg\n"
        "  or install FFmpeg system-wide: https://ffmpeg.org/download.html"
    )

FFMPEG = _find_ffmpeg()

ProgressCb = Callable[[str, int], None]


# ---------------------------------------------------------------------------
# Font helpers
# ---------------------------------------------------------------------------

def load_font(filename: str, size: int) -> ImageFont.FreeTypeFont:
    path = FONTS_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Font not found: {path}\nRun setup.py")
    return ImageFont.truetype(str(path), size)


# ---------------------------------------------------------------------------
# Audio helpers
# ---------------------------------------------------------------------------

def get_audio_duration(path: str) -> float:
    return MP3(path).info.length


def get_video_duration(path: str) -> float:
    """Return video duration in seconds using ffprobe (or ffmpeg stderr fallback)."""
    import json as _json
    ffprobe = Path(FFMPEG).with_name(
        "ffprobe.exe" if FFMPEG.endswith(".exe") else "ffprobe"
    )
    if ffprobe.exists():
        r = subprocess.run(
            [str(ffprobe), "-v", "quiet", "-of", "json",
             "-show_entries", "format=duration", path],
            capture_output=True, text=True,
        )
        if r.returncode == 0:
            try:
                return float(_json.loads(r.stdout)["format"]["duration"])
            except Exception:
                pass
    # Fallback: parse Duration from ffmpeg -i stderr
    r = subprocess.run([FFMPEG, "-i", path], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", r.stderr)
    if m:
        h, mi, s = m.groups()
        return int(h) * 3600 + int(mi) * 60 + float(s)
    return 0.0


def concat_audio_ffmpeg(audio_files: list[str], output_path: str) -> None:
    list_file = output_path + ".txt"
    with open(list_file, "w", encoding="utf-8") as f:
        for af in audio_files:
            f.write(f"file '{af}'\n")
    subprocess.run(
        [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", list_file,
         "-c", "copy", output_path],
        check=True, capture_output=True,
    )
    os.remove(list_file)


# ---------------------------------------------------------------------------
# Text rendering helpers (Pillow — English / labels only)
# ---------------------------------------------------------------------------

def _measure(draw: ImageDraw.ImageDraw, text: str, font) -> int:
    return draw.textbbox((0, 0), text, font=font)[2]


def wrap_text(text: str, font, max_w: int) -> list[str]:
    dummy = Image.new("RGBA", (1, 1))
    draw  = ImageDraw.Draw(dummy)
    words, lines, cur = text.split(), [], []
    for word in words:
        trial = " ".join(cur + [word])
        if _measure(draw, trial, font) <= max_w:
            cur.append(word)
        else:
            if cur:
                lines.append(" ".join(cur))
            cur = [word]
    if cur:
        lines.append(" ".join(cur))
    return lines or [text]


def draw_shadowed(draw, pos, text, font, fill, shadow, offset=3):
    x, y = pos
    draw.text((x + offset, y + offset), text, font=font, fill=shadow)
    draw.text((x, y), text, font=font, fill=fill)


def render_chunk_png(
    verse: VerseData,
    ar_chunk: str,
    en_chunk: str,
    colors: dict,
    ar_renderer: ShapedRenderer,
    trans_renderer: ShapedRenderer | None,   # used when translation is RTL script
    english_font,
    label_font,
    dest_path: str,
    use_safe_zones: bool = False,
    width: int = TARGET_W,
    height: int = TARGET_H,
) -> None:
    """
    Render one display chunk (subset of a verse) as a portrait RGBA PNG.
    Arabic is shaped with HarfBuzz via ShapedRenderer.
    Translation uses trans_renderer (HarfBuzz) if it is in Arabic/Urdu script,
    otherwise falls back to Pillow with the Latin english_font.
    """
    img  = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Scale padding and gap proportionally to the output width
    scale  = width / TARGET_W
    pad_x  = int(90 * scale)
    gap    = int(30 * scale)
    text_w = width - pad_x * 2

    primary   = colors["primary"]
    secondary = colors["secondary"]
    shadow    = colors["shadow"]
    divider   = colors["divider"]
    backdrop  = colors["backdrop"]

    # Detect whether translation needs RTL (HarfBuzz) rendering
    use_rtl_trans = (trans_renderer is not None
                     and en_chunk.strip()
                     and _is_rtl_script(en_chunk))

    # ── Wrap text ───────────────────────────────────────────────────────
    ar_lines = ar_renderer.wrap(ar_chunk, text_w) if ar_chunk.strip() else []
    if use_rtl_trans:
        en_lines  = trans_renderer.wrap(en_chunk, text_w)
        line_h_en = trans_renderer.line_height + int(8 * scale)
    else:
        en_lines  = wrap_text(en_chunk, english_font, text_w) if en_chunk.strip() else []
        line_h_en = english_font.size + int(10 * scale)

    line_h_ar = ar_renderer.line_height + int(8 * scale)
    label_h   = label_font.size + int(8 * scale)

    total_h = (label_h + gap
               + len(ar_lines) * line_h_ar + gap
               + 2 + gap       # divider
               + len(en_lines) * line_h_en + gap
               + label_h)

    if use_safe_zones:
        # Scale safe-zone margins proportionally to target height
        safe_top_px    = int(SAFE_TOP    * height / TARGET_H)
        safe_bottom_px = height - int(SAFE_BOTTOM * height / TARGET_H)
        safe_h         = safe_bottom_px - safe_top_px
        y = safe_top_px + max(0, (safe_h - total_h) // 2)
    else:
        y = (height - total_h) // 2

    # Backdrop
    inset = int(40 * scale)
    draw.rounded_rectangle(
        [pad_x - inset, y - inset, width - pad_x + inset, y + total_h + inset],
        radius=int(24 * scale), fill=backdrop,
    )

    # Surah label
    lbl = f"Surah {verse.surah_name_english}"
    lw  = _measure(draw, lbl, label_font)
    draw_shadowed(draw, ((width - lw) // 2, y), lbl, label_font, secondary, shadow, 2)
    y += label_h + gap

    # Arabic (HarfBuzz shaped)
    for line in ar_lines:
        line_img = ar_renderer.render_line(line, primary, shadow_color=shadow, shadow_offset=int(3 * scale))
        paste_x  = (width - line_img.width) // 2
        img.paste(line_img, (paste_x, y), line_img)
        y += line_h_ar
    y += gap

    # Divider
    dw = int(text_w * 0.45)
    draw.rectangle([(width - dw) // 2, y, (width + dw) // 2, y + 2], fill=divider)
    y += 2 + gap

    # Translation
    if use_rtl_trans:
        for line in en_lines:
            line_img = trans_renderer.render_line(line, secondary, shadow_color=shadow, shadow_offset=int(2 * scale))
            paste_x  = (width - line_img.width) // 2
            img.paste(line_img, (paste_x, y), line_img)
            y += line_h_en
    else:
        for line in en_lines:
            lw = _measure(draw, line, english_font)
            draw_shadowed(draw, ((width - lw) // 2, y), line, english_font, secondary, shadow, 2)
            y += line_h_en
    y += gap

    # Verse reference
    ref = f"[{verse.surah_number}:{verse.verse_number}]"
    lw  = _measure(draw, ref, label_font)
    draw_shadowed(draw, ((width - lw) // 2, y), ref, label_font, divider, shadow, 2)

    img.save(dest_path, "PNG")


# ---------------------------------------------------------------------------
# Background processing (FFmpeg, multi-threaded)
# ---------------------------------------------------------------------------

def process_bg_segment(
    input_path: str,
    output_path: str,
    duration: float,
    fade_in: bool = False,
    fade_out: bool = False,
    width: int = TARGET_W,
    height: int = TARGET_H,
) -> None:
    """
    Crop to target portrait dimensions, set 30fps.
    If clip is shorter than duration, freeze the last frame (no loop).
    Optionally fade in at start and/or fade out to black at end.
    """
    fade_filters = []
    if fade_in:
        fade_filters.append(f"fade=t=in:st=0:d={FADE_DUR:.3f}")
    if fade_out:
        fade_out_st = max(0.0, duration - FADE_DUR)
        fade_filters.append(f"fade=t=out:st={fade_out_st:.3f}:d={FADE_DUR:.3f}")

    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},"
        f"fps={FPS}"
        + ("," + ",".join(fade_filters) if fade_filters else "")
    )
    result = subprocess.run(
        [FFMPEG, "-y", "-i", input_path,
         "-vf", vf, "-t", str(duration),
         "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
         "-threads", "0", output_path],
        capture_output=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"FFmpeg failed on {input_path}:\n{result.stderr.decode(errors='replace')}"
        )


def generate_greenscreen_bg(
    output_path: str,
    duration: float,
    width: int = TARGET_W,
    height: int = TARGET_H,
) -> None:
    """
    Generate a solid chroma-key green (#00FF00) background video.
    The 2-second tail ensures the background outlasts the audio track.
    """
    result = subprocess.run(
        [FFMPEG, "-y",
         "-f", "lavfi",
         "-i", f"color=c=0x00FF00:size={width}x{height}:rate={FPS}",
         "-t", str(duration + 2.0),
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18",
         "-pix_fmt", "yuv420p",
         output_path],
        capture_output=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Green screen generation failed:\n{result.stderr.decode(errors='replace')}"
        )


def concat_video_segments(seg_paths: list[str], output_path: str) -> None:
    list_file = output_path + "_list.txt"
    with open(list_file, "w", encoding="utf-8") as f:
        for p in seg_paths:
            f.write(f"file '{p}'\n")
    subprocess.run(
        [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", list_file,
         "-c", "copy", output_path],
        check=True, capture_output=True,
    )
    os.remove(list_file)


# ---------------------------------------------------------------------------
# FFmpeg composition — overlays all text PNGs + vignette natively
# ---------------------------------------------------------------------------

def compose_with_ffmpeg(
    bg_path: str,
    audio_path: str,
    text_pngs: list[str],
    timings: list[tuple[float, float]],   # (start_time, duration) per chunk
    output_path: str,
    progress_cb: ProgressCb,
    encoding_profile: str = DEFAULT_ENCODING_PROFILE,
) -> None:
    """
    Single FFmpeg call that overlays per-verse text PNGs with smooth fade
    in/out, then encodes using all CPU cores.

    All text inputs start at t=0 (no -itsoffset).  The fade filter's st=
    parameter references the OUTPUT timestamp, so fades fire at the correct
    absolute second in the final video.
    """
    cmd = [FFMPEG, "-y"]
    cmd += ["-i", bg_path]                # 0: background
    cmd += ["-i", audio_path]             # 1: audio

    for png in text_pngs:
        cmd += ["-loop", "1", "-i", png]  # 2+i: text overlays

    # Build filter_complex
    chains: list[str] = []
    prev = "0:v"

    for i, (t_start, t_dur) in enumerate(timings):
        inp     = 2 + i
        t_end   = t_start + t_dur
        fade_d  = max(0.05, min(0.45, t_dur * 0.15))
        # fade=t=out starts this many seconds before t_end
        fade_out_st = t_end - fade_d

        # Without -itsoffset, stream time == output time.
        # So fade=in:st=T_START fires at exactly second T_START in the output.
        # The 'enable' on overlay is an extra guard so the (pre-fade) image
        # is never composited outside its window.
        chains.append(
            f"[{inp}:v]format=rgba,"
            f"fade=t=in:st={t_start:.4f}:d={fade_d:.4f}:alpha=1,"
            f"fade=t=out:st={fade_out_st:.4f}:d={fade_d:.4f}:alpha=1"
            f"[ov{i}]"
        )
        chains.append(
            f"[{prev}][ov{i}]overlay=0:0:format=auto:"
            f"enable='between(t,{t_start:.4f},{t_end:.4f})'[v{i}]"
        )
        prev = f"v{i}"

    filter_str  = ";".join(chains)
    filter_file = output_path + ".filter"
    with open(filter_file, "w", encoding="utf-8") as f:
        f.write(filter_str)

    profile = ENCODING_PROFILES.get(encoding_profile, ENCODING_PROFILES[DEFAULT_ENCODING_PROFILE])
    cmd += [
        "-filter_complex_script", filter_file,
        "-map", f"[{prev}]",
        "-map", "1:a",
        *profile["video"],
        "-pix_fmt", "yuv420p",          # universal player compatibility
        "-r", str(FPS),                 # constant frame rate
        "-movflags", "+faststart",      # streamable / web-friendly
        "-threads", "0",
        *profile["audio"],
        "-shortest",
        output_path,
    ]

    progress_cb("Encoding with FFmpeg (using all CPU cores)…", 87)
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        universal_newlines=True, encoding="utf-8", errors="replace",
    )
    duration_hint = None
    for line in proc.stdout:
        if not duration_hint and "Duration:" in line:
            m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", line)
            if m:
                h, mi, s = m.groups()
                duration_hint = int(h) * 3600 + int(mi) * 60 + float(s)
        if "time=" in line and duration_hint:
            m = re.search(r"time=(\d+):(\d+):(\d+\.\d+)", line)
            if m and duration_hint > 0:
                h, mi, s = m.groups()
                elapsed = int(h) * 3600 + int(mi) * 60 + float(s)
                pct = 87 + int((elapsed / duration_hint) * 12)
                progress_cb(f"Encoding… {min(pct, 99)}%", min(pct, 99))

    proc.wait()
    try:
        os.remove(filter_file)
    except OSError:
        pass

    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg composition failed (exit {proc.returncode})")


# ---------------------------------------------------------------------------
# Main generation entry point
# ---------------------------------------------------------------------------

def generate(
    surah: int,
    start_verse: int,
    end_verse: int,
    video_source: str,
    pexels_query: str,
    pexels_api_key: str,
    job_id: str,
    progress_cb: ProgressCb,
    include_basmala: bool = False,
    translation: str = "en.sahih",
    selected_video: str | None = None,
    english_font_name: str = DEFAULT_ENGLISH_FONT,
    encoding_profile: str = DEFAULT_ENCODING_PROFILE,
    translation_overrides: dict[str, list[str]] | None = None,
    timing_overrides: dict[str, list[float]] | None = None,
) -> str:
    import quran_api as qapi
    import pexels_api as papi

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    cache_dir = ASSETS_DIR / "audio_cache"
    tmp_dir   = Path(tempfile.mkdtemp(prefix="pquran_"))

    try:
        # ── 1. Fetch verses ──────────────────────────────────────────────
        progress_cb("Fetching Quran verses…", 5)
        verses = qapi.fetch_verses(surah, start_verse, end_verse,
                                   include_basmala=include_basmala,
                                   translation=translation)

        # ── 2. Pre-compute all chunks (overrides applied here so that
        #        n_segments is known before background selection) ─────────
        all_chunks: list[dict] = []
        for verse in verses:
            raw = chunk_verse(verse.arabic, verse.translation)
            if translation_overrides:
                ovr = translation_overrides.get(str(verse.verse_number))
                if ovr:
                    raw = [(ar, ovr[i] if i < len(ovr) else en)
                           for i, (ar, en) in enumerate(raw)]
            ar_counts = [max(1, len(ar.split())) for ar, _ in raw]
            total_wc  = sum(ar_counts)
            n_c = len(raw)
            for ci, ((ar, en), wc) in enumerate(zip(raw, ar_counts)):
                all_chunks.append({
                    'verse':    verse,
                    'ar':       ar,
                    'en':       en,
                    'wc_ratio': wc / total_wc,
                    'is_last':  ci == n_c - 1,
                })
        n_segments = len(all_chunks)

        # ── 3. Download audio ────────────────────────────────────────────
        progress_cb("Downloading recitation audio…", 12)
        audio_files = qapi.download_audio_files(verses, str(cache_dir), progress_cb)

        # ── 4. Durations — assign per-chunk, then fix last-chunk drift ───
        durations  = [get_audio_duration(f) for f in audio_files]
        verse_dur  = {id(v): d for v, d in zip(verses, durations)}

        # Proportional assignment
        for chunk in all_chunks:
            chunk['duration'] = verse_dur[id(chunk['verse'])] * chunk['wc_ratio']

        # For each verse, the last chunk's duration is recalculated as
        # (verse_audio_end − sum_of_preceding_chunk_durations).
        # This absorbs any floating-point drift so the text stays in sync
        # even when the reciter's pacing doesn't match the word-count ratio.
        verse_offset = 0.0
        for verse, vdur in zip(verses, durations):
            verse_chunks = [c for c in all_chunks if c['verse'] is verse]
            running = verse_offset
            for c in verse_chunks[:-1]:
                running += c['duration']
            if verse_chunks:
                verse_chunks[-1]['duration'] = max(0.1, (verse_offset + vdur) - running)
            verse_offset += vdur

        # Apply user timing overrides — replaces proportional+drift durations
        # when the user has manually set chunk start times in the preview editor.
        if timing_overrides:
            for verse, vdur in zip(verses, durations):
                key = str(verse.verse_number)
                ovr = timing_overrides.get(key)
                if not ovr:
                    continue
                verse_chunks = [c for c in all_chunks if c['verse'] is verse]
                # ovr is a list of start times relative to verse start
                for i, chunk in enumerate(verse_chunks):
                    if i < len(verse_chunks) - 1 and i + 1 < len(ovr):
                        chunk['duration'] = max(0.05, ovr[i + 1] - ovr[i])
                    else:
                        # Last chunk fills to end of verse audio
                        chunk['duration'] = max(0.05, vdur - (ovr[i] if i < len(ovr) else 0.0))

        total_duration = sum(c['duration'] for c in all_chunks)

        # ── 5. Background video (one segment per chunk) ──────────────────
        bg_concat = str(tmp_dir / "bg.mp4")

        profile    = ENCODING_PROFILES.get(encoding_profile, ENCODING_PROFILES[DEFAULT_ENCODING_PROFILE])
        out_w      = profile.get("width",  TARGET_W)
        out_h      = profile.get("height", TARGET_H)
        res_scale  = out_w / TARGET_W          # e.g. 1.333 for 2K

        if video_source == "greenscreen":
            progress_cb("Generating green screen background…", 35)
            generate_greenscreen_bg(bg_concat, total_duration, width=out_w, height=out_h)
            colors = choose_text_colors(0.2)

        else:
            progress_cb("Preparing background videos…", 30)
            if video_source == "pexels":
                pexels_cache = ASSETS_DIR / "pexels_cache"
                bg_paths = papi.fetch_pexels_videos(
                    pexels_query or "nature", pexels_api_key, str(pexels_cache),
                    count=n_segments, progress_cb=progress_cb,
                )
            else:
                local_dir = ASSETS_DIR / "local_videos"
                all_local = papi.get_all_local_videos(str(local_dir))
                if not all_local:
                    raise RuntimeError("No local videos found in assets/local_videos/")
                if selected_video:
                    chosen = str(local_dir / selected_video)
                    if not Path(chosen).exists():
                        raise RuntimeError(f"Selected video not found: {selected_video}")
                    bg_paths = [chosen] * n_segments
                else:
                    progress_cb("Measuring clip durations…", 31)
                    vid_durations = {p: get_video_duration(p) for p in all_local}
                    # Shuffle for variety, then assign each video at most once per pass.
                    # When chunks outnumber available videos, a fresh shuffle begins
                    # rather than repeating the same video back-to-back.
                    pool_order = list(all_local)
                    random.shuffle(pool_order)
                    unused: list[str] = list(pool_order)
                    bg_paths = []
                    for chunk in all_chunks:
                        needed = chunk['duration']
                        if not unused:
                            unused = list(pool_order)
                            random.shuffle(unused)
                        long_enough = [p for p in unused if vid_durations[p] >= needed]
                        pick = long_enough[0] if long_enough else max(
                            unused, key=lambda p: vid_durations[p]
                        )
                        unused.remove(pick)
                        bg_paths.append(pick)

            progress_cb("Analysing video colors…", 36)
            colors = choose_text_colors(get_dominant_brightness(bg_paths[0]))

            progress_cb("Processing background clips…", 40)
            seg_paths: list[str] = []
            # Build pool: use bg_paths in order (already one-per-chunk for local).
            # For Pexels, if fewer clips were returned than chunks, cycle what's available.
            pool: list[str] = []
            for k in range(n_segments):
                if k < len(bg_paths):
                    pool.append(bg_paths[k])
                else:
                    # More chunks than fetched clips — pick least-recently-used
                    pool.append(bg_paths[k % len(bg_paths)])
            for k, (path, chunk) in enumerate(zip(pool, all_chunks)):
                seg_out = str(tmp_dir / f"bg_{k}.mp4")
                progress_cb(f"Processing clip {k + 1}/{n_segments}…",
                            40 + int((k + 1) / n_segments * 12))
                extra = 2.0 if k == n_segments - 1 else 0.0
                process_bg_segment(
                    path, seg_out, chunk['duration'] + extra,
                    fade_in=(k > 0),
                    fade_out=(k < n_segments - 1),
                    width=out_w, height=out_h,
                )
                seg_paths.append(seg_out)

            progress_cb("Concatenating background clips…", 53)
            concat_video_segments(seg_paths, bg_concat)

        # ── 7. Load fonts (sizes scaled to output resolution) ────────────
        ar_renderer  = ShapedRenderer(
            str(FONTS_DIR / "UthmanicHafs1Ver18.ttf"),
            int(ARABIC_FONT_SIZE * res_scale),
        )
        en_font_file = ENGLISH_FONTS.get(english_font_name, ENGLISH_FONTS[DEFAULT_ENGLISH_FONT])
        english_font = load_font(en_font_file, int(ENGLISH_FONT_SIZE * res_scale))
        label_font   = load_font("PlayfairDisplay-Italic.ttf", int(LABEL_FONT_SIZE * res_scale))

        sample_translation = verses[0].translation if verses else ""
        if _is_rtl_script(sample_translation):
            trans_renderer: ShapedRenderer | None = ShapedRenderer(
                str(FONTS_DIR / "Amiri-Regular.ttf"), int(ENGLISH_FONT_SIZE * res_scale)
            )
        else:
            trans_renderer = None

        # ── 9. Audio concat ───────────────────────────────────────────────
        progress_cb("Assembling audio…", 56)
        audio_concat = str(tmp_dir / "audio.mp3")
        concat_audio_ffmpeg(audio_files, audio_concat)

        # ── 10. Render text PNGs (one per chunk) ─────────────────────────
        progress_cb("Rendering verse overlays…", 59)
        text_pngs: list[str] = []
        timings:   list[tuple[float, float]] = []
        current_t  = 0.0
        use_safe   = profile["safe_zones"]

        for k, chunk in enumerate(all_chunks):
            pct = 59 + int((k + 1) / n_segments * 18)
            progress_cb(f"Rendering chunk {k + 1}/{n_segments}…", pct)

            ar_text = chunk['ar']
            # Append Arabic verse-number marker ﴾N﴿ at the end of the last
            # chunk for each verse (skip synthetic basmala, verse_number == 0)
            if chunk['is_last'] and chunk['verse'].verse_number != 0:
                ar_text = ar_text + ' ' + _arabic_verse_marker(chunk['verse'].verse_number)

            png_path = str(tmp_dir / f"text_{k}.png")
            render_chunk_png(
                chunk['verse'], ar_text, chunk['en'], colors,
                ar_renderer, trans_renderer, english_font, label_font, png_path,
                use_safe_zones=use_safe, width=out_w, height=out_h,
            )
            text_pngs.append(png_path)
            timings.append((current_t, chunk['duration']))
            current_t += chunk['duration']

        # ── 11. Compose + encode (pure FFmpeg, all CPU cores) ────────────
        output_path = str(OUTPUT_DIR / f"reel_{job_id}.mp4")
        compose_with_ffmpeg(
            bg_concat, audio_concat,
            text_pngs, timings, output_path, progress_cb,
            encoding_profile=encoding_profile,
        )

        return output_path

    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
