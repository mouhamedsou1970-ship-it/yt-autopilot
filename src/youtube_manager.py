import os, json


def fetch_video_performance(yt, video_ids: list[str]) -> dict:
    """يجلب المشاهدات والإعجابات والتعليقات لآخر الفيديوهات المنشورة دفعة واحدة."""
    clean_ids = [vid for vid in video_ids if vid][-15:]
    if not clean_ids:
        return {}
    resp = yt.videos().list(part="statistics", id=",".join(clean_ids)).execute()
    out = {}
    for item in resp.get("items", []):
        st = item.get("statistics", {})
        out[item["id"]] = {
            "views": int(st.get("viewCount", 0)),
            "likes": int(st.get("likeCount", 0)),
            "comments": int(st.get("commentCount", 0)),
        }
    return out


def fetch_channel_analytics_summary(history: list[dict] | None = None) -> dict:
    """يقرأ إحصائيات القناة وأداء آخر الفيديوهات عبر YouTube Data API لتمكين العقل من تكييف الأسلوب."""
    history = history or []
    token_raw = os.getenv("YT_TOKEN_JSON", "").strip()
    if not token_raw or os.getenv("DRY_RUN", "true").lower() == "true":
        return {
            "mode": "dry_run_or_no_token",
            "top_performing": [],
            "low_performing": [],
            "recent_styles": [h.get("style_profile") for h in history[-5:] if h.get("style_profile")],
        }

    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    info = json.loads(token_raw)
    creds = Credentials.from_authorized_user_info(info)
    yt = build("youtube", "v3", credentials=creds)
    ch = yt.channels().list(part="statistics,snippet", mine=True).execute()
    items = ch.get("items", [])
    stats = items[0]["statistics"] if items else {}

    vid_ids = [
        (h.get("upload") or {}).get("video_id")
        for h in history
        if (h.get("upload") or {}).get("video_id")
    ]
    perf_map = fetch_video_performance(yt, vid_ids)

    ranked = []
    for h in history:
        vid = (h.get("upload") or {}).get("video_id")
        if vid and vid in perf_map:
            p = perf_map[vid]
            h["yt_perf"] = p
            ranked.append({
                "title": h.get("title", ""),
                "views": p["views"],
                "likes": p["likes"],
                "comments": p["comments"],
                "style_profile": h.get("style_profile", {}),
            })

    ranked.sort(key=lambda x: (x["views"], x["likes"]), reverse=True)
    return {
        "mode": "live_youtube",
        "subscribers": stats.get("subscriberCount"),
        "views": stats.get("viewCount"),
        "video_count": stats.get("videoCount"),
        "top_performing": ranked[:3],
        "low_performing": ranked[-3:] if len(ranked) > 3 else [],
        "recent_styles": [h.get("style_profile") for h in history[-5:] if h.get("style_profile")],
    }


def upload_video_to_youtube(video_path: str, title: str, description: str, tags: list[str]) -> dict:
    if os.getenv("DRY_RUN", "true").lower() == "true":
        return {"status": "dry_run_skipped_upload", "video_path": video_path, "title": title}

    token_raw = os.getenv("YT_TOKEN_JSON", "").strip()
    if not token_raw:
        raise RuntimeError("Missing YT_TOKEN_JSON secret for live upload.")

    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds = Credentials.from_authorized_user_info(json.loads(token_raw))
    yt = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title[:95],
            "description": description,
            "tags": tags[:15],
            "categoryId": "28",
            "defaultLanguage": "ar",
        },
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(video_path, chunksize=-1, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = req.execute()
    return {"status": "uploaded", "video_id": resp.get("id")}
