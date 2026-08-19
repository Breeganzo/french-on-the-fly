"""Pronunciation analysis: word-level diff vs target + basic audio metrics.

Approach: the learner's audio is transcribed by Whisper; if they pronounce a
word badly, Whisper hears something else (or nothing). We align the heard
words with the target words to grade each word, and extract pace/pitch/energy
metrics from the WAV for pacing & intonation feedback. The LLM coach then
turns this evidence into physical "say it this way" tips.
"""
import difflib
import io
import re
import unicodedata
import wave

import numpy as np

_PUNCT = re.compile(r"[^\w\s'’-]", re.UNICODE)


def normalize(text: str) -> str:
    text = text.lower().replace("’", "'")
    text = _PUNCT.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def words(text: str) -> list[str]:
    return normalize(text).split()


def _similar(a: str, b: str) -> float:
    """Similarity that forgives accent differences (Whisper often normalizes)."""
    if a == b:
        return 1.0
    a2, b2 = strip_accents(a), strip_accents(b)
    if a2 == b2:
        return 0.95
    return difflib.SequenceMatcher(None, a2, b2).ratio()


def word_diff(target: str, heard: str) -> list[dict]:
    """Grade each target word: good (>=0.85), close (>=0.5), miss."""
    tw, hw = words(target), words(heard)
    sm = difflib.SequenceMatcher(None, [strip_accents(w) for w in tw],
                                 [strip_accents(w) for w in hw])
    graded = [{"word": w, "grade": "miss", "heard": ""} for w in tw]
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                graded[i1 + k].update(grade="good", heard=hw[j1 + k])
        elif op == "replace":
            for k in range(i2 - i1):
                h = hw[j1 + k] if j1 + k < j2 else ""
                s = _similar(tw[i1 + k], h) if h else 0
                graded[i1 + k].update(
                    grade="good" if s >= 0.85 else "close" if s >= 0.5 else "miss",
                    heard=h,
                )
    return graded


def score_from_diff(graded: list[dict]) -> float:
    if not graded:
        return 0.0
    pts = {"good": 1.0, "close": 0.5, "miss": 0.0}
    return round(100 * sum(pts[g["grade"]] for g in graded) / len(graded), 1)


# ---------------- audio metrics (WAV from st.audio_input) ----------------

def audio_metrics(wav_bytes: bytes, n_target_syllables: int | None = None) -> dict:
    """Duration, speaking time, pace, mean pitch, pitch variation (intonation liveliness)."""
    try:
        with wave.open(io.BytesIO(wav_bytes)) as w:
            sr = w.getframerate()
            n = w.getnframes()
            ch = w.getnchannels()
            width = w.getsampwidth()
            raw = w.readframes(n)
        dtype = {1: np.int8, 2: np.int16, 4: np.int32}.get(width, np.int16)
        x = np.frombuffer(raw, dtype=dtype).astype(np.float32)
        if ch > 1:
            x = x.reshape(-1, ch).mean(axis=1)
        x /= (np.abs(x).max() + 1e-9)
        dur = len(x) / sr
    except Exception:
        return {}

    # voiced-frame detection by energy
    frame = int(sr * 0.03)
    if frame == 0 or len(x) < frame * 4:
        return {"duration_s": round(dur, 2)}
    nf = len(x) // frame
    frames = x[: nf * frame].reshape(nf, frame)
    rms = np.sqrt((frames ** 2).mean(axis=1))
    thresh = max(0.02, np.median(rms) * 0.6)
    voiced = rms > thresh
    speech_s = float(voiced.sum() * frame / sr)

    # rough pitch via autocorrelation on voiced frames (75–400 Hz band)
    pitches = []
    lo, hi = int(sr / 400), int(sr / 75)
    for i in np.where(voiced)[0][::3]:
        f = frames[i] - frames[i].mean()
        ac = np.correlate(f, f, "full")[frame - 1:]
        if hi >= len(ac):
            continue
        seg = ac[lo:hi]
        if len(seg) and ac[0] > 0:
            peak = int(np.argmax(seg)) + lo
            if ac[peak] / ac[0] > 0.3:
                pitches.append(sr / peak)
    m = {
        "duration_s": round(dur, 2),
        "speech_s": round(speech_s, 2),
    }
    if pitches:
        p = np.array(pitches)
        m["pitch_hz_mean"] = int(p.mean())
        m["pitch_variation"] = round(float(p.std() / (p.mean() + 1e-9)), 2)  # ~intonation liveliness
    if n_target_syllables and speech_s > 0.2:
        m["syllables_per_s"] = round(n_target_syllables / speech_s, 1)
        m["natural_range"] = "4-7 syllables/s is natural French"
    return m


def estimate_syllables(text: str) -> int:
    """Very rough French syllable count (vowel groups)."""
    t = strip_accents(normalize(text))
    groups = re.findall(r"[aeiouy]+", t)
    return max(1, len(groups))


def analyze(target: str, heard: str, wav_bytes: bytes | None = None) -> dict:
    graded = word_diff(target, heard)
    result = {
        "words": graded,
        "score": score_from_diff(graded),
        "metrics": audio_metrics(wav_bytes, estimate_syllables(target)) if wav_bytes else {},
    }
    return result
