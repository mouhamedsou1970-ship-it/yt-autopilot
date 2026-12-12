import os, base64, json, requests

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"


def _download_valid_image(url: str, out_path: str) -> str | None:
    if not url or not url.startswith("http"):
        return None
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=12)
        ctype = r.headers.get("Content-Type", "").lower()
        if r.ok and len(r.content) > 8000 and ("image" in ctype or any(ext in url.lower() for ext in (".jpg", ".jpeg", ".png", ".webp"))):
            with open(out_path, "wb") as f:
                f.write(r.content)
            return out_path
    except Exception:
        pass
    return None


def _fetch_wikimedia_image(query: str, out_path: str) -> str | None:
    """يجلب صوراً رسمية/واقعية من Wikipedia & Wikimedia Commons مجاناً بدون مفتاح API."""
    q = (query or "").strip()
    if not q:
        return None
    try:
        # 1. Try Wikipedia summary thumbnail for exact company/product
        slug = q.replace(" ", "_")
        wr = requests.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}", headers={"User-Agent": UA}, timeout=10)
        if wr.ok:
            data = wr.json()
            thumb = (data.get("originalimage") or data.get("thumbnail") or {}).get("source", "")
            if thumb and not thumb.lower().endswith(".svg"):
                saved = _download_valid_image(thumb, out_path)
                if saved:
                    return saved
        # 2. Fallback: Wikimedia Commons image search
        cr = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query", "generator": "search", "gsrsearch": f"{q} filetype:bitmap",
                "gsrnamespace": 6, "gsrlimit": 3, "prop": "imageinfo", "iiprop": "url", "format": "json"
            },
            headers={"User-Agent": UA},
            timeout=10
        )
        if cr.ok:
            pages = (cr.json().get("query") or {}).get("pages") or {}
            for p in pages.values():
                for info in p.get("imageinfo", []):
                    u = info.get("url", "")
                    ul = u.lower()
                    if u and not any(bad in ul for bad in (".svg", "diagram", "schematic", "blueprint", "patent", "drawing", "chart", "logo")):
                        saved = _download_valid_image(u, out_path)
                        if saved:
                            return saved
    except Exception:
        pass
    return None


def _vision_pick_best(candidates_bytes: list[bytes], scene_desc: str) -> int:
    g_key = os.getenv("GOOGLE_AI_KEY", "").strip()
    if not g_key or not candidates_bytes:
        return 0 if candidates_bytes else -1
    parts = [{
        "text": (
            f"Scene topic: {scene_desc}\n"
            "Pick the best clean, modern technology/product photo (0, 1, 2...). "
            "REJECT (-1) if cheesy office stock people, distracting text, or unrelated.\n"
            'Return JSON ONLY: {"best_index": <int or -1>}'
        )
    }]
    for b in candidates_bytes:
        parts.append({"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(b).decode("ascii")}})
    try:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={g_key}",
            headers={"User-Agent": UA, "Content-Type": "application/json"},
            json={"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}},
            timeout=25
        )
        if r.ok:
            txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            idx = int(json.loads(txt).get("best_index", -1))
            if -1 <= idx < len(candidates_bytes):
                return idx
    except Exception:
        pass
    return -1


def fetch_scene_media(scenes: list[dict], article_image_url: str, out_dir: str) -> list[str | None]:
    """يجلب صور الأخبار الحقيقية أولاً (صورة المقال، ثم Wikimedia/Wikipedia)، ثم Pixabay كاحتياط."""
    os.makedirs(out_dir, exist_ok=True)
    px_key = os.getenv("PIXABAY_KEY", "").strip()
    results = []
    used_article_img = False

    for i, sc in enumerate(scenes):
        vt = sc.get("visual_type", "")
        if vt not in ("news_photo", "pixabay_photo"):
            results.append(None)
            continue

        out_p = os.path.join(out_dir, f"scene_{i}.jpg")
        chosen = None

        # 1) Real article cover/product image (once per video for the main news shot)
        if article_image_url and not used_article_img:
            chosen = _download_valid_image(article_image_url, out_p)
            if chosen:
                used_article_img = True

        # 2) Wikimedia Commons / Wikipedia real entity/product photo
        if not chosen:
            wiki_q = sc.get("media_query") or sc.get("pixabay_query") or ""
            chosen = _fetch_wikimedia_image(wiki_q, out_p)

        # 3) Pixabay + Vision QC fallback
        if not chosen and px_key:
            q = sc.get("media_query") or sc.get("pixabay_query") or "modern technology"
            desc = f"{sc.get('keyword', '')} - {sc.get('text', '')}"
            try:
                r = requests.get(
                    "https://pixabay.com/api/",
                    params={"key": px_key, "q": q, "image_type": "photo", "per_page": 4, "safesearch": "true"},
                    headers={"User-Agent": UA},
                    timeout=15
                )
                hits = r.json().get("hits", []) if r.ok else []
                cand_bytes, cand_urls = [], []
                for h in hits[:3]:
                    u_small = h.get("webformatURL")
                    u_big = h.get("largeImageURL") or u_small
                    if not u_small:
                        continue
                    ir = requests.get(u_small, headers={"User-Agent": UA}, timeout=12)
                    if ir.ok and len(ir.content) > 4000:
                        cand_bytes.append(ir.content)
                        cand_urls.append(u_big)
                best_idx = _vision_pick_best(cand_bytes, desc)
                if best_idx >= 0:
                    big_r = requests.get(cand_urls[best_idx], headers={"User-Agent": UA}, timeout=18)
                    data = big_r.content if big_r.ok else cand_bytes[best_idx]
                    with open(out_p, "wb") as f:
                        f.write(data)
                    chosen = out_p
            except Exception:
                pass

        results.append(chosen)
    return results


# Backward compatibility alias
def fetch_verified_pixabay_images(scenes: list[dict], out_dir: str) -> list[str | None]:
    return fetch_scene_media(scenes, "", out_dir)
