import os, json, datetime
from src.news_fetcher import fetch_latest_tech_news
from src.llm_router import call_llm_json
from src.tts_engine import generate_dialogue_tts
from src.whisper_sync import transcribe_with_whisper
from src.video_renderer import render_pro_short
from src.youtube_manager import fetch_channel_analytics_summary, upload_video_to_youtube
from src.meta_publisher import publish_facebook_reel, publish_instagram_reel
from src.longform_manager import advance_weekly_longform_job, is_longform_publish_due

STATE_FILE = "channel_state.json"
SKILL_FILE = "SKILL.md"


def load_json(path: str, default: dict) -> dict:
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path: str, data: dict):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def run_agent():
    state = load_json(
        STATE_FILE,
        {"last_run": None, "total_published": 0, "published_topics": [], "analytics_history": [], "longform_history": [], "longform_job": None, "recent_errors": []},
    )
    with open(SKILL_FILE, "r", encoding="utf-8") as f:
        skill_rules = f.read()

    work_dir = "work_tmp"
    os.makedirs(work_dir, exist_ok=True)
    saved_plan_path = os.getenv("USE_SAVED_PLAN", "").strip()
    news = []
    is_longform_publish_day = (
        os.getenv("SKIP_LONGFORM", "").lower() != "true"
        and not saved_plan_path
        and is_longform_publish_due(state)
    )

    if is_longform_publish_day:
        print("[Brain] Longform publish day -> Skipping regular daily Short; publishing Longform 16:9 + Promo Reel 9:16.")
    elif saved_plan_path and os.path.exists(saved_plan_path):
        with open(saved_plan_path, "r", encoding="utf-8") as f:
            saved = json.load(f)
        plan = saved["plan"]
        llm_used = saved.get("llm_used", "Cached_Autonomous_Plan")
        source_name = saved.get("source_name", "")
        company_name = saved.get("company_name", "")
        print(f"[Brain] (Resumed {llm_used}) -> {plan['title']} | {company_name} ({source_name}) | {len(plan.get('scenes', []))} scenes")
    else:
        hist = state.get("analytics_history", [])
        analytics = fetch_channel_analytics_summary(hist)
        exploration_mode = (len(hist) % 5 == 4)
        analytics["mode_today"] = "EXPLORATION_NEW_STYLE" if exploration_mode else "OPTIMIZE_WITH_VARIATION"
        news = fetch_latest_tech_news(limit=8)

        system_prompt = (
            "أنت مدير ومخرج قناة يوتيوب عربية لأخبار التقنية الحديثة والابتكارات. طبّق قواعد علم النفس وSKILL بدقة.\n"
            "قواعد اختيار الخبر والتكيّف مع الأداء:\n"
            "1) اختر من الأخبار المرفقة خبراً تقنياً حديثاً ومثيراً للمستخدم العادي (ذكاء اصطناعي، هواتف، تطبيقات، روبوت، سيارة ذكية) وحدد news_index و source_name و company_name. يُسمح بأخبار الأمان والخصوصية التي تهم المستخدم العادي (تحديثات ويندوز وهواتف واختراقات التطبيقات)، ويُمنع فقط أخبار خوادم الشركات المعقدة.\n"
            "2) التكيّف الذاتي ومنع التكرار القالبي (مهم جداً لقبول الربح في يوتيوب):\n"
            "   - راجع top_performing و low_performing في الإحصائيات المرفقة: ركّز بنسبة 80% على نوع المواضيع والخطافات والمزاج الأعلى مشاهدة وتفاعلاً، وجرّب بنسبة 20% أسلوباً أو بيئة جديدة.\n"
            "   - راجع recent_styles وتجنّب تكرار نفس (primary_set + mood + ending_type + hook_type) المستخدم في آخر حلقة حتى لا تبدو القناة متكررة.\n"
            "3) خطاف كسر التوقع في المشهد 1: ممنوع البدء بـ «تستعد شركة...» أو «أعلنت شركة...» أو اسم شركة مجهولة! ابدأ بتناقض أو مفاجأة يومية تمس المشاهد شخصياً.\n"
            "4) قاعدة الشركة: إذا كانت معروفة للجميع (Apple, Google, OpenAI, Samsung, Meta, Tesla, Microsoft, Nvidia) اذكرها في المشهد 1؛ وإذا كانت ناشئة/غير معروفة فعرّف بها تعريفاً موجزاً جداً (3-5 كلمات) في المشهد 2 أو 3.\n"
            "5) الروبوت (Robot) متشكك ومشاكس: اجعله يعترض أو يشكك بواقعية، والبطل يرد بالتصعيد والمفاجأة.\n"
            "6) أنشئ **9 مشاهد قصيرة وسريعة** (كل جملة 6-9 كلمات فقط) متناوبة بين Hero و Robot، يبدأ المشهد 1 بـ Hero وينتهي المشهد 9 بـ Hero.\n"
            "7) المشهد 9 (الأخير): يغلق Hero القصة بحقيقة عملية من الخبر؛ ممنوع الكلمات الدعائية مثل «مبتكر، العجيب، أنيق، فريد، للأبد».\n"
            "8) إخراج العالم الكامل (trickat-stickman): لكل مشهد حدد بدقة:\n"
            "   - shot_kind من: wide, closeup, table, counter, chart, icon, versus, walk\n"
            "     * اجعل المشهد 1 `wide` أو `skyline` أو `walk`، والمشهد 9 `wide` أو `closeup`.\n"
            "     * يُمنع تكرار نفس shot_kind في مشهدين متتاليين.\n"
            "     * يُمنع استخدام counter أو chart إلا إذا كان هناك **رقم أو سعر أو نسبة حقيقية** مذكورة في الخبر نفسه.\n"
            "   - world_set من: office, home, street, skyline | time_of_day من: night, dusk, day.\n"
            "   - emotion من: neutral, smile, smug, shocked, nervous, thinking, excited, worried, angry.\n"
            "   - pose من: idle, present, explain, think, celebrate, shrug, point, facepalm, arms_crossed.\n"
            "   - prop_icon من: bulb, brain, clock, moneybag, coins, house, trophy, heart, lock, hourglass, warning, laptop, gift, book, phone, chart_up, chart_down, calendar, target, car, money, shopping.\n"
            "   - table_doc (إذا كان shot_kind == table): newspaper, phone, receipt, letter.\n"
            "9) اجعل نصوص البطاقات بالعربية السليمة إملائياً ومطابقة تماماً لما يُقال في نفس المشهد (1-4 كلمات للـ keyword و card_title).\n"
            "أعد JSON فقط:\n"
            "{\n"
            '  "news_index": 0,\n'
            '  "source_name": "TechCrunch",\n'
            '  "company_name": "اسم الشركة أو المنتج",\n'
            '  "title": "عنوان عربي مشوق أقل من 60 حرف",\n'
            '  "description": "وصف قصير مع اسم المصدر",\n'
            '  "tags": ["تقنية", "ذكاء اصطناعي", "أخبار التقنية"],\n'
            '  "style_profile": {\n'
            '    "topic_category": "ai" | "smartphones" | "robotics_cars" | "security_privacy" | "apps_web",\n'
            '    "hook_type": "contradiction" | "shocking_number" | "daily_pain" | "myth_buster",\n'
            '    "mood": "upbeat" | "mystery" | "tense" | "calm",\n'
            '    "ending_type": "polaroid" | "clean_payoff",\n'
            '    "primary_set": "office" | "home" | "street" | "skyline"\n'
            '  },\n'
            '  "scenes": [\n'
            '    {\n'
            '      "speaker": "Hero" | "Robot",\n'
            '      "alarm": false,\n'
            '      "shot_kind": "wide" | "closeup" | "table" | "counter" | "chart" | "icon" | "versus" | "walk",\n'
            '      "world_set": "office" | "home" | "street" | "skyline",\n'
            '      "time_of_day": "night" | "dusk" | "day",\n'
            '      "emotion": "confident" | "shocked" | "smug" | "excited" | "thinking" | "worried",\n'
            '      "pose": "explain" | "present" | "arms_crossed" | "shrug" | "point" | "think" | "facepalm",\n'
            '      "prop_icon": "bulb" | "phone" | "laptop" | "car" | "lock" | "calendar" | "moneybag" | "warning",\n'
            '      "table_doc": "newspaper" | "phone" | "receipt" | "letter",\n'
            '      "text": "جملة عربية طبيعية منطوقة (6-9 كلمات)",\n'
            '      "keyword": "كلمة مفتاحية من 1-3 كلمات",\n'
            '      "card_title": "عنوان عربي واقعي للمشهد",\n'
            '      "card_fact": "تفصيل عربي محدد من 3-6 كلمات",\n'
            '      "stat_number": 90,\n'
            '      "stat_suffix": "%",\n'
            '      "stamp_text": ""\n'
            "    }\n"
            "  ]\n"
            "}\n"
        )

        news_for_prompt = [
            {"index": n["index"], "source": n["source"], "title": n["title"], "summary": n["summary"]}
            for n in news
        ]
        mode_note = (
            "تنبيه مهم جداً: اليوم هو يوم **الاستكشاف الإبداعي الإجباري (EXPLORATION_NEW_STYLE)**! "
            "تجاهل الأساليب الفائزة السابقة وجرّب تركيبة أسلوب جديدة تماماً لم تُستخدم مؤخراً (بيئة جديدة، نوع خطاف جديد، مزاج مختلف، ويمكن أن يبدأ الروبوت الحلقة)."
            if exploration_mode else
            "اليوم هو يوم التطوير الذكي: استلهم من الأساليب الأعلى أداءً في top_performing لكن غيّر البيئة أو الخاتمة أو المزاج عن آخر حلقة."
        )
        user_prompt = (
            f"قواعد القناة وعلم النفس:\n{skill_rules}\n\n"
            f"أحدث الأخبار التقنية الحقيقية اليوم:\n{json.dumps(news_for_prompt, ensure_ascii=False)}\n\n"
            f"إحصائيات القناة وأداء الأساليب السابقة:\n{json.dumps(analytics, ensure_ascii=False)}\n\n"
            f"المواضيع المنشورة سابقاً (اختر موضوعاً مختلفاً كلياً):\n{json.dumps(state.get('published_topics', []), ensure_ascii=False)}\n\n"
            f"{mode_note}\n\nابتكر الحلقة الآن بنفسك بالكامل."
        )

        plan, llm_used = call_llm_json(system_prompt, user_prompt)
        if len(plan.get("scenes", [])) < 7:
            plan, llm_used = call_llm_json(
                system_prompt + "\nتحذير حاسم: أعدت سابقاً أقل من 9 مشاهد. يجب أن يكون عدد عناصر scenes بالضبط 9 مشاهد!",
                user_prompt
            )
        n_idx = int(plan.get("news_index", 0))
        chosen_news = news[n_idx] if 0 <= n_idx < len(news) else (news[0] if news else {})
        source_name = plan.get("source_name") or chosen_news.get("source", "")
        company_name = plan.get("company_name", "")
        print(f"[Brain] ({llm_used}) -> {plan['title']} | {company_name} ({source_name}) | {len(plan.get('scenes', []))} scenes")

        with open(os.path.join(work_dir, "plan.json"), "w", encoding="utf-8") as f:
            json.dump({"plan": plan, "llm_used": llm_used, "source_name": source_name, "company_name": company_name}, f, ensure_ascii=False, indent=2)

        if os.getenv("STOP_AFTER_SCRIPT", "").lower() == "true":
            print("[Brain] STOP_AFTER_SCRIPT=true -> Saved work_tmp/plan.json")
            return

    if not is_longform_publish_day:
        wav_path = os.path.join(work_dir, "dialogue.wav")
        tts_used = generate_dialogue_tts(plan["scenes"], wav_path, tempo=1.15)
        print(f"[TTS] {tts_used}")

        whisper_segs = transcribe_with_whisper(wav_path)
        print(f"[Whisper] {len(whisper_segs)} timed segments.")

        style_profile = plan.get("style_profile", {})
        img_paths = [None] * len(plan["scenes"])
        out_mp4 = os.path.join(work_dir, "final_short.mp4")
        meta = {
            "source": source_name,
            "company": company_name,
            "title": plan["title"],
            "mood": style_profile.get("mood", "upbeat"),
            "ending_type": style_profile.get("ending_type", "polaroid"),
        }
        stats = render_pro_short(wav_path, plan["scenes"], img_paths, whisper_segs, out_mp4, meta=meta, aspect="9:16")
        print(f"[Render] Verified MP4: {stats}")

        upload_res = upload_video_to_youtube(out_mp4, plan["title"], plan.get("description", ""), plan.get("tags", []))
        print(f"[YouTube] {upload_res}")

        tags_str = " ".join(f"#{t.replace(' ', '_')}" for t in plan.get("tags", []))
        social_caption = f"{plan['title']}\n\n{plan.get('description', '')}\n\n{tags_str}".strip()
        fb_res = publish_facebook_reel(out_mp4, social_caption)
        print(f"[Facebook] {fb_res}")
        ig_res = publish_instagram_reel(out_mp4, social_caption)
        print(f"[Instagram] {ig_res}")

        state["last_run"] = datetime.datetime.utcnow().isoformat() + "Z"
        state["published_topics"].append(plan["title"])
        state["analytics_history"].append({
            "date": state["last_run"], "title": plan["title"], "llm": llm_used, "tts": tts_used,
            "source": source_name, "company": company_name, "style_profile": style_profile,
            "whisper_segments": len(whisper_segs), "stats": stats, "upload": upload_res, "fb": fb_res, "ig": ig_res
        })
        if upload_res.get("status") == "uploaded":
            state["total_published"] = state.get("total_published", 0) + 1


    if os.getenv("SKIP_LONGFORM", "").lower() != "true":
        try:
            if not news:
                news = fetch_latest_tech_news(limit=6)
            lf_res = advance_weekly_longform_job(state, news, work_dir="longform_work")
            print(f"[Longform] {lf_res}")
            if is_longform_publish_day and lf_res.get("status") == "published_longform_and_promo":
                state["last_run"] = datetime.datetime.utcnow().isoformat() + "Z"
                if lf_res.get("youtube", {}).get("status") == "uploaded":
                    state["total_published"] = state.get("total_published", 0) + 1
        except Exception as lf_exc:
            print(f"[Longform] Deferred due to non-blocking error: {lf_exc}")
            state.setdefault("recent_errors", []).append({"time": datetime.datetime.utcnow().isoformat() + "Z", "error": f"longform: {lf_exc}"})

    save_json(STATE_FILE, state)


if __name__ == "__main__":
    try:
        run_agent()
    except Exception as exc:
        st = load_json(STATE_FILE, {"recent_errors": []})
        st.setdefault("recent_errors", []).append({"time": datetime.datetime.utcnow().isoformat() + "Z", "error": str(exc)})
        save_json(STATE_FILE, st)
        raise
