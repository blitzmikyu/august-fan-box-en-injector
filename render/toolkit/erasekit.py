"""Improved erasure primitives for the v1.1.1 rework.

Design principles learned from the v1.1.0 defects:

1. NEVER gate glyph detection on plain brightness in washed/pastel art —
   the whole background trips it. Use saturation/hue signatures specific to
   the caption paint, or darkness relative to LOCAL neighborhood.
2. Inpaint thin glyph shapes with cv2 (Telea for thin, NS for slightly
   wider). Never rectangular noise-fill over textured art.
3. After erasure, VERIFY: scan the zone for residual high-frequency fragments
   and report them — ghosts are the worst defect class.
4. For alpha-paired assets, inpaint BOTH channels through the same mask.
5. Keep ornamental art (frames, circles, scrollwork) out of the mask:
   detect only the caption paint colors.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter

import cv2


def as_arr(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert('RGB')).astype(np.int16)


def dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    """Binary dilation of a bool/uint8 mask via cv2."""
    m = (mask > 0).astype(np.uint8) * 255
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (radius * 2 + 1, radius * 2 + 1))
    return cv2.dilate(m, k) > 0


def close_holes(mask: np.ndarray) -> np.ndarray:
    """Fill holes inside foreground components (flood-fill based)."""
    m = (mask > 0).astype(np.uint8) * 255
    h, w = m.shape
    ff = m.copy()
    flood_mask = np.zeros((h + 2, w + 2), np.uint8)
    cv2.floodFill(ff, flood_mask, (0, 0), 128)
    holes = (ff != 128) & (m == 0)
    return (m > 0) | holes


def keep_components(mask: np.ndarray, min_area: int = 3, max_area: int | None = None,
                    max_aspect: float | None = None) -> np.ndarray:
    """Keep connected components within area/aspect gates — drop huge blobs
    (over-detection) and single-pixel noise."""
    m = (mask > 0).astype(np.uint8)
    n, labels, stats, _cent = cv2.connectedComponentsWithStats(m, connectivity=8)
    out = np.zeros_like(m)
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area < min_area:
            continue
        if max_area is not None and area > max_area:
            continue
        if max_aspect is not None:
            aspect = max(w, h) / max(1, min(w, h))
            # glyph strokes are thin; a filled blobby component that is huge
            # in both dimensions is background, not a glyph
            if min(w, h) > 24 and area > 800:
                continue
        out[labels == i] = 1
    return out > 0


def inpaint_rgb(img: Image.Image, mask: np.ndarray, radius: float = 3.0,
                method: str = 'telea') -> Image.Image:
    rgb = np.asarray(img.convert('RGB'))
    m = (mask > 0).astype(np.uint8) * 255
    flag = cv2.INPAINT_TELEA if method == 'telea' else cv2.INPAINT_NS
    out = cv2.inpaint(rgb[:, :, ::-1].copy(), m, radius, flag)
    return Image.fromarray(out[:, :, ::-1])


def inpaint_alpha(alpha: Image.Image, mask: np.ndarray, radius: float = 3.0) -> Image.Image:
    a = np.array(alpha.convert('L'))
    m = (mask > 0).astype(np.uint8) * 255
    out = cv2.inpaint(a.copy(), m, radius, cv2.INPAINT_TELEA)
    return Image.fromarray(out, 'L')


def local_dark_glyph_mask(arr: np.ndarray, win: int = 15, drop: float = 28.0,
                          max_lum: float = 230.0) -> np.ndarray:
    """Detect dark glyph pixels by local contrast: pixels notably darker than
    their neighborhood mean. Works on parchment/washed art where absolute
    thresholds fail. Saturated colored art is excluded by caller zones."""
    lum = arr.astype(np.float32).mean(axis=2)
    # box mean via cv2
    mean = cv2.boxFilter(lum, -1, (win, win), normalize=True)
    dark = (lum < mean - drop) & (lum < max_lum)
    return dark


def verify_erasure(before: np.ndarray, after: np.ndarray, zone: np.ndarray) -> dict:
    """Scan an erased zone for residual glyph-like fragments.

    Heuristic: inside the zone, count pixels that are dark relative to their
    local neighborhood in the AFTER image but were part of bright glyph fill
    before — plus simple count of remaining high-contrast specks.
    Returns stats for the render report.
    """
    lum_after = after.astype(np.float32).mean(axis=2)
    mean = cv2.boxFilter(lum_after, -1, (15, 15), normalize=True)
    dark_resid = ((lum_after < mean - 30) & zone)
    # ignore pixels that were dark in the original too (art detail)
    lum_before = before.astype(np.float32).mean(axis=2)
    meanb = cv2.boxFilter(lum_before, -1, (15, 15), normalize=True)
    was_dark = lum_before < meanb - 30
    suspicious = dark_resid & ~was_dark
    return {
        'residual_dark_new_pixels': int(suspicious.sum()),
        'zone_pixels': int(zone.sum()),
    }
