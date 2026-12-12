import os, sys, json, datetime, subprocess, requests
from src.llm_router import call_llm_json
from src.tts_engine import generate_dialogue_tts
from src.whisper_sync import transcribe_with_whisper
from src.video_renderer import render_pro_short
from src.youtube_manager import upload_video_to_youtube
from src.meta_publisher import publish_facebook_reel, publish_instagram_reel

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
WIP_TAG = "longform-wip"
DEFAULT_PUBLISH_WEEKDAY = 4  # 0=Mon, 1=Tue, 2=Wed, 3=Thu, 4=Fri, 5=Sat, 6=Sun


def get_publish_weekday() -> int:
    try:
        val = int(os.getenv("LONGFORM_PUBLISH_WEEKDAY", str(DEFAULT_PUBLISH_WEEKDAY)).strip())
        return val if 0 <= val <= 6 else DEFAULT_PUBLISH_WEEKDAY
    except Exception:
        return DEFAULT_PUBLISH_WEEKDAY


def is_longform_publish_due(state: dict, now_local: datetime.datetime | None = None) -> bool:
    job = state.get("longform_job")
    if not isinstance(job, dict) or job.get("stage") != "publish":
        return False
    if os.getenv("FORCE_LONGFORM_PUBLISH", "").lower() == "true":
        return True
    now_local = now_local or (datetime.datetime.utcnow() + datetime.timedelta(hours=1))
    return now_local.weekday() == get_publish_weekday()



def _gh_headers(token: str) -> dict:
    return {
        "User-Agent": UA,
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }


def _get_or_create_wip_release(repo: str, token: str) -> tuple[int, str, list]:
    hdrs = _gh_headers(token)
    r = requests.get(f"https://api.github.com/repos/{repo}/releases/tags/{WIP_TAG}", headers=hdrs, timeout=20)
    if r.ok:
        rel = r.json()
        return rel["id"], rel["upload_url"].split("{")[0], rel.get("assets", [])
    cr = requests.post(
        f"https://api.github.com/repos/{repo}/releases",
        headers=hdrs,
        json={"tag_name": WIP_TAG, "name": "Longform Weekly WIP", "draft": False, "prerelease": True},
        timeout=20,
    )
    cr.raise_for_status()
    rel = cr.json()
    return rel["id"], rel["upload_url"].split("{")[0], []


def _upload_wip_asset(repo: str, token: str, file_path: str, asset_name: str):
    if not repo or not token or os.getenv("DRY_RUN", "true").lower() == "true":
        return
    _, upload_base, assets = _get_or_create_wip_release(repo, token)
    hdrs = _gh_headers(token)
    for a in assets:
        if a["name"] == asset_name:
            requests.delete(f"https://api.github.com/repos/{repo}/releases/assets/{a['id']}", headers=hdrs, timeout=15)
    with open(file_path, "rb") as f:
        up = requests.post(
            f"{upload_base}?name={asset_name}",
            headers={"User-Agent": UA, "Authorization": f"Bearer {token}", "Content-Type": "application/octet-stream"},
            data=f.read(),
            timeout=180,
        )
        up.raise_for_status()


def _download_wip_asset(repo: str, token: str, asset_name: str, out_path: str) -> bool:
    if os.path.exists(out_path):
        return True
    if not repo or not token:
        return False
    _, _, assets = _get_or_create_wip_release(repo, token)
    for a in assets:
        if a["name"] == asset_name:
            r = requests.get(
                a["url"],
                headers={"User-Agent": UA, "Authorization": f"Bearer {token}", "Accept": "application/octet-stream"},
                timeout=180,
            )
            if r.ok:
                with open(out_path, "wb") as f:
                    f.write(r.content)
                return True
    return False


def _cleanup_wip_assets(repo: str, token: str):
    if not repo or not token or os.getenv("DRY_RUN", "true").lower() == "true":
        return
    try:
        _, _, assets = _get_or_create_wip_release(repo, token)
        hdrs = _gh_headers(token)
        for a in assets:
            requests.delete(f"https://api.github.com/repos/{repo}/releases/assets/{a['id']}", headers=hdrs, timeout=15)
    except Exception:
        pass


def _render_16x9_chapter(wav_path: str, scenes: list[dict], whisper_segs: list[dict], out_mp4: str, meta: dict):
    job_json = out_mp4 + ".job.json"
    with open(job_json, "w", encoding="utf-8") as f:
        json.dump({"wav_path": wav_path, "scenes": scenes, "whisper_segs": whisper_segs, "out_mp4": out_mp4, "meta": meta}, f, ensure_ascii=False)
    env = os.environ.copy()
    env["RM_ASPECT"] = "16:9"
    env["RM_RES"] = "720"
    subprocess.run([sys.executable, "-m", "src.video_renderer", job_json], env=env, check=True)
    if os.path.exists(job_json):
        os.remove(job_json)


def _generate_weekly_longform_script(news: list[dict], published_topics: list[str]) -> dict:
    system_prompt = (
        "أنت مخرج أفلام وثائقية تقنية عربية (16:9) بأسلوب حواري مشوق بين Hero و Robot.\n"
        "بدلاً من تجميع أخبار عشوائية، اصنع **قصة أو تحقيقاً تقنياً متكاملاً من 5 فصول** (5-8 دقائق) حول أهم اتجاه تقني من الأخبار المرفقة، "
        "مع ربطه بالمشاهد اليومي وبناء تشويق مستمر (Open Loops).\n"
        "قواعد صارمة:\n"
        "1) أنشئ بالضبط 5 فصول (chapters)، كل فصل يحتوي على 6 مشاهد متناوبة بين Hero و Robot (كل جملة 8-12 كلمة طبيعية).\n"
        "2) استخدم shot_kind من: wide, closeup, table, counter, chart, icon, versus, walk (لا تكرر نفس shot_kind في مشهدين متتاليين).\n"
        "3) أضف أيضاً `promo_scenes`: 6 مشاهد سريعة (6-8 كلمات) لإعلان Reels/Shorts ترويجي مدته ~25 ثانية يدعو لمشاهدة الفيديو الكامل على القناة.\n"
        "أعد JSON فقط:\n"
        "{\n"
        '  "title": "عنوان وثائقي عربي قوي أقل من 70 حرف",\n'
        '  "description": "وصف تفصيلي مع المصادر",\n'
        '  "tags": ["تقنية", "قصة تقنية", "ذكاء اصطناعي"],\n'
        '  "company_name": "الشركة أو الموضوع المحوري",\n'
        '  "source_name": "المصدر الرئيسي",\n'
        '  "mood": "mystery" | "upbeat" | "tense" | "dramatic",\n'
        '  "chapters": [\n'
        '    {"chapter_title": "عنوان الفصل", "scenes": [{"speaker": "Hero"|"Robot", "shot_kind": "wide", "world_set": "office"|"home"|"street"|"skyline", "time_of_day": "night"|"dusk"|"day", "emotion": "confident", "pose": "explain", "prop_icon": "bulb", "text": "...", "keyword": "...", "card_title": "...", "card_fact": "..."}]}\n'
        '  ],\n'
        '  "promo_title": "عنوان الريلز الترويجي",\n'
        '  "promo_scenes": [{"speaker": "Hero"|"Robot", "shot_kind": "wide", "world_set": "skyline", "time_of_day": "night", "emotion": "shocked", "pose": "present", "prop_icon": "warning", "text": "...", "keyword": "...", "card_title": "...", "card_fact": "..."}]\n'
        "}\n"
    )
    user_prompt = (
        f"أحدث الأخبار التقنية:\n{json.dumps(news[:6], ensure_ascii=False)}\n\n"
        f"تجنب تكرار:\n{json.dumps(published_topics[-10:], ensure_ascii=False)}"
    )
    plan, llm_used = call_llm_json(system_prompt, user_prompt)
    return {"plan": plan, "llm_used": llm_used}


def advance_weekly_longform_job(state: dict, news: list[dict], work_dir: str = "longform_work") -> dict:
    """
    ينفّذ مرحلة واحدة آمنة يومياً من الفيديو الطويل الأسبوعي (16:9) بعد نشر الشورت اليومي،
    ليستفيد من بواقي الحصص المجانية دون تعريض المفاتيح للحظر.
    المراحل: script -> ch_0_1 -> ch_2_3 -> ch_4 -> publish
    """
    os.makedirs(work_dir, exist_ok=True)
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    token = os.getenv("GITHUB_TOKEN", "").strip()
    job = state.get("longform_job")

    # 1. Start a new weekly job if none active
    if not job:
        last_lf = state.get("last_longform_date")
        if last_lf:
            try:
                last_dt = datetime.datetime.fromisoformat(last_lf.replace("Z", "")) + datetime.timedelta(hours=1)
                now_dz = datetime.datetime.utcnow() + datetime.timedelta(hours=1)
                if last_dt.date() >= now_dz.date():
                    return {"status": "waiting_next_day"}
            except Exception:
                pass
        res = _generate_weekly_longform_script(news, state.get("published_topics", []))
        plan = res["plan"]
        chapters = plan.get("chapters", [])[:5]
        state["longform_job"] = {
            "created_at": datetime.datetime.utcnow().isoformat() + "Z",
            "stage": "ch_0_1",
            "llm_used": res["llm_used"],
            "title": plan.get("title", "قصة تقنية أسبوعية"),
            "description": plan.get("description", ""),
            "tags": plan.get("tags", ["تقنية"]),
            "company_name": plan.get("company_name", ""),
            "source_name": plan.get("source_name", ""),
            "mood": plan.get("mood", "mystery"),
            "chapters": chapters,
            "promo_title": plan.get("promo_title", plan.get("title", "شاهد القصة الكاملة")),
            "promo_scenes": plan.get("promo_scenes", [])[:6],
            "completed_chapters": [],
        }
        return {"status": "script_created", "title": state["longform_job"]["title"], "chapters": len(chapters)}

    stage = job.get("stage", "ch_0_1")
    chapters = job.get("chapters", [])

    # 2. Process 1-2 chapters per day safely
    stage_map = {"ch_0_1": ([0, 1], "ch_2_3"), "ch_2_3": ([2, 3], "ch_4"), "ch_4": ([4], "publish")}
    if stage in stage_map:
        indices, next_stage = stage_map[stage]
        done = set(job.get("completed_chapters", []))
        for idx in indices:
            if idx >= len(chapters) or idx in done:
                continue
            ch = chapters[idx]
            scenes = ch.get("scenes", [])
            if not scenes:
                continue
            wav_p = os.path.join(work_dir, f"lf_ch_{idx}.wav")
            mp4_p = os.path.join(work_dir, f"lf_ch_{idx}.mp4")
            ov_dir = os.getenv("OVERRIDE_WAV_DIR", "").strip()
            if ov_dir and os.path.exists(os.path.join(ov_dir, f"lf_ch_{idx}.wav")):
                import shutil
                shutil.copyfile(os.path.join(ov_dir, f"lf_ch_{idx}.wav"), wav_p)
            else:
                generate_dialogue_tts(scenes, wav_p, tempo=1.06)
            w_segs = transcribe_with_whisper(wav_p)
            meta = {
                "company": job.get("company_name", ""),
                "source": job.get("source_name", ""),
                "title": ch.get("chapter_title", job.get("title", "")),
                "mood": job.get("mood", "mystery"),
                "ending_type": "clean_payoff" if idx < len(chapters) - 1 else "polaroid",
            }
            _render_16x9_chapter(wav_p, scenes, w_segs, mp4_p, meta)
            _upload_wip_asset(repo, token, mp4_p, f"lf_ch_{idx}.mp4")
            done.add(idx)
        job["completed_chapters"] = sorted(done)
        job["stage"] = next_stage
        return {"status": "chapters_rendered", "completed": job["completed_chapters"], "next_stage": next_stage}

    # 3. Final assembly, YouTube 16:9 upload, Promo Reel 9:16 + multi-platform publish
    if stage == "publish":
        if not is_longform_publish_due(state):
            now_dz = datetime.datetime.utcnow() + datetime.timedelta(hours=1)
            return {"status": "waiting_publish_day", "current_weekday": now_dz.weekday(), "target_weekday": get_publish_weekday()}
        ch_files = []
        for idx in range(len(chapters)):
            mp4_p = os.path.join(work_dir, f"lf_ch_{idx}.mp4")
            if _download_wip_asset(repo, token, f"lf_ch_{idx}.mp4", mp4_p):
                ch_files.append(mp4_p)
        if not ch_files:
            state["longform_job"] = None
            return {"status": "aborted_missing_chapters"}

        concat_txt = os.path.join(work_dir, "concat.txt")
        with open(concat_txt, "w", encoding="utf-8") as f:
            for p in ch_files:
                f.write(f"file '{os.path.abspath(p)}'\n")

        final_long = os.path.join(work_dir, "longform_final_16x9.mp4")
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", "-movflags", "+faststart", final_long],
            check=True,
        )
        yt_long = upload_video_to_youtube(final_long, job["title"], job.get("description", ""), job.get("tags", []))

        promo_res = {}
        promo_scenes = job.get("promo_scenes", [])
        if promo_scenes:
            p_wav = os.path.join(work_dir, "promo.wav")
            p_mp4 = os.path.join(work_dir, "promo_reel_9x16.mp4")
            ov_dir = os.getenv("OVERRIDE_WAV_DIR", "").strip()
            if ov_dir and os.path.exists(os.path.join(ov_dir, "promo.wav")):
                import shutil
                shutil.copyfile(os.path.join(ov_dir, "promo.wav"), p_wav)
            else:
                generate_dialogue_tts(promo_scenes, p_wav, tempo=1.15)
            p_segs = transcribe_with_whisper(p_wav)
            p_meta = {
                "company": job.get("company_name", ""),
                "source": job.get("source_name", ""),
                "title": job.get("promo_title", job["title"]),
                "mood": job.get("mood", "mystery"),
                "ending_type": "polaroid",
            }
            render_pro_short(p_wav, promo_scenes, [None] * len(promo_scenes), p_segs, p_mp4, meta=p_meta, aspect="9:16")
            vid_url = f"https://youtube.com/watch?v={yt_long['video_id']}" if yt_long.get("video_id") else "القناة"
            p_desc = f"شاهد القصة الكاملة الآن: {vid_url}\n\n{job.get('description', '')}"
            p_yt = upload_video_to_youtube(p_mp4, job.get("promo_title", job["title"]), p_desc, job.get("tags", []))
            p_fb = publish_facebook_reel(p_mp4, p_desc)
            p_ig = publish_instagram_reel(p_mp4, p_desc)
            promo_res = {"yt": p_yt, "fb": p_fb, "ig": p_ig}

        _cleanup_wip_assets(repo, token)
        state["last_longform_date"] = datetime.datetime.utcnow().isoformat() + "Z"
        state["longform_history"] = state.get("longform_history", []) + [{"date": state["last_longform_date"], "title": job["title"], "yt": yt_long, "promo": promo_res}]
        state["longform_job"] = None
        return {"status": "published_longform_and_promo", "youtube": yt_long, "promo": promo_res}

    return {"status": "unknown_stage"}
