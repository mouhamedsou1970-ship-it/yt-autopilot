import json, os, shutil, subprocess, sys
import soundfile as sf

# Ensure 9:16 vertical mode is active by default before importing engine.kit
os.environ.setdefault("RM_ASPECT", "9:16")
os.environ.setdefault("RM_RES", "720")

from engine.timing import build_timing_from_whisper
from engine.render import render_all, _G
from engine.audio import build_and_mix


VALID_SETS = {"office", "home", "street", "skyline"}
VALID_EMOTIONS = {
    "neutral", "calm", "happy", "smile", "smug", "shocked", "nervous",
    "sad", "angry", "thinking", "excited", "tired", "confident", "worried", "embarrassed", "greedy"
}
VALID_POSES = {
    "idle", "present", "present_left", "explain", "think", "pockets",
    "celebrate", "shrug", "point", "hips", "hold", "tiphat", "wave",
    "arms_crossed", "facepalm", "stressed", "push"
}
VALID_ICONS = {
    "bulb", "brain", "clock", "moneybag", "coins", "house", "trophy",
    "heart", "lock", "hourglass", "warning", "laptop", "gift", "book",
    "phone", "chart_up", "chart_down", "calendar", "target", "car", "money", "shopping"
}


def _safe_set(val: str) -> str:
    return val if val in VALID_SETS else "office"


def _safe_emotion(val: str, default: str = "neutral") -> str:
    return val if val in VALID_EMOTIONS else default


def _safe_pose(val: str, default: str = "explain") -> str:
    return val if val in VALID_POSES else default


def _safe_icon(val: str, default: str = "bulb") -> str:
    return val if val in VALID_ICONS else default


def _build_story_json(scenes: list[dict], meta: dict | None, aspect: str = "9:16") -> dict:
    meta = meta or {}
    company = (meta.get("company") or "").strip()
    source = (meta.get("source") or "").strip()

    cast = {
        "hero": {
            "skin": "tan",
            "outfit": "hoodie",
            "color": "#1E88E5",
            "shirt": "#FFFFFF",
            "hair": "short",
            "hair_col": "#1C1B22",
        },
        "robot": {
            "skin": "#90A4AE",
            "outfit": "suit",
            "color": "#263238",
            "shirt": "#00E5FF",
            "tie": "#FF3D57",
            "hair": "none",
            "glasses": True,
        },
    }

    shots = []
    n = len(scenes)
    for i, sc in enumerate(scenes):
        spk = sc.get("speaker", "Hero")
        who = "robot" if spk == "Robot" else "hero"
        kind = sc.get("shot_kind", "wide")
        if kind not in ("wide", "closeup", "walk", "skyline", "table", "counter", "chart", "icon", "versus", "list"):
            kind = "wide"

        wset = _safe_set(sc.get("world_set", "office"))
        tod = sc.get("time_of_day", "night")
        if tod not in ("night", "dusk", "day"):
            tod = "night"

        emo = _safe_emotion(sc.get("emotion", "shocked" if sc.get("alarm") else "confident"))
        pose = _safe_pose(sc.get("pose", "explain" if who == "hero" else "arms_crossed"))
        icon_name = _safe_icon(sc.get("prop_icon", "bulb"))
        kw = (sc.get("keyword") or sc.get("card_title") or "").strip()
        card_title = (sc.get("card_title") or kw or "خبر تقني").replace("\ufffd", "").strip()
        card_fact = (sc.get("card_fact") or "").replace("\ufffd", "").strip()
        stamp_txt = (sc.get("stamp_text") or "").strip()

        sh = {
            "kind": kind,
            "s": [i],
            "speaker": spk,
            "subtitle_text": sc.get("text", ""),
            "time": tod,
        }

        if kind in ("wide", "walk"):
            sh["set"] = wset if kind == "wide" else "street"
            if wset == "office":
                sh["era"] = "modern"
                sh["wall"] = "blue"
            elif wset == "home":
                sh["wall"] = "sand"
            sh["chars"] = [
                {
                    "id": "hero",
                    "x": 845,
                    "s": 0.96,
                    "face": 0.65,
                    "emotion": emo if who == "hero" else "thinking",
                    "pose": pose if who == "hero" else "idle",
                    "talk": who == "hero",
                },
                {
                    "id": "robot",
                    "x": 1095,
                    "s": 0.96,
                    "face": -0.65,
                    "emotion": emo if who == "robot" else "smug",
                    "pose": pose if who == "robot" else "arms_crossed",
                    "talk": who == "robot",
                },
            ]
            if kw:
                sh["labels"] = [{"text": kw, "at": 0.15, "color": "red" if spk == "Robot" else "lime", "x": 960, "y": 290, "size": 90}]
            elif icon_name:
                sh["props"] = [{"icon": icon_name, "x": 965, "y": 340, "s": 0.42, "at": 0.25}]

        elif kind == "closeup":
            sh["who"] = who
            sh["side"] = "left" if who == "hero" else "right"
            sh["set"] = wset
            sh["emotion"] = emo
            sh["pose"] = pose
            sh["talk"] = True
            if kw:
                sh["bubble"] = {"who": who, "text": kw, "icon": icon_name, "at": 0.2, "thought": spk == "Robot"}

        elif kind == "skyline":
            sh["set"] = "skyline"
            sh["tag"] = card_title

        elif kind == "table":
            doc_type = sc.get("table_doc", "newspaper")
            if doc_type not in ("newspaper", "letter", "phone", "receipt"):
                doc_type = "newspaper"
            item = {"type": doc_type, "title": source or company or "خبر تقني", "text": card_title, "at": 0.1, "ring_at": 0.45}
            if doc_type == "phone":
                item["messages"] = [card_title, card_fact] if card_fact else [card_title]
            if stamp_txt:
                item["stamp"] = {"text": stamp_txt, "at": 0.55, "color": "red" if sc.get("alarm") else "lime"}
            sh["items"] = [item]
            sh["hand"] = who

        elif kind == "counter":
            try:
                num = float(sc.get("stat_number", 90))
            except Exception:
                num = 90
            sh["value"] = {"from": 0, "to": int(num) if num == int(num) else num, "suffix": sc.get("stat_suffix", "%"), "at": 0.15}
            sh["caption"] = card_title
            sh["icon"] = icon_name
            if card_fact:
                sh["compare"] = {"text": card_fact, "icon": icon_name, "at": 0.55}

        elif kind == "chart":
            try:
                val = float(sc.get("stat_number", 85))
            except Exception:
                val = 85
            sh["board"] = "chalk"
            sh["who"] = who
            sh["chart"] = {
                "type": "bar",
                "values": [max(10, round(val * 0.35)), max(20, round(val * 0.65)), round(val)],
                "labels": ["السابق", "المتوسط", "الآن"],
                "title": card_title,
                "suffix": sc.get("stat_suffix", "%"),
                "highlight": 2,
                "show_values": True,
                "at": 0.15,
            }

        elif kind == "icon":
            sh["icons"] = [{"name": icon_name, "label": card_title, "at": 0.15}]
            sh["chars"] = [{"id": who, "x": 1120 if who == "robot" else 800, "s": 0.85, "face": -0.5 if who == "robot" else 0.5, "emotion": emo, "pose": pose, "talk": True}]

        elif kind == "versus":
            sh["left"] = {"who": "hero", "title": card_title, "emotion": "confident", "pose": "present", "at": 0.15}
            sh["right"] = {"who": "robot", "title": card_fact or "شك واعتراض", "emotion": "shocked" if sc.get("alarm") else "smug", "pose": "shrug", "at": 0.4}
            sh["colors"] = ["#BFD9F2", "#F6C7B6"]

        elif kind == "list":
            sh["number"] = i + 1
            sh["text"] = card_title
            sh["who"] = who
            sh["emotion"] = emo
            sh["badge"] = "gold"

        if stamp_txt and kind not in ("table", "counter") and i != n - 1:
            sh["stamp"] = {"text": stamp_txt, "at": 0.55, "x": 960, "y": 280, "color": "red" if sc.get("alarm") else "lime", "size": 105}

        if i == n - 1:
            ending_type = meta.get("ending_type", "polaroid")
            if kind not in ("wide", "closeup", "walk"):
                sh["kind"] = "wide"
                sh["set"] = wset
                sh["chars"] = [
                    {"id": "hero", "x": 860, "s": 0.98, "face": 0.5, "emotion": "confident", "pose": "present", "talk": True},
                    {"id": "robot", "x": 1090, "s": 0.95, "face": -0.6, "emotion": "happy", "pose": "idle", "talk": False},
                ]
            if ending_type == "polaroid":
                sh["polaroid"] = {"at": 0.68, "who": "hero", "caption": card_title}

        shots.append(sh)

    return {
        "title": meta.get("title", "Tech Video"),
        "aspect": aspect,
        "mood": meta.get("mood", "upbeat") if meta.get("mood") in ("upbeat", "mystery", "tense", "calm", "dramatic") else "upbeat",
        "meta": {"company": company, "source": source},
        "cast": cast,
        "shots": shots,
    }


def render_pro_short(wav_path: str, scenes: list[dict], img_paths: list, whisper_segs: list[dict], out_mp4: str, meta: dict = None, aspect: str = "9:16") -> dict:
    """يرندّر حلقة رسوم متحركة كاملة بعوالم وشخصيات trickat-stickman في 9:16 أو 16:9 مع ترجمة ومؤثرات صوتية وموسيقى."""
    proj_dir = os.path.join(os.path.dirname(out_mp4), f"stickman_proj_{aspect.replace(':', 'x')}")
    if os.path.exists(proj_dir):
        shutil.rmtree(proj_dir)
    os.makedirs(proj_dir, exist_ok=True)
    _G.clear()

    voice_dst = os.path.join(proj_dir, "voice.wav")
    shutil.copyfile(wav_path, voice_dst)

    duration = sf.info(voice_dst).duration
    timing = build_timing_from_whisper(scenes, whisper_segs, duration)
    with open(os.path.join(proj_dir, "timing.json"), "w", encoding="utf-8") as f:
        json.dump(timing, f, ensure_ascii=False, indent=2)

    story = _build_story_json(scenes, meta, aspect=aspect)
    with open(os.path.join(proj_dir, "story.json"), "w", encoding="utf-8") as f:
        json.dump(story, f, ensure_ascii=False, indent=2)

    render_all(proj_dir)
    mix_wav = build_and_mix(proj_dir, voice_dst, mood=story.get("mood", "upbeat"))

    raw_video = os.path.join(proj_dir, "work", "video.mp4")
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-i", raw_video, "-i", mix_wav,
        "-map", "0:v", "-map", "1:a",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
        "-shortest", "-movflags", "+faststart", out_mp4
    ], check=True)

    return {
        "duration_sec": round(sf.info(mix_wav).duration, 2),
        "scenes": len(scenes),
        "engine": f"trickat-stickman-full-world-{aspect.replace(':', 'x')}",
    }


if __name__ == "__main__":
    # CLI entrypoint for isolated aspect-ratio rendering (e.g. RM_ASPECT=16:9 python -m src.video_renderer job.json)
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        job = json.load(f)
    res = render_pro_short(
        job["wav_path"],
        job["scenes"],
        [None] * len(job["scenes"]),
        job.get("whisper_segs", []),
        job["out_mp4"],
        meta=job.get("meta"),
        aspect=os.environ.get("RM_ASPECT", "9:16"),
    )
    print(json.dumps(res, ensure_ascii=False))
