"""
Fetches Quran verse text (Arabic + selectable English translation) and Alafasy audio.
Uses alquran.cloud API — free, no authentication required.
"""
import os
import re
import requests
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Top recommended English translations (edition id → display name)
# ---------------------------------------------------------------------------

TRANSLATIONS: dict[str, str] = {
    "en.sahih":    "Sahih International — clear modern English, widely used",
    "en.itani":    "The Clear Quran (Talal Itani) — very accessible modern language",
    "en.pickthall": "Pickthall — classic faithful translation",
    "en.yusufali": "Yusuf Ali — classical poetic style",
    "en.asad":     "Muhammad Asad — scholarly and nuanced",
}

DEFAULT_TRANSLATION = "en.sahih"

# ---------------------------------------------------------------------------
# Arabic text helpers
# ---------------------------------------------------------------------------

# The basmala in bare consonant form (no diacritics, no spaces, alef normalised)
_BASMALA_BARE = "بسماللهالرحمنالرحيم"

def _bare(text: str) -> str:
    """Strip diacritics, superscript alef, whitespace; normalise alef variants."""
    s = re.sub(r"[\u064B-\u065F\u0670\s]", "", text)
    # Normalise all alef variants to plain alef ا
    return s.translate(str.maketrans("\u0671\u0622\u0623\u0625", "\u0627\u0627\u0627\u0627"))


def _strip_basmala_prefix(arabic: str) -> tuple[bool, str]:
    """
    If the Arabic text *starts with* the basmala, strip it and return
    (True, remainder).  Otherwise return (False, original).
    Works whether basmala is a standalone verse or embedded at the start
    of verse text.
    """
    b = _bare(arabic)
    if not b.startswith(_BASMALA_BARE):
        return False, arabic

    # Walk the original string, counting non-diacritic/non-space chars,
    # until we have consumed exactly len(_BASMALA_BARE) of them.
    target = len(_BASMALA_BARE)
    count  = 0
    for i, ch in enumerate(arabic):
        if not re.match(r"[\u064B-\u065F\u0670\s]", ch):
            count += 1
        if count == target:
            return True, arabic[i + 1:].strip()

    return True, ""   # Entire text was basmala


def _clean_arabic(text: str) -> str:
    """Remove Quranic annotation / decorative characters that shouldn't render."""
    return re.sub(
        r"[\u0600-\u0605\u06DD\u06DE\u06DF-\u06E4\u06E7\u06E8\u06EA-\u06EF]",
        "", text,
    ).strip()


# ---------------------------------------------------------------------------

BASE_URL  = "https://api.alquran.cloud/v1"
AUDIO_CDN = "https://cdn.islamic.network/quran/audio/128/ar.alafasy"


@dataclass
class VerseData:
    surah_number: int
    verse_number: int
    global_number: int
    arabic: str
    translation: str
    surah_name: str
    surah_name_english: str


def fetch_surah_list() -> list[dict]:
    r = requests.get(f"{BASE_URL}/surah", timeout=15)
    r.raise_for_status()
    return r.json()["data"]


def fetch_verses(
    surah: int,
    start_verse: int,
    end_verse: int,
    include_basmala: bool = False,
    translation: str = DEFAULT_TRANSLATION,
) -> list[VerseData]:
    """Fetch Arabic text + selected English translation for a verse range."""
    url = f"{BASE_URL}/surah/{surah}/editions/quran-uthmani,{translation}"
    r = requests.get(url, timeout=20)
    r.raise_for_status()
    data = r.json()["data"]

    arabic_edition  = data[0]
    english_edition = data[1]

    surah_name         = arabic_edition["name"]
    surah_name_english = arabic_edition["englishName"]

    en_by_num = {a["numberInSurah"]: a["text"] for a in english_edition["ayahs"]}

    verses = []
    basmala_added = False   # ensure we only prepend once

    for ar_ayah in arabic_edition["ayahs"]:
        verse_num = ar_ayah["numberInSurah"]
        ar_text   = _clean_arabic(ar_ayah["text"])

        # quran-uthmani embeds the basmala as a PREFIX in verse 1 for every surah
        # except Al-Fatiha (where it IS verse 1) and At-Tawbah (no basmala).
        if surah not in (1, 9):
            had_prefix, stripped = _strip_basmala_prefix(ar_text)
            if had_prefix:
                if include_basmala and not basmala_added and start_verse <= 1:
                    # Insert a standalone basmala entry using Al-Fatiha's audio
                    # (global_number 1 = Alafasy's basmala recitation)
                    verses.append(VerseData(
                        surah_number=surah,
                        verse_number=0,
                        global_number=1,
                        arabic="بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ",
                        translation="In the name of Allah, the Entirely Merciful, the Especially Merciful.",
                        surah_name=surah_name,
                        surah_name_english=surah_name_english,
                    ))
                    basmala_added = True
                # Always strip the prefix so verse 1 shows only its own text
                if stripped:
                    ar_text = stripped
                else:
                    continue   # verse was ONLY basmala — skip (shouldn't happen)

        if start_verse <= verse_num <= end_verse:
            verses.append(VerseData(
                surah_number=surah,
                verse_number=verse_num,
                global_number=ar_ayah["number"],
                arabic=ar_text,
                translation=en_by_num.get(verse_num, ""),
                surah_name=surah_name,
                surah_name_english=surah_name_english,
            ))

    if not verses:
        raise ValueError(
            f"No verses found for Surah {surah}, verses {start_verse}-{end_verse}"
        )
    return verses


def download_audio_for_verse(verse: VerseData, cache_dir: str) -> str:
    os.makedirs(cache_dir, exist_ok=True)
    filename = f"alafasy_{verse.global_number}.mp3"
    dest = os.path.join(cache_dir, filename)
    if os.path.exists(dest):
        return dest
    r = requests.get(f"{AUDIO_CDN}/{verse.global_number}.mp3", timeout=30)
    r.raise_for_status()
    with open(dest, "wb") as f:
        f.write(r.content)
    return dest


def download_audio_files(verses: list[VerseData], cache_dir: str,
                          progress_cb=None) -> list[str]:
    audio_files = []
    for i, verse in enumerate(verses):
        audio_files.append(download_audio_for_verse(verse, cache_dir))
        if progress_cb:
            progress_cb(f"Downloading audio {i+1}/{len(verses)}…",
                        15 + int((i + 1) / len(verses) * 20))
    return audio_files
