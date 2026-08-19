"""Speech-to-text via Groq Whisper."""
from core.config import WHISPER_MODEL, get_groq_key


def transcribe(audio_bytes: bytes, filename: str = "speech.wav",
               language: str = "fr", verbose: bool = False):
    """Transcribe audio. Returns dict {text, duration, segments} or {error}."""
    key = get_groq_key()
    if not key:
        return {"error": "no_key"}
    try:
        from groq import Groq
        client = Groq(api_key=key)
        kwargs = dict(
            file=(filename, audio_bytes),
            model=WHISPER_MODEL,
            language=language,
            temperature=0.0,
        )
        if verbose:
            kwargs["response_format"] = "verbose_json"
        res = client.audio.transcriptions.create(**kwargs)
        out = {"text": (res.text or "").strip()}
        if verbose:
            out["duration"] = getattr(res, "duration", None)
            segs = getattr(res, "segments", None) or []
            out["segments"] = [
                {"text": s.get("text", ""), "start": s.get("start"), "end": s.get("end")}
                if isinstance(s, dict) else
                {"text": getattr(s, "text", ""), "start": getattr(s, "start", None), "end": getattr(s, "end", None)}
                for s in segs
            ]
        return out
    except Exception as e:
        return {"error": str(e)}
