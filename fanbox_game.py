"""August Fan Box image pipeline driver — validated wave+rework order.

waves 1-4 render from src-png originals into replacements/; the five rework
passes re-render their targets from the same originals with the corrected
v1.1.1 recipes and overwrite the wave outputs. Execution order requirement:
each rework after the wave that first writes the file — satisfied by running
all waves first.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

WAVES = ["render_wave1.py", "render_wave2.py", "render_wave3.py", "render_wave4.py"]
REWORKS = ["rework_bigplates.py", "rework_chrome.py", "rework_strips.py",
           "rework_sysback.py", "rework_sysshort.py"]

# render_wave3/rework scripts use cv2 inpainting; render_wave2/3 use cv2 too
ARCHIVES = ["arc.nsa", "arc7.nsa"]


def run(img_work: Path, log) -> dict:
    def runscript(script):
        r = subprocess.run([sys.executable, str(img_work / script)],
                           capture_output=True, text=True, cwd=str(img_work))
        if r.returncode:
            print(r.stdout[-1500:])
            print(r.stderr[-2500:], file=sys.stderr)
            raise RuntimeError(f"August Fan Box render step failed: {script}")
        return r

    for script in WAVES + REWORKS:
        runscript(script)
    log(f"fanbox waves+reworks complete: {len(WAVES) + len(REWORKS)} passes")

    outputs = {}
    out = img_work / "replacements"
    for p in sorted(out.glob("*.jpg")):
        outputs[p.name] = p
    return outputs
