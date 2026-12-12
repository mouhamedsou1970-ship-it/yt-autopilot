import os, requests

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
_LOCAL_WHISPER_MODEL = None


def _transcribe_local_faster_whisper(wav_path: str) -> list[dict]:
    """احتياطي محلي فوري على خادم GitHub (CPU int8) لضمان مزامنة دقيقة دون توزيع زمني عشوائي."""
    global _LOCAL_WHISPER_MODEL
    try:
        from faster_whisper import WhisperModel
        if _LOCAL_WHISPER_MODEL is None:
            model_size = os.getenv("LOCAL_WHISPER_MODEL", "base").strip() or "base"
            _LOCAL_WHISPER_MODEL = WhisperModel(model_size, device="cpu", compute_type="int8")
        segments, _ = _LOCAL_WHISPER_MODEL.transcribe(wav_path, language="ar", vad_filter=True)
        out = [
            {"start": float(s.start), "end": float(s.end), "text": s.text.strip()}
            for s in segments
            if s.text.strip()
        ]
        if out:
            print(f"[Whisper] Local faster-whisper extracted {len(out)} segments.")
        return out
    except Exception as e:
        print(f"[Whisper] Local faster-whisper failed: {e}")
        return []


def transcribe_with_whisper(wav_path: str) -> list[dict]:
    """يستخدم Groq Whisper أولاً، وإذا تعذّر الرد ينتقل فوراً إلى faster-whisper المحلي على GitHub."""
    for idx, env_name in enumerate(["GROQ_KEY_1", "GROQ_KEY_3"], start=1):
        gk = os.getenv(env_name, "").strip()
        if not gk:
            continue
        try:
            with open(wav_path, "rb") as f:
                r = requests.post(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    headers={"User-Agent": UA, "Authorization": f"Bearer {gk}"},
                    files={"file": (os.path.basename(wav_path), f, "audio/wav")},
                    data={
                        "model": "whisper-large-v3-turbo",
                        "language": "ar",
                        "response_format": "verbose_json",
                        "timestamp_granularities[]": "segment",
                    },
                    timeout=45,
                )
            if r.ok:
                segs = r.json().get("segments", [])
                if segs:
                    return [
                        {"start": float(s["start"]), "end": float(s["end"]), "text": s["text"].strip()}
                        for s in segs
                    ]
        except Exception:
            continue

    print("[Whisper] Groq Whisper unavailable -> switching to local faster-whisper on runner...")
    return _transcribe_local_faster_whisper(wav_path)
