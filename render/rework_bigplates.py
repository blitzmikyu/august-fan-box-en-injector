#!/usr/bin/env python3
"""v1.1.1 rework: title_01, title_02, mem_back, ch_title — the opaque big
background plates with the worst erasure defects.

title_02 strategy: manual tight strips per caption line + NS inpainting.
The v1.1.0 detection-based approach provably cannot separate white-outlined
captions from the washed pastel art (see CENSUS-1.1.1.md); strips constrain
the inpainted area to exactly the glyph rows so NS diffusion reconstructs
plausible soft art.

title_01 strategy: the menu captions sit over pale plaid and character art.
Same strip approach per caption line, with strips tightly fit to the measured
caption positions; the opaque menu buttons cover most of the zone in
gameplay, so the requirement is no glyph remnants + plausible fill.

mem_back strategy: the v1.1.0 renderer never erased the magenta header at
all. Detect the magenta/white header glyphs precisely (magenta hue is
highly distinctive), inpaint, retypeset SCENE REPLAY in canon style.

ch_title strategy: wider erase regions covering the full notice block,
precise glyph detection on the parchment (dark ink and blue pop are both
distinctive there), correct typography containment inside the panel.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import os as _os
def __windows_fonts_dir__():
    from pathlib import Path as _P
    if _os.name == 'nt':
        return _P(_os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts'
    for cand in (_P('/mnt/c/Windows/Fonts'),):
        if cand.exists():
            return cand
    return _P('/mnt/c/Windows/Fonts')
def __font_path__(name):
    here = _os.path.dirname(_os.path.abspath(__file__))
    cands = [_os.path.join(here, 'fonts', name),
             _os.path.join(here, '..', 'fonts', name)]
    if _os.name == 'nt':
        cands.append(_os.path.join(_os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', name))
    for extra in ('/mnt/c/Windows/Fonts', '/usr/share/fonts/truetype/dejavu',
                  '/usr/share/fonts/truetype/ubuntu', '/usr/share/fonts'):
        cands.append(_os.path.join(extra, name))
    for cand in cands:
        if _os.path.exists(cand):
            return cand
    raise SystemExit('required font not found: ' + name + ' — see README font notes')


sys.path.insert(0, str(Path(__file__).resolve().parent))
from toolkit.erasekit import dilate, inpaint_rgb, inpaint_alpha, verify_erasure
from toolkit.textrender import FontBook, fit_font, text_position_for_center, text_size
from toolkit.nsalpha import load_alpha_jpeg
from render_wave1 import OUT, QA, SRC, sha256
from render_wave4 import CH_NOTICE, CH_HINT, CH_RETURN, CH_FOOTER
from render_wave2 import wrap_to_width

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / 'rework_bigplates_report.json'
CENSUS = ROOT / 'census'

WHITE = (255, 255, 255)


# ------------------------------------------------------------ title_02 ----

# caption line strips measured on the original: (x0, y0, x1, y1) tightly
# bounding each baked caption line. y centers come from the script tile
# layout (rows at y99/127/158/190/219/249 left, y99/127/158/190/219 right,
# quiz y~368, chronicle y~488, return y~539). Lines are ~24px tall.
# caption strips measured by shadow-density profiling (measure_exact.py):
# left rows y102-126/132-159/162-189/192-218/222-248/252-279, right col same
# pitch, quiz y372-398, chronicle y492-518, return y543-570.
T02_NS_STRIPS = [
    (55, 98, 395, 130), (55, 128, 330, 162), (55, 158, 260, 192),
    (55, 188, 340, 222), (55, 218, 340, 252), (55, 248, 370, 283),
    (390, 98, 630, 130), (390, 128, 700, 162), (390, 158, 670, 192),
    (390, 188, 570, 222), (390, 218, 650, 252),
]
# smooth-art zones use vertical interpolation instead of NS (NS pulls the
# dark cloth tones upward into visible streaks there)
T02_INTERP_STRIPS = [
    (55, 368, 350, 401),   # quiz caption over smooth blue cloth
    (55, 488, 420, 521),   # chronicle caption
    (545, 539, 796, 573),  # return caption
]

T02_HEADERS = [
    # (text, erase-strip, cx, cy) — erase strips tight around the green pop
    # headers; headers retypeset centered INSIDE the strip so nothing clips.
    ('SCENARIO CONTENTS', (32, 33, 360, 76), 195, 53),
    ('AUGUST QUIZ BATTLE', (32, 305, 420, 350), 225, 326),
    ('AUGUST WORKS SHOWCASE', (32, 427, 425, 470), 228, 447),
]


def interp_fill_strip(work: Image.Image, rect, rng) -> Image.Image:
    """Vertical per-column interpolation fill + horizontal knit blur.
    Best for strips over smooth low-frequency art (cloth, flat shading)."""
    from PIL import ImageFilter as _IF
    x0, y0, x1, y1 = rect
    arrf = np.asarray(work).astype(np.float32)
    h, w = arrf.shape[:2]
    pad = 5
    top_rows = arrf[max(0, y0 - pad):y0, x0:x1]
    bot_rows = arrf[y1:min(h, y1 + pad), x0:x1]
    top = top_rows.mean(axis=0) if len(top_rows) else bot_rows.mean(axis=0)
    bot = bot_rows.mean(axis=0) if len(bot_rows) else top
    band_h = y1 - y0
    nb = np.concatenate([top_rows.reshape(-1, 3), bot_rows.reshape(-1, 3)], axis=0)
    grain = max(1.5, min(6.0, float(nb.std(axis=0).mean()) * 0.25))
    fill = np.zeros((band_h, x1 - x0, 3), dtype=np.float32)
    for i in range(band_h):
        t = (i + 1) / (band_h + 1)
        fill[i] = top * (1 - t) + bot * t + rng.normal(0, grain, (x1 - x0, 3))
    arrf[y0:y1, x0:x1] = fill
    res = Image.fromarray(np.clip(arrf, 0, 255).astype(np.uint8), 'RGB')
    band = res.crop((x0, y0, x1, y1)).filter(_IF.GaussianBlur(2.0))
    res.paste(band, (x0, y0))
    return res


def ns_blur_composite(work: Image.Image, strips) -> Image.Image:
    """NS inpaint the strips, then feather-composite a mildly blurred copy
    inside the strip interiors — kills comb teeth, keeps edges natural."""
    import cv2
    arr = np.asarray(work).astype(np.int16)
    mask = np.zeros(arr.shape[:2], dtype=bool)
    for (x0, y0, x1, y1) in strips:
        mask[y0:y1, x0:x1] = True
    ns = inpaint_rgb(work, mask, radius=6.0, method='ns')
    ns_arr = np.asarray(ns).astype(np.float32)
    blur = cv2.GaussianBlur(ns_arr, (0, 0), sigmaX=2.2, sigmaY=2.2)
    zone = np.zeros(arr.shape[:2], dtype=np.float32)
    for (x0, y0, x1, y1) in strips:
        zone[y0 + 3:y1 - 3, x0 + 3:x1 - 3] = 1.0
    zone = cv2.GaussianBlur(zone, (0, 0), sigmaX=2.0, sigmaY=2.0)[:, :, None]
    out_arr = ns_arr * (1 - zone) + blur * zone
    return Image.fromarray(np.clip(out_arr, 0, 255).astype(np.uint8), 'RGB')


def render_title02(book: FontBook) -> dict:
    src = Image.open(SRC / 'title_02.png').convert('RGB')
    arr0 = np.asarray(src).astype(np.int16)
    rng = np.random.default_rng(3)

    work = src.copy()
    for rect in T02_INTERP_STRIPS:
        work = interp_fill_strip(work, rect, rng)
    header_strips = [h[1] for h in T02_HEADERS]
    work = ns_blur_composite(work, T02_NS_STRIPS + header_strips)

    detail = {'strips': len(T02_NS_STRIPS) + len(T02_INTERP_STRIPS) + len(header_strips), 'headers': []}

    draw = ImageDraw.Draw(work)
    for text, (x0, y0, x1, y1), cx, cy in T02_HEADERS:
        maxw = (x1 - x0) - 16
        font, size = fit_font(book, 'rounded_bold', text, max_width=maxw,
                              max_height=(y1 - y0) - 8, start_size=26, min_size=11, stroke_width=2)
        strip_cx = (x0 + x1) / 2
        xy = text_position_for_center(font, text, strip_cx, cy, 2)
        xy = (max(x0 + 4, xy[0]), xy[1])
        draw.text((xy[0] + 1, xy[1] + 2), text, font=font, fill=(60, 80, 60),
                  stroke_width=2, stroke_fill=(60, 80, 60))
        draw.text(xy, text, font=font, fill=(40, 170, 70), stroke_width=2, stroke_fill=WHITE)
        detail['headers'].append({'text': text, 'xy': xy, 'size': size})

    out = OUT / 'title_02.jpg'
    work.save(out, format='JPEG', quality=95, subsampling=0, optimize=True)
    detail['recipe'] = 'v111-hybrid-strip-fill'
    detail['output_sha256'] = sha256(out)
    return detail


# ------------------------------------------------------------ title_01 ----

# menu caption lines on title_01: six lines at x610-798, measured centers:
# start y~103, continue y~133, CG-mode y~164, scene-replay-mode y~195,
# config y~226, quit y~258 — each ~26px tall, right-aligned ending
# near x790. Captions start x~640 for the longest.
T01_STRIPS = [
    (625, 86, 799, 117),
    (625, 117, 799, 148),
    (625, 148, 799, 179),
    (625, 179, 799, 210),
    (625, 210, 799, 241),
    (625, 241, 799, 278),
]


def render_title01(book: FontBook) -> dict:
    """Vertical interpolation fill per caption-row strip.

    Detection-based masking is impossible here (the pale plaid background is
    the same bright neutral as the glyph fill), and NS/telea inpainting of the
    wide strips streaks badly across the chibi art. Interpolation produces a
    soft watercolor wash that reads naturally; the opaque menu buttons cover
    the zone center in gameplay. See CENSUS-1.1.1.md for the full analysis.
    """
    src = Image.open(SRC / 'title_01.png').convert('RGB')
    rng = np.random.default_rng(3)
    work = src.copy()
    for rect in T01_STRIPS:
        work = interp_fill_strip(work, rect, rng)
    detail = {'strips': len(T01_STRIPS)}
    out = OUT / 'title_01.jpg'
    work.save(out, format='JPEG', quality=95, subsampling=0, optimize=True)
    detail['recipe'] = 'v111-strip-interpolation'
    detail['output_sha256'] = sha256(out)
    return detail


# ------------------------------------------------------------ mem_back ----

def render_mem_back(book: FontBook) -> dict:
    """Erase the magenta H-scene-replay-mode header completely, retypeset.

    Magenta is highly distinctive: strong r+b, weak g. The white outline is
    caught by proximity dilation. The header spans x~15-390 y~28-62."""
    src = Image.open(SRC / 'mem_back.png').convert('RGB')
    arr = np.asarray(src).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    zone = np.zeros(arr.shape[:2], dtype=bool)
    zone[24:84, 8:405] = True  # measured: glyphs x20-390 y31-77 + outline pad
    magenta = (r > 170) & (b > 110) & (g < 170) & ((r - g) > 45) & zone
    white = (r > 225) & (g > 225) & (b > 225) & zone
    seed = magenta.copy()
    grow = dilate(seed, 3)
    # include white outline pixels adjacent to magenta cores, plus the pink
    # antialias ramp and the violet drop shadow (r+b moderate, g low)
    pinkish = (r > 190) & ((r - g) > 20) & (g < 220) & zone
    shadow = (r > 120) & (b > 120) & (g < 150) & ((b - g) > 20) & zone
    mask = grow | ((white | pinkish | shadow) & dilate(grow, 3))
    mask = dilate(mask, 1) & zone

    work = inpaint_rgb(src, mask, radius=4.0, method='telea')
    detail = {'mask_frac_in_zone': float((mask & zone).sum() / max(1, zone.sum()))}
    detail['verify'] = verify_erasure(arr, np.asarray(work).astype(np.int16), mask)

    # retypeset: SCENE REPLAY in magenta pop with white outline, matching the
    # original design language. Original header left-aligned x~20, y center ~44.
    draw = ImageDraw.Draw(work)
    text = 'SCENE REPLAY'
    font, size = fit_font(book, 'rounded_bold', text, max_width=350, max_height=34,
                          start_size=32, min_size=14, stroke_width=2)
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=2)
    ty = int(round(44 - (bbox[1] + bbox[3]) / 2.0))
    xy = (18, ty)
    draw.text((xy[0] + 1, xy[1] + 2), text, font=font, fill=(90, 40, 80),
              stroke_width=2, stroke_fill=(90, 40, 80))
    draw.text(xy, text, font=font, fill=(255, 90, 200), stroke_width=2, stroke_fill=WHITE)
    detail['header'] = {'text': text, 'xy': xy, 'size': size}

    out = OUT / 'mem_back.jpg'
    work.save(out, format='JPEG', quality=95, subsampling=0, optimize=True)
    detail['recipe'] = 'v111-magenta-erase-retype'
    detail['output_sha256'] = sha256(out)
    return detail


# ------------------------------------------------------------ ch_title ----

def render_ch_title(book: FontBook) -> dict:
    """Chronicle menu plate — full rework of erasure + typography containment.

    The plate is parchment-tan panels. Captions are blue-pop with white
    outline, the notice is dark ink, the hint is small dark text. Erase
    regions must cover the FULL Japanese text extents (v1.1.0 missed the
    notice's first line and left brushstroke fragments at Binary Pot)."""
    work = Image.open(SRC / 'ch_title.png').convert('RGB')
    arr0 = np.asarray(work).astype(np.int16)
    r, g, b = arr0[:, :, 0], arr0[:, :, 1], arr0[:, :, 2]
    lum = arr0.mean(axis=2)
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    span = mx - mn

    full_mask = np.zeros(arr0.shape[:2], dtype=bool)

    def add_glyph_mask(x0, y0, x1, y1, kinds=('blue', 'white', 'dark')):
        zone = np.zeros(arr0.shape[:2], dtype=bool)
        zone[y0:y1, x0:x1] = True
        blue = (b > 150) & (b - r > 40) & (g < 200) & zone
        white = (span < 22) & (lum > 225) & zone
        dark = (lum < 120) & zone
        m = np.zeros_like(zone)
        if 'blue' in kinds:
            m |= blue
        if 'dark' in kinds:
            m |= dark
        seed = m.copy()
        grown = dilate(seed, 2)
        if 'white' in kinds:
            grown |= white & dilate(grown, 2)
        return dilate(grown, 1) & zone

    # franchise blocks — blue pop headers + white outlines + captions
    blocks = [
        # erase rect, generous enough to cover all glyph extents
        (50, 50, 425, 200),   # tsuki block
        (50, 205, 425, 335),  # princess holiday block
        (50, 340, 430, 470),  # binary pot block (incl brushstroke logotype)
    ]
    for rect in blocks:
        full_mask |= add_glyph_mask(*rect, kinds=('blue', 'white', 'dark'))

    # notice block: dark ink on parchment — measured 4 lines y460-517
    full_mask |= add_glyph_mask(50, 455, 430, 525, kinds=('dark',))
    # hint text x500-710 y385-435 small dark
    full_mask |= add_glyph_mask(495, 380, 715, 440, kinds=('dark',))
    # return caption: blue pop with white outline
    full_mask |= add_glyph_mask(490, 455, 715, 510, kinds=('blue', 'white'))
    # footer logotype: blue pop + white outline + navy shadow at y542-600.
    # the panel bottom border (dark horizontal line) ends ~y540, so restricting
    # the zone to y542+ protects it while catching the whole logotype.
    full_mask |= add_glyph_mask(25, 542, 575, 600, kinds=('blue', 'white', 'dark'))

    work2 = inpaint_rgb(work, full_mask, radius=4.0, method='telea')
    # restore the parchment panel's bottom border rows that the footer erase
    # zone overlaps: the border is structural, not text
    arr_w2 = np.asarray(work2).copy()
    arr_orig = np.asarray(work)
    arr_w2[533:541, 40:430] = arr_orig[533:541, 40:430]
    work2 = Image.fromarray(arr_w2)
    detail = {'verify': verify_erasure(arr0, np.asarray(work2).astype(np.int16), full_mask)}

    draw = ImageDraw.Draw(work2)

    def pop_text(text, cx, cy, max_w, max_h, fill, stroke, start=24, sw=2):
        font, size = fit_font(book, 'rounded_bold', text, max_width=max_w, max_height=max_h,
                              start_size=start, min_size=9, stroke_width=sw)
        bbox = draw.textbbox((0, 0), text, font=font, stroke_width=sw)
        tx = int(round(cx - (bbox[0] + bbox[2]) / 2.0))
        ty = int(round(cy - (bbox[1] + bbox[3]) / 2.0))
        draw.text((tx + 1, ty + 2), text, font=font, fill=(70, 60, 80), stroke_width=sw, stroke_fill=(70, 60, 80))
        draw.text((tx, ty), text, font=font, fill=fill, stroke_width=sw, stroke_fill=stroke)
        return {'text': text, 'xy': (tx, ty), 'size': size}

    def left_text(text, x, cy, max_w, max_h, fill, stroke, start=18, sw=1):
        font, size = fit_font(book, 'rounded_bold', text, max_width=max_w, max_height=max_h,
                              start_size=start, min_size=9, stroke_width=sw)
        bbox = draw.textbbox((0, 0), text, font=font, stroke_width=sw)
        ty = int(round(cy - (bbox[1] + bbox[3]) / 2.0))
        draw.text((x, ty), text, font=font, fill=fill, stroke_width=sw, stroke_fill=stroke)
        return {'text': text, 'xy': (x, ty), 'size': size}

    blue = (80, 140, 255)
    blue_edge = (230, 240, 255)
    CH_BLOCKS = [
        {'header': 'Tsuki wa Higashi ni Hi wa Nishi ni', 'sub': '~Operation Sanctuary~',
         'hy': 82, 'sy': 112, 'captions': [('CHARACTERS', 148), ('BACKGROUNDS & MORE', 176)]},
        {'header': 'Princess Holiday', 'sub': "~Korogaru Ringotei Sen'ya Ichiya~",
         'hy': 238, 'sy': 266, 'captions': [('CHARACTERS', 296), ('BACKGROUNDS & MORE', 322)]},
        {'header': 'Binary Pot', 'sub': None,
         'hy': 388, 'sy': None, 'captions': [('CHARACTERS', 425), ('BACKGROUNDS & MORE', 450)]},
    ]
    entries = []
    for blk in CH_BLOCKS:
        entries.append(pop_text(blk['header'], 237, blk['hy'], 350, 30, blue, blue_edge, start=23))
        if blk['sub']:
            entries.append(pop_text(blk['sub'], 237, blk['sy'], 330, 24, blue, blue_edge, start=17))
        for caption, cy in blk['captions']:
            entries.append(left_text(caption, 100, cy, 300, 22, (90, 150, 240), (235, 240, 255), start=16))
    detail['blocks'] = entries

    # notice: wrapped INSIDE the panel — original notice spans y460-517, and
    # the English is longer; fit by shrinking the font until contained.
    for nsize in (11, 10, 9):
        lines = wrap_to_width(book, 'small_regular', nsize, CH_NOTICE, 350)
        font = book.font('small_regular', nsize)
        heights = [text_size(font, line, 0)[1] for line in lines]
        total = sum(heights) + 3 * (len(lines) - 1)
        if total <= 64:
            break
    y = 458 + max(0, (522 - 458 - total) // 2)
    positions = []
    for line, lh in zip(lines, heights):
        draw.text((64, int(round(y))), line, font=font, fill=(60, 45, 40))
        positions.append({'text': line, 'y': int(round(y))})
        y += lh + 3
    detail['notice'] = positions

    detail['hint'] = pop_text(CH_HINT, 600, 408, 290, 40, (245, 245, 250), (90, 90, 110), start=15)
    detail['return'] = pop_text(CH_RETURN, 600, 482, 280, 30, (110, 170, 255), (240, 245, 255), start=22)
    # footer: large blue pop with white outline, left-aligned like the original
    font, fsize = fit_font(book, 'rounded_bold', CH_FOOTER, max_width=430, max_height=34,
                           start_size=32, min_size=14, stroke_width=2)
    bbox = draw.textbbox((0, 0), CH_FOOTER, font=font, stroke_width=2)
    ftx = 40
    fty = int(round(568 - (bbox[1] + bbox[3]) / 2.0))
    draw.text((ftx + 2, fty + 3), CH_FOOTER, font=font, fill=(40, 50, 110), stroke_width=2, stroke_fill=(40, 50, 110))
    draw.text((ftx, fty), CH_FOOTER, font=font, fill=(110, 170, 255), stroke_width=2, stroke_fill=(245, 248, 255))
    detail['footer'] = {'text': CH_FOOTER, 'xy': (ftx, fty), 'size': fsize}

    out = OUT / 'ch_title.jpg'
    work2.save(out, format='JPEG', quality=95, subsampling=0, optimize=True)
    detail['recipe'] = 'v111-full-erasure-retype'
    detail['output_sha256'] = sha256(out)
    return detail


def main():
    book = FontBook()
    report = {'format': 'rework-bigplates-v111', 'files': {}}
    for name, fn in [('title_02.jpg', render_title02),
                     ('title_01.jpg', render_title01),
                     ('mem_back.jpg', render_mem_back),
                     ('ch_title.jpg', render_ch_title)]:
        detail = fn(book)
        report['files'][name] = detail
        print(f'{name}: verify={detail.get("verify")} sha={detail["output_sha256"][:16]}')
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('done ->', REPORT)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())