#!/usr/bin/env python3
"""Post-process the patched August Fan Box script (PC injector toolkit edition).

Runs after build_patches nscripter has re-wrapped the ADV text rows.
Both input and output are XOR-0x84-encoded nscript.dat images.

Copyright-clean reengineering (2026-12-29 offset-keying lane): every
content substitution — the 406 mov/system/quiz script literals, the two
initialize_all save-slot templates, and all 7,870 speaker nameplates — is
positional now, keyed by absolute original script line number (+ quoted
literal index), applied in inject.py's pre-patch step against the validated
pristine original before the paginating rebuild. Zero Japanese text ships in
this toolkit. What remains here is the single position-independent engine
directive:

1. english-mode directive insertion after *define (same as BP/PH/Tsuki).

Usage: python3 postprocess_fanbox.py <infile> <outfile> [merged-jsonl]
(merged-jsonl argument accepted for pipeline compatibility; not needed)
"""
import sys

from pathlib import Path
from injectlib import load_script, encode_text


def insert_english_mode(lines):
    out = []
    done = False
    for line in lines:
        out.append(line)
        if not done and line.strip() == '*define':
            out.append('english')
            done = True
    return out, done


def main():
    infile, outfile = sys.argv[1], sys.argv[2]
    text = load_script(Path(infile))
    lines = text.splitlines()

    lines, eng = insert_english_mode(lines)
    print('english-mode directive inserted:', eng)

    Path(outfile).parent.mkdir(parents=True, exist_ok=True)
    Path(outfile).write_bytes(encode_text('\n'.join(lines) + '\n'))
    print('wrote', outfile)


if __name__ == '__main__':
    main()
