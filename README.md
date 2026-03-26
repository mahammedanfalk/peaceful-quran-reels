# Peaceful Quran Reels

Generate beautiful Quran recitation reels — nature/greenscreen background video with Mishary Alafasy audio, Arabic text overlay, and English translation. Export in 1080×1920 or 1440×2560 portrait format for TikTok, Instagram Reels, and YouTube Shorts.

![Portrait format reel preview](https://img.shields.io/badge/format-1080×1920%20portrait-gold)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![React](https://img.shields.io/badge/react-18-61DAFB)

---

## Features

- **Mishary Alafasy recitation** — audio fetched automatically from cdn.islamic.network
- **Arabic text** — rendered with HarfBuzz OpenType shaping (UthmanicHafs Quranic font)
- **Smart verse chunking** — splits on Quranic waqf pause markers (ۚ ۖ ۗ …) for natural breaks
- **Editable chunks** — preview exactly how each chunk will appear, edit translation per chunk
- **Manual timing** — listen to verse audio and set precise start times for each chunk
- **Background sources** — local videos, Pexels HD stock (API key required), or chroma-key green screen
- **Multiple English translations** — Sahih International, Yusuf Ali, Pickthall, and more
- **7 English fonts** — Playfair Display, Lora, EB Garamond, Crimson Pro, Merriweather, Raleway, Montserrat
- **Fade transitions** between background clips
- **Encoding profiles**:
  - Default — fast encode, CRF 20 (1080p)
  - Recommended — 12 Mbps H.264 High, social media safe zones (1080p)
  - 2K Portrait — 25 Mbps H.264 High, 1440×2560 (QHD portrait)
- **Caption generator** — copy-ready title + hashtags for IG / TikTok / YouTube

---

## Requirements

- Python 3.11+
- Node.js 18+
- [FFmpeg](https://ffmpeg.org/download.html) on your system PATH

---

## Setup

### 1. Clone the repo

```bash
git clone https://github.com/YOUR_USERNAME/peaceful-quran-reels.git
cd peaceful-quran-reels
```

### 2. Run the setup script

Downloads Google Fonts and creates required directories:

```bash
python setup.py
```

### 3. Install Python dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 4. Install frontend dependencies

```bash
cd frontend
npm install
```

### 5. Configure environment (optional — only for Pexels source)

```bash
cp .env.example .env
# Edit .env and add your PEXELS_API_KEY
# Get a free key at https://www.pexels.com/api/
```

### 6. Add your background videos (for Local source)

Place `.mp4` / `.mov` files into:

```
assets/local_videos/
```

---

## Running

```bash
# Terminal 1 — backend
cd backend
python -m uvicorn main:app --reload

# Terminal 2 — frontend
cd frontend
npm run dev
```

Open **http://localhost:5173**

---

## Project Structure

```
peaceful-quran-reels/
├── backend/
│   ├── main.py          # FastAPI server, WebSocket progress, REST endpoints
│   ├── video_gen.py     # Full pipeline: fetch → audio → video → compose → export
│   ├── quran_api.py     # Verse text + audio download (alquran.cloud)
│   ├── text_render.py   # HarfBuzz Arabic shaping + verse chunking
│   ├── pexels_api.py    # Pexels search/download + local video picker
│   ├── color_utils.py   # Adaptive text color from video brightness
│   └── requirements.txt
├── frontend/
│   └── src/App.tsx      # Full single-page React UI
├── assets/
│   └── fonts/           # UthmanicHafs + Google Fonts (auto-downloaded by setup.py)
├── setup.py             # One-time setup: fonts, dirs, ffmpeg check
├── .env.example
└── README.md
```

---

## Quran Data

Verses and audio are fetched on demand from [alquran.cloud](https://alquran.cloud/api) (free, no API key required). Audio is cached locally in `assets/audio_cache/` after first download.

---

## License

This project is for personal and non-commercial use. Quran text and recitation audio are provided by alquran.cloud. Font licenses:
- UthmanicHafs — [KFGQPC](https://qurancomplex.gov.sa/)
- Amiri — [SIL Open Font License](https://scripts.sil.org/OFL)
- Google Fonts (Playfair Display, Lora, etc.) — [SIL Open Font License](https://scripts.sil.org/OFL)
