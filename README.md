# August Fan Box — English PC injector (kotohako translation v1.2.0)

This toolkit applies the kotohako English translation of **August Fan Box** to your
own legally-owned copy of the game. It ships **no game content whatsoever** —
no original script, no original or edited images. Every byte of game data it
produces is transformed on your own machine from your own files.

v1.2.0 uses the runtime **chrome-text overlay** system: the game's
original menu and UI artwork is left completely untouched, and an
overlay-capable engine draws the translated captions over the retail art at
runtime from `chrome_text.jsonl`. No menu/UI images are re-typeset or replaced.

## What you need

1. **A legal copy of August Fan Box** installed on your PC. This translation is
   keyed to one exact original release; see "Troubleshooting" if yours differs.
2. **Python 3.10 or newer**: <https://www.python.org/downloads/> (Windows
   installer works; on Linux use your distribution's python3). No third-party
   Python packages are needed.
3. **An overlay-capable ONScripter-Yuri engine** that reads `chrome_text.jsonl`
   (the chrome-text overlay layer from the kotohako NScripter-Yuri patch
   series, also embedded in the Kotohako Android app). Upstream engines that
   do not know about `chrome_text.jsonl` will still play the English script,
   but the menu/UI captions will stay Japanese unless the overlay file is
   supported. This toolkit does not include an engine.

## How to use

Open a terminal (on Windows: PowerShell or Command Prompt) in this directory
and run:

```
python3 inject.py --game-dir "C:\path\to\AUGUST Fan Box"
```

pointing at the folder containing your game's `nscript.dat` and `arc*.nsa`
files. The tool will:

1. verify your `nscript.dat` is the exact original this translation targets;
2. inject the English script translation;
3. copy the runtime caption overlay (`chrome_text.jsonl`) beside the script;
4. write a complete patched copy of the game to `AUGUST Fan Box-en`
   beside the original. Your original installation is never modified, and
   the original game images inside `arc*.nsa` are never altered.

When it finishes, run the `-en` copy with your overlay-capable ONScripter-Yuri
executable.

### Options

- `--output-dir PATH` — choose where the patched copy goes.
- `--in-place` — patch inside the original directory instead of copying.
  The original `nscript.dat` is backed up as `nscript.ja.dat` and any original
  loose overlay file it replaces is backed up with a `.ja` suffix.
- `--skip-images` — accepted for compatibility; this toolkit ships no image
  typesetting at all.
- `--keep-work` — keep intermediate files for inspection.

## What the patched copy contains

The output is your original game plus:

- `nscript.dat` — the English script (original backed up as `nscript.ja.dat`);
- `chrome_text.jsonl` — runtime caption overlay rows (positions, colours,
  caption text and erase masks) for the game's original menu/UI surfaces.
  Nothing inside your `.nsa` archives is modified, and no loose `.jpg`
  replacement images are written.

## Troubleshooting

**"not the original script this translation targets"** — the injection is
keyed to the exact original `nscript.dat` (sha256 `70890b9d31ee6ddb…`).
If yours differs, your copy is a different edition, or it has already been
patched or modified. Reinstall a clean original copy. If you are certain your
copy is a legitimate unmodified original, please report your file's hash to
the project.

**Menus are still Japanese but story text is English** — your engine build
does not read `chrome_text.jsonl`; use an overlay-capable ONScripter-Yuri
build.

**Windows vs Linux/macOS** — the tool runs anywhere Python runs. Paths with
spaces are fine as long as you quote them.

## Licensing and distribution

The translation text, the chrome-text overlay table, and this tooling are the
kotohako project's own creative work, distributed under CC BY-SA 4.0. No
copyrighted material from the original game is included in this toolkit or
needed from any source other than your own legally-owned copy. Please do not
redistribute the patched game copy it produces — it contains your game data.
