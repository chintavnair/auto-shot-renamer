"""Rename takes to SceneXX_ShotYY_TakeZZ by listening to the first seconds of audio."""
import argparse
import csv
import re
import sys
from datetime import datetime
from pathlib import Path

EXTS = {".mov", ".mp4", ".m4v", ".mxf", ".avi", ".mkv", ".wav", ".mp3", ".m4a", ".aif", ".aiff", ".flac"}
PROMPT = "Scene 12A, shot 3, take 2."

UNITS = {"zero": 0, "oh": 0, "o": 0, "one": 1, "two": 2, "to": 2, "too": 2, "three": 3, "four": 4, "for": 4,
         "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
         "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
         "nineteen": 19}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
LETTERS = {"apple": "A", "alpha": "A", "alfa": "A", "baker": "B", "bravo": "B", "charlie": "C", "dog": "D",
           "delta": "D", "easy": "E", "echo": "E", "fox": "F", "foxtrot": "F", "george": "G", "golf": "G"}
KEYWORDS = {"scene": "scene", "seen": "scene", "sin": "scene", "sc": "scene",
            "shot": "shot", "shop": "shot", "shut": "shot", "sh": "shot",
            "take": "take", "tape": "take", "tak": "take", "tk": "take"}


def _tokens(text):
    """Lowercase words; spoken numbers become digit tokens; keyword typos are fixed."""
    words = re.findall(r"[a-z]+|\d+", text.lower())
    out, i = [], 0
    while i < len(words):
        w = words[i]
        if w in KEYWORDS:
            out.append(KEYWORDS[w])
        elif w in TENS:
            n = TENS[w]
            if i + 1 < len(words) and 1 <= UNITS.get(words[i + 1], 0) <= 9:
                n += UNITS[words[i + 1]]
                i += 1
            out.append(str(n))
        elif w == "oh" and i + 1 < len(words) and 1 <= UNITS.get(words[i + 1], 0) <= 9:
            out.append(str(UNITS[words[i + 1]]))
            i += 1
        elif w in UNITS and w not in {"o", "to", "too", "for"}:
            out.append(str(UNITS[w]))
        elif w in LETTERS:
            out.append(LETTERS[w])
        else:
            out.append(w)
        i += 1
    return out


def parse_slate(text):
    """Return ((scene, letter), (shot, letter), take) or None if any part is missing."""
    toks = _tokens(text)
    found = {}
    for i, t in enumerate(toks):
        # the last "scene" wins (a slater restarts after a stumble); shot and take keep the first
        if t in ("scene", "shot", "take") and (t == "scene" or t not in found) and i + 1 < len(toks) and toks[i + 1].isdigit():
            num = int(toks[i + 1])
            nxt = toks[i + 2] if i + 2 < len(toks) else ""
            letter = nxt.upper() if len(nxt) == 1 and nxt.isalpha() and t != "take" else ""
            found[t] = (num, letter)
    if "take" in found:
        # shortcut: a missing scene or shot number falls back to its spoken description (max 6 words); take never does
        for kw in ("scene", "shot"):
            if kw in found or kw not in toks:
                continue
            words = []
            for t in toks[len(toks) - toks[::-1].index(kw):]:
                if t in ("scene", "shot", "take", "action"):
                    break
                words.append(t)
            if words:
                found[kw] = ("".join(w.capitalize() for w in words[:6]), "")
    if len(found) < 3:
        return None
    return found["scene"], found["shot"], found["take"][0]


def format_name(slate, ext):
    (sc, sl), (sh, shl), tk = slate
    pad = lambda n: n if isinstance(n, str) else f"{n:02d}"
    return f"Scene{pad(sc)}{sl}_Shot{pad(sh)}{shl}_Take{tk:02d}{ext}"


def find_files(paths):
    files = []
    for p in map(Path, paths):
        items = sorted(p.iterdir()) if p.is_dir() else [p]
        files += [f for f in items if f.is_file() and f.suffix.lower() in EXTS]
    return files


def read_audio(path, seconds):
    """Decode only the first `seconds` of the first audio stream as 16 kHz mono float32; None if no audio."""
    import av
    import numpy as np
    with av.open(str(path)) as c:
        if not c.streams.audio:
            return None
        rs = av.AudioResampler(format="flt", layout="mono", rate=16000)
        chunks, total = [], 0
        for frame in c.decode(audio=0):
            for f in rs.resample(frame):
                a = f.to_ndarray().reshape(-1)
                chunks.append(a)
                total += len(a)
            if total >= seconds * 16000:
                break
    return np.concatenate(chunks)[: seconds * 16000] if chunks else None


def plan(results):
    """results: [(path, heard, slate_or_None, note)] -> rows [(path, heard, new_name_or_None, status)]."""
    rows, claimed = [], set()
    for path, heard, slate, note in results:
        if note:
            rows.append((path, heard, None, note))
        elif slate is None:
            rows.append((path, heard, None, "no slate heard"))
        else:
            new = format_name(slate, path.suffix)
            target = path.with_name(new)
            if path.name == new:
                rows.append((path, heard, None, "already named"))
            elif target.exists() or target in claimed:
                rows.append((path, heard, new, "CONFLICT"))
            else:
                claimed.add(target)
                rows.append((path, heard, new, "ok"))
    return rows


def load_model(name="small.en", device="cpu"):
    from faster_whisper import WhisperModel
    return WhisperModel(name, device=device, compute_type="int8" if device == "cpu" else "float16")


def listen(path, model, seconds=15):
    """Return (heard, slate_or_None, note). note is non-empty when the file could not be heard."""
    try:
        audio = read_audio(path, seconds)
    except Exception as e:  # unreadable file must not stop the batch
        return "", None, f"read error: {e}"
    if audio is None:
        return "", None, "no audio"
    segs, _ = model.transcribe(audio, language="en", initial_prompt=PROMPT, vad_filter=True)
    heard = " ".join(s.text.strip() for s in segs)
    return heard, parse_slate(heard), ""


def rename(pairs):
    """pairs: [(path, new_name)]. Writes an undo CSV first, then renames. Returns the CSV path."""
    log = Path(pairs[0][0]).parent / f"shotrename_undo_{datetime.now():%Y%m%d_%H%M%S}.csv"
    with open(log, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["new_path", "old_path"])
        for p, n in pairs:
            w.writerow([p.with_name(n), p])
    for p, n in pairs:
        p.rename(p.with_name(n))
    return log


def clean_name(text, ext):
    """Validate a hand-typed file name; add ext if missing. Returns the name or None if invalid."""
    text = text.strip()
    if not text or re.search(r'[<>:"/\\|?*]', text) or text in (".", ".."):
        return None
    return text if text.lower().endswith(ext.lower()) else text + ext


def undo(log):
    with open(log, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            new, old = Path(row["new_path"]), Path(row["old_path"])
            if not new.exists() or old.exists():
                print(f"skip: {new.name} (missing, or {old.name} already exists)")
            else:
                new.rename(old)
                print(f"restored {old.name}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Rename takes to SceneXX_ShotYY_TakeZZ from the spoken slate.")
    ap.add_argument("paths", nargs="*", help="files or folders")
    ap.add_argument("--model", default="small.en")
    ap.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    ap.add_argument("--seconds", type=int, default=15)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--yes", action="store_true", help="skip confirmation")
    ap.add_argument("--undo", metavar="LOG.csv")
    a = ap.parse_args(argv)

    if a.undo:
        return undo(a.undo)
    files = find_files(a.paths)
    if not files:
        sys.exit("No supported media files found.")

    model = load_model(a.model, a.device)
    results = []
    for f in files:
        print(f"listening: {f.name}", file=sys.stderr)
        results.append((f, *listen(f, model, a.seconds)))

    rows = plan(results)
    for path, heard, new, status in rows:
        print(f"{path.name:30} | {heard[:45]!r:47} | {new or '-':32} | {status}")
    todo = [(p, n) for p, _, n, s in rows if s == "ok"]
    if a.dry_run or not todo:
        return print(f"{len(todo)} file(s) would be renamed.")
    if not a.yes and input(f"Rename {len(todo)} file(s)? [y/N] ").strip().lower() != "y":
        return print("Cancelled.")

    log = rename(todo)
    print(f"Renamed {len(todo)}. Undo: shotrename --undo \"{log}\"")


if __name__ == "__main__":
    main()
