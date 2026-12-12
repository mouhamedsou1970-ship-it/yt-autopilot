"""Timing utilities for Arabic scripts and voiceovers."""
import json, os, re, subprocess
import numpy as np

AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
AR_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي", "گ": "ك", "ڤ": "ف", "پ": "ب", "چ": "ج"})


def norm(w):
    w = w.lower().replace("’", "'").translate(AR_DIGITS)
    w = re.sub(r"[ً-ٰٟـ]", "", w).translate(AR_FOLD)
    w = re.sub(r"[^a-z0-9'ء-ي]+", "", w)
    return w.strip("'")


def strip_al(w):
    w = norm(w)
    for p in ("وال", "فال", "بال", "كال", "لل", "ال"):
        if w.startswith(p) and len(w) - len(p) >= 2: return w[len(p):]
    return w


def load_audio(path, sr=16000):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def build_timing_from_whisper(scenes, whisper_segs, duration):
    """Maps scenes + Whisper segments into trickat-stickman timing.json."""
    n = len(scenes)
    out = []
    if whisper_segs and len(whisper_segs) >= n:
        for i, sc in enumerate(scenes):
            w_seg = whisper_segs[i]
            st = float(w_seg.get("start", i * (duration / n)))
            en = float(w_seg.get("end", (i + 1) * (duration / n)))
            if i == n - 1:
                en = max(en, duration - 0.1)
            txt = sc.get("text", "")
            ws = txt.split()
            span = max(0.25, en - st)
            words = [
                {"w": w, "n": norm(w), "t": round(st + span * (j / max(1, len(ws))), 3)}
                for j, w in enumerate(ws) if norm(w)
            ]
            out.append({"i": i, "text": txt, "start": round(st, 3), "end": round(en, 3), "words": words})
    else:
        # Proportional syllable-weighted placement across actual duration
        weights = [max(4, len(sc.get("text", ""))) for sc in scenes]
        tot_w = sum(weights) or 1
        cur = 0.0
        for i, sc in enumerate(scenes):
            dur = duration * (weights[i] / tot_w)
            st = cur
            en = min(duration, cur + dur - 0.05)
            cur += dur
            txt = sc.get("text", "")
            ws = txt.split()
            span = max(0.25, en - st)
            words = [
                {"w": w, "n": norm(w), "t": round(st + span * (j / max(1, len(ws))), 3)}
                for j, w in enumerate(ws) if norm(w)
            ]
            out.append({"i": i, "text": txt, "start": round(st, 3), "end": round(en, 3), "words": words})
    return {"duration": round(duration, 3), "method": "whisper_mapped", "sentences": out}
