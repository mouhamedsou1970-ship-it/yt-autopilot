import re, requests, xml.etree.ElementTree as ET

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

RSS_FEEDS = [
    ("TechCrunch", "https://techcrunch.com/feed/"),
    ("The Verge", "https://www.theverge.com/rss/index.xml"),
    ("9to5Mac", "https://9to5mac.com/feed/"),
    ("ArsTechnica", "https://feeds.arstechnica.com/arstechnica/technology-lab"),
]

MEDIA_NS = "{http://search.yahoo.com/mrss/}"
CONTENT_NS = "{http://purl.org/rss/1.0/modules/content/}"
ATOM_NS = "{http://www.w3.org/2005/Atom}"


def _clean_html(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", txt).strip()[:280]


def _extract_image_from_entry(entry, raw_html: str) -> str:
    for tag in (f"{MEDIA_NS}content", f"{MEDIA_NS}thumbnail", "enclosure"):
        el = entry.find(tag)
        if el is not None and el.attrib.get("url"):
            u = el.attrib["url"]
            if any(ext in u.lower() for ext in (".jpg", ".jpeg", ".png", ".webp")) or "media" in u.lower():
                return u
    m = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', raw_html or "", re.I)
    return m.group(1) if m else ""


def _fetch_og_image(article_url: str) -> str:
    if not article_url:
        return ""
    try:
        r = requests.get(article_url, headers={"User-Agent": UA}, timeout=8)
        if not r.ok:
            return ""
        m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', r.text, re.I)
        if not m:
            m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', r.text, re.I)
        return m.group(1) if m else ""
    except Exception:
        return ""


def fetch_latest_tech_news(limit: int = 8) -> list[dict]:
    items = []
    per_feed = max(2, limit // len(RSS_FEEDS))
    for source_name, url in RSS_FEEDS:
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=12)
            if not r.ok:
                continue
            root = ET.fromstring(r.content)
            entries = root.findall(".//item") or root.findall(f".//{ATOM_NS}entry")
            count = 0
            for entry in entries:
                title = (entry.findtext("title") or entry.findtext(f"{ATOM_NS}title") or "").strip()
                link_el = entry.find(f"{ATOM_NS}link")
                link = (entry.findtext("link") or (link_el.attrib.get("href") if link_el is not None else "") or "").strip()
                raw_desc = (
                    entry.findtext(f"{CONTENT_NS}encoded")
                    or entry.findtext("description")
                    or entry.findtext(f"{ATOM_NS}content")
                    or entry.findtext(f"{ATOM_NS}summary")
                    or ""
                )
                img_url = _extract_image_from_entry(entry, raw_desc)
                if not img_url and link:
                    img_url = _fetch_og_image(link)
                pub = (entry.findtext("pubDate") or entry.findtext(f"{ATOM_NS}updated") or "").strip()
                if title:
                    items.append({
                        "index": len(items),
                        "source": source_name,
                        "title": title,
                        "summary": _clean_html(raw_desc),
                        "link": link,
                        "image_url": img_url,
                        "date": pub,
                    })
                    count += 1
                if count >= per_feed or len(items) >= limit:
                    break
            if len(items) >= limit:
                return items
        except Exception:
            continue
    return items
