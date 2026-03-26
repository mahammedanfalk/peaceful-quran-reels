"""
Arabic text rendering with proper OpenType shaping.

Uses HarfBuzz (via uharfbuzz) for glyph substitution/positioning and
FreeType (via freetype-py) for rasterisation.  This is required for
fonts like UthmanicHafs that rely on GSUB/GPOS OpenType tables rather
than pre-encoded Unicode Presentation Forms.

Install deps:  pip install uharfbuzz freetype-py
"""

from __future__ import annotations
import re
import numpy as np
from PIL import Image

try:
    import uharfbuzz as hb
    import freetype
    HAS_HARFBUZZ = True
except ImportError:
    HAS_HARFBUZZ = False


# ---------------------------------------------------------------------------
# ShapedRenderer — wraps HarfBuzz + FreeType for one font/size combination
# ---------------------------------------------------------------------------

class ShapedRenderer:
    """
    Shape Arabic text with HarfBuzz then rasterise each glyph with FreeType.
    Works with any OpenType font including specialised Quranic fonts.
    """

    def __init__(self, font_path: str, font_size: int) -> None:
        if not HAS_HARFBUZZ:
            raise ImportError(
                "uharfbuzz and freetype-py are required.\n"
                "Run:  pip install uharfbuzz freetype-py"
            )

        self.font_path = font_path
        self.font_size = font_size

        # ── FreeType (rasterisation) ──────────────────────────────────────
        self.ft = freetype.Face(font_path)
        self.ft.set_char_size(font_size * 64)          # 26.6 fixed-point

        # ── HarfBuzz (shaping) ────────────────────────────────────────────
        blob     = hb.Blob.from_file_path(font_path)
        hb_face  = hb.Face(blob)
        self.hb  = hb.Font(hb_face)
        self.hb.scale = (font_size * 64, font_size * 64)

        # ── Metrics ───────────────────────────────────────────────────────
        self.ascender    = self.ft.size.ascender  >> 6
        self.descender   = abs(self.ft.size.descender >> 6)
        self.line_height = self.ascender + self.descender + 6

    # ── Shaping ───────────────────────────────────────────────────────────

    def _shape(self, text: str):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()   # auto-detects Arabic RTL
        hb.shape(self.hb, buf)
        return buf.glyph_infos, buf.glyph_positions

    # ── Measurement ───────────────────────────────────────────────────────

    def measure_width(self, text: str) -> int:
        if not text.strip():
            return 0
        _, positions = self._shape(text)
        return sum(pos.x_advance for pos in positions) >> 6

    # ── Word-wrap ─────────────────────────────────────────────────────────

    def wrap(self, text: str, max_width: int) -> list[str]:
        words = text.split()
        lines: list[str] = []
        cur:   list[str] = []
        for word in words:
            trial = " ".join(cur + [word])
            if self.measure_width(trial) <= max_width:
                cur.append(word)
            else:
                if cur:
                    lines.append(" ".join(cur))
                cur = [word]
        if cur:
            lines.append(" ".join(cur))
        return lines or [text]

    # ── Rendering ─────────────────────────────────────────────────────────

    def render_line(
        self,
        text: str,
        color: tuple,
        shadow_color: tuple | None = None,
        shadow_offset: int = 3,
    ) -> Image.Image:
        """
        Render one line of text.  Returns a tightly-cropped RGBA PIL Image.
        """
        if not text.strip():
            return Image.new("RGBA", (1, self.line_height), (0, 0, 0, 0))

        infos, positions = self._shape(text)

        advance_x = sum(pos.x_advance for pos in positions) >> 6
        img_w = max(advance_x + shadow_offset + 8, 1)
        img_h = self.line_height + shadow_offset + 8
        canvas = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))

        baseline = self.ascender + 4

        if shadow_color:
            self._blit(canvas, infos, positions,
                       shadow_offset, baseline + shadow_offset, shadow_color)
        self._blit(canvas, infos, positions, 0, baseline, color)
        return canvas

    def _blit(self, canvas: Image.Image, infos, positions,
              start_x: int, baseline_y: int, color: tuple) -> None:
        cw, ch = canvas.size
        pen_x  = start_x

        for info, pos in zip(infos, positions):
            self.ft.load_glyph(info.codepoint, freetype.FT_LOAD_RENDER)
            bm = self.ft.glyph.bitmap

            if bm.width > 0 and bm.rows > 0:
                gx = pen_x + (pos.x_offset >> 6) + self.ft.glyph.bitmap_left
                gy = baseline_y - (pos.y_offset >> 6) - self.ft.glyph.bitmap_top

                # Build RGBA glyph image
                pitch  = abs(bm.pitch)
                raw    = np.array(bm.buffer, dtype=np.uint8)
                # Guard against size mismatch
                expected = bm.rows * pitch
                if len(raw) >= expected:
                    data  = raw[:expected].reshape(bm.rows, pitch)
                    alpha = data[:, : bm.width]
                    if bm.pitch < 0:
                        alpha = alpha[::-1]
                    g_rgba = np.zeros((bm.rows, bm.width, 4), dtype=np.uint8)
                    g_rgba[:, :, 0] = color[0]
                    g_rgba[:, :, 1] = color[1]
                    g_rgba[:, :, 2] = color[2]
                    g_rgba[:, :, 3] = alpha
                    glyph_img = Image.fromarray(g_rgba, "RGBA")

                    # Clip paste position to canvas
                    ix, iy = int(gx), int(gy)
                    cx0, cy0 = max(0, ix),  max(0, iy)
                    cx1      = min(cw, ix + bm.width)
                    cy1      = min(ch, iy + bm.rows)
                    if cx1 > cx0 and cy1 > cy0:
                        crop = glyph_img.crop(
                            (cx0 - ix, cy0 - iy, cx1 - ix, cy1 - iy)
                        )
                        canvas.paste(crop, (cx0, cy0), crop)

            pen_x += pos.x_advance >> 6


# ---------------------------------------------------------------------------
# Verse chunking — splits long verses into shorter display segments
# ---------------------------------------------------------------------------


# Quranic waqf (pause) signs present in quran-uthmani encoding.
# Split on these because they mark recitation-sanctioned pause points.
# U+06D8 (ۘ "do not stop") is intentionally excluded.
_WAQF_CHARS = (
    '\u06D6'  # ۖ preferred stop
    '\u06D7'  # ۗ choice pause (Mu'anaqah pair)
    '\u06D9'  # ۙ pause allowed (Waqf Murakhas)
    '\u06DA'  # ۚ pause permitted — Jeem (Waqf Jaiz)
    '\u06DB'  # ۛ mutually exclusive pause (Mu'anaqah)
    '\u06DC'  # ۜ Saktah (brief pause without breath)
)

# Regex that splits after Arabic punctuation OR waqf signs
_AR_SPLIT_RE = re.compile(r'(?<=[،؛' + _WAQF_CHARS + r'])\s*')


def _merge_short(parts: list[str], min_words: int = 3) -> list[str]:
    """Merge any chunk with fewer than min_words into the preceding chunk."""
    merged: list[str] = []
    for part in parts:
        if merged and len(part.split()) < min_words:
            merged[-1] = merged[-1] + ' ' + part
        else:
            merged.append(part)
    return merged


def chunk_verse(arabic: str, english: str) -> list[tuple[str, str]]:
    """
    Split a long verse into readable display chunks.
    Returns list of (arabic_chunk, english_chunk).

    Strategy:
      1. Short verse (≤ 12 Arabic words) → single chunk, no split.
      2. Waqf / punctuation split: split Arabic on ، ؛ and Quranic waqf signs
         (ۖ ۗ ۙ ۚ ۛ ۜ), then try to match English on , ; : —.
         Short fragments (< 3 words) are merged into the preceding chunk.
      3. If Arabic and English yield the same part count (≥ 2) after merging,
         pair them. Otherwise show the full English on every Arabic chunk.
      4. Fallback: split Arabic every 9 words; show full English on each chunk.

    Per-chunk translation overrides are applied in video_gen.generate()
    after chunking, so the Arabic split is always determined here alone.
    """
    ar_words = arabic.split()

    # ── 1. Short verse — no split ─────────────────────────────────────────
    if len(ar_words) <= 12:
        return [(arabic, english)]

    # ── 2. Waqf / punctuation split ───────────────────────────────────────
    raw_ar = [s.strip() for s in _AR_SPLIT_RE.split(arabic) if s.strip()]
    ar_parts = _merge_short(raw_ar) if len(raw_ar) >= 2 else raw_ar

    if len(ar_parts) >= 2:
        en_parts = [s.strip() for s in re.split(r'(?<=[,;:\u2014])\s*', english) if s.strip()]
        if len(ar_parts) == len(en_parts):
            return list(zip(ar_parts, en_parts))
        # English count differs — show full English on every Arabic chunk
        return [(ar, english) for ar in ar_parts]

    # ── 3. Word-count fallback ────────────────────────────────────────────
    chunk_size = 9
    ar_parts = [
        " ".join(ar_words[i: i + chunk_size])
        for i in range(0, len(ar_words), chunk_size)
    ]
    return [(ar, english) for ar in ar_parts]
