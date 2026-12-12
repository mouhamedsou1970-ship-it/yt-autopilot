import os, base64, shutil, subprocess, asyncio, time, random, requests
import numpy as np
import soundfile as sf

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
TRANSIENT_CODES = {429, 500, 502, 503, 504}


def _tighten_audio_tempo(wav_path: str, tempo: float = 1.15):
    """يقص فواصل الصمت الطويلة ويسرّع الإلقاء حسب نوع الفيديو (1.15 للشورتس، 1.05 للطويل)."""
    tmp_out = wav_path + ".fast.wav"
    af = (
        f"silenceremove=start_periods=1:start_silence=0.05:start_threshold=-40dB:"
        f"stop_periods=-1:stop_duration=0.14:stop_threshold=-38dB,atempo={tempo}"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", wav_path, "-af", af, "-ar", "24000", "-ac", "1", tmp_out],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    os.replace(tmp_out, wav_path)


def _google_gemini_38_tts(g_key: str, dialogue_lines: list[dict], out_wav: str, tempo: float = 1.15) -> str:
    """توليد الصوت الأساسي عبر gemini-3.8-flash-tts (v1beta) مع إعادة محاولة ذكية للازدحام."""
    script_text = "\n".join(f"{line['speaker']}: {line['text']}" for line in dialogue_lines)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash-tts:generateContent?key={g_key}"
    payload = {
        "contents": [{"parts": [{"text": script_text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "multiSpeakerVoiceConfig": {
                    "speakerVoiceConfigs": [
                        {"speaker": "Hero", "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Puck"}}},
                        {"speaker": "Robot", "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Fenrir"}}},
                    ]
                }
            },
        },
    }

    last_err = ""
    for attempt in range(3):
        try:
            r = requests.post(
                url,
                headers={"User-Agent": UA, "Content-Type": "application/json"},
                json=payload,
                timeout=85,
            )
            if r.ok:
                part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
                raw = base64.b64decode(part["data"])
                mime = part.get("mimeType", "")
                if "L16" in mime or "pcm" in mime.lower() or raw[:4] != b"RIFF":
                    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                    sf.write(out_wav, pcm, 24000)
                else:
                    with open(out_wav, "wb") as f:
                        f.write(raw)
                _tighten_audio_tempo(out_wav, tempo=tempo)
                return "Google_AI_Gemini_3.8_Flash_TTS"
            last_err = f"Google_TTS_3.8:{r.status_code}"
            if r.status_code in TRANSIENT_CODES and attempt < 2:
                time.sleep((2.0 * (2 ** attempt)) + random.uniform(0.2, 1.0))
                continue
            break
        except (requests.Timeout, requests.ConnectionError) as e:
            last_err = f"Google_TTS_3.8:net:{e}"
            if attempt < 2:
                time.sleep(2.0 + random.uniform(0.2, 0.8))
                continue
            break
        except Exception as e:
            last_err = f"Google_TTS_3.8:{e}"
            break

    raise RuntimeError(last_err or "Google_TTS_3.8 failed")


def _groq_orpheus_dialogue(dialogue_lines: list[dict], out_wav: str) -> str:
    """توليد حوار ثنائي الصوت عبر Groq Orpheus Arabic (Hero=fahad, Robot=sultan + نبرة أعمق)."""
    keys = [(idx, os.getenv(name, "").strip()) for idx, name in enumerate(["GROQ_KEY_1", "GROQ_KEY_3"], start=1)]
    keys = [(idx, k) for idx, k in keys if k]
    if not keys:
        raise RuntimeError("No Groq keys configured")

    chunks = []
    gap = np.zeros(int(24000 * 0.08), dtype=np.float32)
    used_idx = keys[0][0]
    for l_idx, line in enumerate(dialogue_lines):
        spk = line.get("speaker", "Hero")
        voice = "sultan" if spk == "Robot" else "fahad"
        resp = None
        last_err = ""
        for k_idx, gk in keys:
            r = requests.post(
                "https://api.groq.com/openai/v1/audio/speech",
                headers={"User-Agent": UA, "Authorization": f"Bearer {gk}", "Content-Type": "application/json"},
                json={"model": "canopylabs/orpheus-arabic-saudi", "input": line["text"], "voice": voice, "response_format": "wav"},
                timeout=60,
            )
            if r.ok:
                resp = r
                used_idx = k_idx
                break
            last_err = f"Groq_{k_idx}:{r.status_code}"
        if resp is None:
            raise RuntimeError(last_err or "Groq failed")
        tmp_in = f"{out_wav}.orpheus_{l_idx}.wav"
        tmp_clean = f"{out_wav}.orpheus_{l_idx}.c.wav"
        with open(tmp_in, "wb") as f:
            f.write(resp.content)
        if spk == "Robot":
            af = "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-40dB:stop_periods=-1:stop_duration=0.10:stop_threshold=-38dB,asetrate=24000*0.92,aresample=24000,atempo=1.22"
        else:
            af = "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-40dB:stop_periods=-1:stop_duration=0.10:stop_threshold=-38dB,atempo=1.14"
        subprocess.run(["ffmpeg", "-y", "-i", tmp_in, "-af", af, "-ar", "24000", "-ac", "1", tmp_clean], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        data, _ = sf.read(tmp_clean, dtype="float32")
        chunks.append(data)
        chunks.append(gap)
        for p in (tmp_in, tmp_clean):
            if os.path.exists(p):
                os.remove(p)

    sf.write(out_wav, np.concatenate(chunks) if chunks else np.zeros(24000, dtype=np.float32), 24000)
    return f"Groq_Orpheus_TwoSpeaker_{used_idx}"


async def _edge_tts_dialogue(dialogue_lines: list[dict], out_wav: str):
    import edge_tts, aiohttp, ssl
    chunks = []
    gap = np.zeros(int(24000 * 0.08), dtype=np.float32)
    ca = os.getenv("SSL_CERT_FILE") or os.getenv("REQUESTS_CA_BUNDLE")
    ctx = ssl.create_default_context(cafile=ca) if ca and os.path.exists(ca) else ssl.create_default_context()
    async with aiohttp.TCPConnector(ssl=ctx) as conn:
        for idx, line in enumerate(dialogue_lines):
            spk = line.get("speaker", "Hero")
            voice = "ar-EG-ShakirNeural" if spk == "Robot" else "ar-SA-HamedNeural"
            pitch = "-8Hz" if spk == "Robot" else "+3Hz"
            tmp_mp3 = f"{out_wav}.part_{idx}.mp3"
            tmp_wav = f"{out_wav}.part_{idx}.wav"
            comm = edge_tts.Communicate(line["text"], voice=voice, rate="+15%", pitch=pitch, connector=conn)
            await comm.save(tmp_mp3)
            subprocess.run(
                ["ffmpeg", "-y", "-i", tmp_mp3, "-af", "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-40dB:stop_periods=-1:stop_duration=0.10:stop_threshold=-38dB", "-ar", "24000", "-ac", "1", tmp_wav],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            data, _ = sf.read(tmp_wav, dtype="float32")
            chunks.append(data)
            chunks.append(gap)
            for f_rm in (tmp_mp3, tmp_wav):
                if os.path.exists(f_rm):
                    os.remove(f_rm)
    sf.write(out_wav, np.concatenate(chunks) if chunks else np.zeros(24000, dtype=np.float32), 24000)


def _gtts_dialogue(dialogue_lines: list[dict], out_wav: str):
    from gtts import gTTS
    chunks = []
    gap = np.zeros(int(24000 * 0.07), dtype=np.float32)
    for idx, line in enumerate(dialogue_lines):
        spk = line.get("speaker", "Hero")
        tmp_mp3 = f"{out_wav}.g_{idx}.mp3"
        tmp_wav = f"{out_wav}.g_{idx}.wav"
        gTTS(text=line["text"], lang="ar").save(tmp_mp3)
        if spk == "Robot":
            af = "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-40dB:stop_periods=-1:stop_duration=0.10:stop_threshold=-38dB,asetrate=24000*0.84,aresample=24000,atempo=1.40"
        else:
            af = "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-40dB:stop_periods=-1:stop_duration=0.10:stop_threshold=-38dB,asetrate=24000*1.04,aresample=24000,atempo=1.16"
        subprocess.run(["ffmpeg", "-y", "-i", tmp_mp3, "-af", af, "-ar", "24000", "-ac", "1", tmp_wav], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        data, _ = sf.read(tmp_wav, dtype="float32")
        chunks.append(data)
        chunks.append(gap)
        for f_rm in (tmp_mp3, tmp_wav):
            if os.path.exists(f_rm):
                os.remove(f_rm)
    sf.write(out_wav, np.concatenate(chunks) if chunks else np.zeros(24000, dtype=np.float32), 24000)


def generate_dialogue_tts(dialogue_lines: list[dict], out_wav: str, tempo: float = 1.15) -> str:
    """
    يولّد حواراً ثنائياً بين Hero و Robot:
    0) OVERRIDE_WAV_PATH (للاختبار المحلي)
    1) Google AI Gemini 3.8 Flash TTS (Puck vs Fenrir)
    2) Groq Orpheus Arabic Two-Speaker (fahad vs sultan)
    3) Edge-TTS / gTTS كاحتياط أخير
    """
    override_wav = os.getenv("OVERRIDE_WAV_PATH", "").strip()
    if override_wav and os.path.exists(override_wav):
        shutil.copyfile(override_wav, out_wav)
        if os.getenv("OVERRIDE_WAV_SPEEDUP", "true").lower() == "true":
            _tighten_audio_tempo(out_wav, tempo=1.10)
        return "Sandbox_TwoSpeaker_TTS"

    g_key = os.getenv("GOOGLE_AI_KEY", "").strip()
    errors = []

    if os.getenv("PREFER_GROQ_TTS", "").lower() == "true":
        try:
            return _groq_orpheus_dialogue(dialogue_lines, out_wav)
        except Exception as e:
            errors.append(str(e))

    if g_key:
        try:
            return _google_gemini_38_tts(g_key, dialogue_lines, out_wav, tempo=tempo)
        except Exception as e:
            errors.append(str(e))

    try:
        return _groq_orpheus_dialogue(dialogue_lines, out_wav)
    except Exception as e:
        errors.append(str(e))

    try:
        asyncio.run(_edge_tts_dialogue(dialogue_lines, out_wav))
        return "Edge_TTS_MultiVoice_Fast"
    except Exception as e:
        errors.append(f"Edge_TTS:{e}")

    try:
        _gtts_dialogue(dialogue_lines, out_wav)
        return "gTTS_MultiPitch_Fast"
    except Exception as e:
        errors.append(f"gTTS:{e}")

    raise RuntimeError("All TTS providers failed: " + " | ".join(errors))
