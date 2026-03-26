"""
One-time setup script for Peaceful Quran Reels.
Downloads required fonts and creates necessary directories.

Usage:  python setup.py
"""
import os
import shutil
import subprocess
import sys

import requests

BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
FONTS_DIR  = os.path.join(BASE_DIR, "assets", "fonts")
DIRS_NEEDED = [
    os.path.join(BASE_DIR, "assets", "fonts"),
    os.path.join(BASE_DIR, "assets", "local_videos"),
    os.path.join(BASE_DIR, "assets", "audio_cache"),
    os.path.join(BASE_DIR, "assets", "pexels_cache"),
    os.path.join(BASE_DIR, "output"),
]

# Direct TTF download URLs (GitHub raw / reliable CDNs)
_GF = "https://github.com/google/fonts/raw/main/ofl"

FONT_URLS = {
    # Arabic / Urdu
    "Amiri-Regular.ttf": (
        "https://github.com/aliftype/amiri/raw/main/Amiri-Regular.ttf"
    ),
    "Amiri-Bold.ttf": (
        "https://github.com/aliftype/amiri/raw/main/Amiri-Bold.ttf"
    ),
    # English — current default (also used as label italic)
    "PlayfairDisplay-Regular.ttf": (
        f"{_GF}/playfairdisplay/static/PlayfairDisplay-Regular.ttf"
    ),
    "PlayfairDisplay-Italic.ttf": (
        f"{_GF}/playfairdisplay/static/PlayfairDisplay-Italic.ttf"
    ),
    # English — additional selectable fonts
    "Lora-Regular.ttf": (
        f"{_GF}/lora/static/Lora-Regular.ttf"
    ),
    "EBGaramond-Regular.ttf": (
        f"{_GF}/ebgaramond/static/EBGaramond-Regular.ttf"
    ),
    "CrimsonPro-Regular.ttf": (
        f"{_GF}/crimsonpro/static/CrimsonPro-Regular.ttf"
    ),
    "Merriweather-Regular.ttf": (
        f"{_GF}/merriweather/Merriweather-Regular.ttf"
    ),
    "Raleway-Regular.ttf": (
        f"{_GF}/raleway/static/Raleway-Regular.ttf"
    ),
    "Montserrat-Regular.ttf": (
        f"{_GF}/montserrat/static/Montserrat-Regular.ttf"
    ),
}


def make_dirs():
    print("Creating directories…")
    for d in DIRS_NEEDED:
        os.makedirs(d, exist_ok=True)
        print(f"  ✓ {d}")


def download_font(filename: str, url: str) -> bool:
    dest = os.path.join(FONTS_DIR, filename)
    print(f"  Downloading {filename}…", end=" ", flush=True)
    try:
        r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        # Sanity-check: TTF files start with specific magic bytes
        if not (r.content[:4] in (b"\x00\x01\x00\x00", b"true", b"OTTO")
                or r.content[:4] == b"\x00\x01\x00\x00"
                or len(r.content) > 10_000):
            print("FAILED (unexpected content — not a TTF file)")
            return False
        with open(dest, "wb") as f:
            f.write(r.content)
        print("✓")
        return True
    except Exception as e:
        print(f"FAILED ({e})")
        return False


def check_fonts():
    print("\nDownloading fonts…")
    for filename, url in FONT_URLS.items():
        dest = os.path.join(FONTS_DIR, filename)
        if os.path.exists(dest):
            print(f"  ✓ {filename} already present")
        else:
            download_font(filename, url)

    # Verify required fonts exist
    required = ["Amiri-Regular.ttf", "PlayfairDisplay-Regular.ttf", "PlayfairDisplay-Italic.ttf"]
    missing_final = [f for f in required if not os.path.exists(os.path.join(FONTS_DIR, f))]
    if missing_final:
        print(f"\n  ⚠ Could not download: {', '.join(missing_final)}")
        print("  Download manually from https://fonts.google.com/ and place in assets/fonts/")
    else:
        print("  ✓ All fonts ready")


def check_ffmpeg():
    print("\nChecking FFmpeg…")
    if shutil.which("ffmpeg"):
        result = subprocess.run(["ffmpeg", "-version"],
                                capture_output=True, text=True)
        version_line = result.stdout.split("\n")[0]
        print(f"  ✓ {version_line}")
    else:
        print("  ✗ FFmpeg not found in PATH.")
        print("    Install it from https://ffmpeg.org/download.html")
        print("    On Windows: winget install ffmpeg   or   choco install ffmpeg")
        print("    On macOS:   brew install ffmpeg")
        print("    On Ubuntu:  sudo apt install ffmpeg")


def check_env():
    print("\nChecking .env file…")
    env_path = os.path.join(BASE_DIR, ".env")
    example_path = os.path.join(BASE_DIR, ".env.example")
    if not os.path.exists(env_path):
        if os.path.exists(example_path):
            shutil.copy(example_path, env_path)
            print("  ✓ Created .env from .env.example")
        print("  ⚠ Edit .env and add your PEXELS_API_KEY to use Pexels videos")
        print("    Get a free key at https://www.pexels.com/api/")
    else:
        from dotenv import load_dotenv
        load_dotenv(env_path)
        if os.getenv("PEXELS_API_KEY", "").startswith("your_"):
            print("  ⚠ Pexels API key not configured in .env (Pexels source disabled)")
        else:
            print("  ✓ .env configured")


def main():
    print("=" * 54)
    print("  Peaceful Quran Reels — Setup")
    print("=" * 54)

    make_dirs()
    check_fonts()
    check_ffmpeg()
    check_env()

    print("\n" + "=" * 54)
    print("  Setup complete!")
    print("=" * 54)
    print("""
Next steps:
  1. Install Python deps:
       cd backend && pip install -r requirements.txt

  2. Install frontend deps:
       cd frontend && npm install

  3. Add your nature videos to:
       assets/local_videos/

  4. (Optional) Add Pexels API key to .env

  5. Start the app:
       # Terminal 1:
       cd backend && python -m uvicorn main:app --reload

       # Terminal 2:
       cd frontend && npm run dev

  6. Open http://localhost:5173
""")


if __name__ == "__main__":
    main()
