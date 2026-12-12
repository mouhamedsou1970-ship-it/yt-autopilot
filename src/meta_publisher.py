import os, time, requests

GRAPH = "https://graph.facebook.com/v21.0"


def publish_facebook_reel(video_path: str, caption: str) -> dict:
    """يرفع الريلز مباشرة إلى صفحة فيسبوك عبر Meta Graph API."""
    page_id = os.getenv("FB_PAGE_ID", "").strip()
    token = os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
    if not page_id or not token:
        return {"status": "skipped_missing_fb_secrets"}
    if os.getenv("DRY_RUN", "true").lower() == "true":
        return {"status": "dry_run_skipped_fb"}

    # 1) Start upload session
    r1 = requests.post(
        f"{GRAPH}/{page_id}/video_reels",
        data={"upload_phase": "start", "access_token": token},
        timeout=30,
    )
    if not r1.ok:
        return {"status": "fb_start_error", "code": r1.status_code, "detail": r1.text[:200]}
    d1 = r1.json()
    vid_id = d1.get("video_id")
    upload_url = d1.get("upload_url") or f"https://rupload.facebook.com/video-upload/v21.0/{vid_id}"

    # 2) Upload binary MP4
    file_size = os.path.getsize(video_path)
    with open(video_path, "rb") as f:
        r2 = requests.post(
            upload_url,
            headers={
                "Authorization": f"OAuth {token}",
                "offset": "0",
                "file_size": str(file_size),
            },
            data=f,
            timeout=180,
        )
    if not r2.ok:
        return {"status": "fb_upload_error", "code": r2.status_code, "detail": r2.text[:200]}

    # 3) Finish & publish
    r3 = requests.post(
        f"{GRAPH}/{page_id}/video_reels",
        data={
            "upload_phase": "finish",
            "video_id": vid_id,
            "video_state": "PUBLISHED",
            "description": caption[:2000],
            "access_token": token,
        },
        timeout=45,
    )
    if not r3.ok:
        return {"status": "fb_finish_error", "code": r3.status_code, "detail": r3.text[:200]}
    return {"status": "published", "video_id": vid_id}


def _upload_temp_github_asset(video_path: str) -> tuple[str, str]:
    """يرفع الفيديو مؤقتاً إلى GitHub Release للحصول على رابط HTTPS مباشر لإنستغرام ثم يحذفه."""
    gh_tok = os.getenv("GITHUB_TOKEN", "").strip()
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    if not gh_tok or not repo:
        return "", ""
    hdrs = {"Authorization": f"Bearer {gh_tok}", "Accept": "application/vnd.github+json"}
    rel_url = f"https://api.github.com/repos/{repo}/releases/tags/temp-reel-host"
    r = requests.get(rel_url, headers=hdrs, timeout=20)
    if r.status_code == 404:
        r = requests.post(
            f"https://api.github.com/repos/{repo}/releases",
            headers=hdrs,
            json={"tag_name": "temp-reel-host", "name": "Temporary Reel Host", "prerelease": True},
            timeout=20,
        )
    if not r.ok:
        return "", ""
    rel = r.json()
    up_base = rel["upload_url"].split("{")[0]
    fname = f"reel_{int(time.time())}.mp4"
    with open(video_path, "rb") as f:
        ru = requests.post(
            f"{up_base}?name={fname}",
            headers={**hdrs, "Content-Type": "video/mp4"},
            data=f,
            timeout=180,
        )
    if not ru.ok:
        return "", ""
    asset = ru.json()
    return asset.get("browser_download_url", ""), asset.get("url", "")


def _delete_temp_github_asset(asset_api_url: str):
    gh_tok = os.getenv("GITHUB_TOKEN", "").strip()
    if asset_api_url and gh_tok:
        try:
            requests.delete(
                asset_api_url,
                headers={"Authorization": f"Bearer {gh_tok}", "Accept": "application/vnd.github+json"},
                timeout=20,
            )
        except Exception:
            pass


def publish_instagram_reel(video_path: str, caption: str) -> dict:
    """ينشر الريلز على إنستغرام عبر Meta Graph API باستخدام رابط استضافة مؤقت."""
    ig_id = os.getenv("IG_USER_ID", "").strip()
    token = os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
    if not ig_id or not token:
        return {"status": "skipped_missing_ig_secrets"}
    if os.getenv("DRY_RUN", "true").lower() == "true":
        return {"status": "dry_run_skipped_ig"}

    video_url, asset_api_url = _upload_temp_github_asset(video_path)
    if not video_url:
        return {"status": "ig_error", "detail": "Could not host temporary video URL via GITHUB_TOKEN"}

    try:
        r1 = requests.post(
            f"{GRAPH}/{ig_id}/media",
            data={
                "media_type": "REELS",
                "video_url": video_url,
                "caption": caption[:2200],
                "share_to_feed": "true",
                "access_token": token,
            },
            timeout=45,
        )
        if not r1.ok:
            return {"status": "ig_container_error", "code": r1.status_code, "detail": r1.text[:200]}
        creation_id = r1.json().get("id")

        for _ in range(24):
            time.sleep(5)
            st = requests.get(
                f"{GRAPH}/{creation_id}",
                params={"fields": "status_code", "access_token": token},
                timeout=20,
            ).json()
            code = st.get("status_code")
            if code == "FINISHED":
                break
            if code == "ERROR":
                return {"status": "ig_processing_error", "detail": st}

        r2 = requests.post(
            f"{GRAPH}/{ig_id}/media_publish",
            data={"creation_id": creation_id, "access_token": token},
            timeout=45,
        )
        if not r2.ok:
            return {"status": "ig_publish_error", "code": r2.status_code, "detail": r2.text[:200]}
        return {"status": "published", "media_id": r2.json().get("id")}
    finally:
        _delete_temp_github_asset(asset_api_url)
