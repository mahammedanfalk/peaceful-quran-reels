"""
Samples a video frame and determines adaptive text color based on brightness.
"""
import numpy as np
from PIL import Image


def get_frame_brightness(frame: np.ndarray) -> float:
    """
    Calculate perceived brightness of a video frame (0.0 dark – 1.0 bright).
    Uses standard luminance formula.
    """
    # frame shape: (H, W, 3) or (H, W, 4)
    rgb = frame[:, :, :3].astype(np.float32) / 255.0
    luminance = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
    return float(np.mean(luminance))


def get_dominant_brightness(video_path: str) -> float:
    """
    Sample several frames from the video and return average brightness.
    Avoids loading the full video — uses imageio directly.
    """
    try:
        import imageio.v3 as iio
        # Read a few frames spread across the video
        reader = iio.imiter(video_path, plugin="pyav")
        brightnesses = []
        for i, frame in enumerate(reader):
            if i % 30 == 0:   # sample every 30th frame
                brightnesses.append(get_frame_brightness(frame))
            if len(brightnesses) >= 8:
                break
        return float(np.mean(brightnesses)) if brightnesses else 0.4
    except Exception:
        return 0.4  # default: assume mid-dark


def choose_text_colors(brightness: float) -> dict:
    """
    Return a color palette based on background brightness.
    Returns RGBA tuples for primary text, secondary text, and shadow.
    """
    if brightness < 0.35:
        # Dark background — use warm cream white
        return {
            "primary":   (255, 248, 220, 255),   # cornsilk white
            "secondary": (220, 210, 180, 230),   # warm light cream
            "shadow":    (0,   0,   0,   200),
            "divider":   (200, 170, 100, 180),   # soft gold
            "backdrop":  (0,   0,   0,   130),
        }
    elif brightness < 0.6:
        # Mid-tone background — white with stronger shadow
        return {
            "primary":   (255, 255, 255, 255),
            "secondary": (240, 235, 215, 240),
            "shadow":    (0,   0,   0,   220),
            "divider":   (220, 190, 120, 200),
            "backdrop":  (0,   0,   0,   160),
        }
    else:
        # Light background — use dark warm tones
        return {
            "primary":   (25,  18,  8,   255),   # deep warm brown
            "secondary": (60,  45,  20,  230),
            "shadow":    (255, 255, 255, 160),
            "divider":   (100, 75,  20,  200),
            "backdrop":  (255, 255, 255, 120),
        }
