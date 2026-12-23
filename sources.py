"""Multi-source collector for upcoming OFFLINE Jabodetabek seminars & networking events."""

from __future__ import annotations

import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

import requests
from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
HEADERS = {"User-Agent": USER_AGENT, "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7"}

LUMA_JAKARTA_PLACE_ID = "discplace-D0vMN5ttALav9XP"

ALLEVENTS_FEEDS = [
    ("Bisnis & Ekspor", "jakarta/business"),
    ("AI & Technology", "jakarta/technology"),
    ("Financials & Market", "jakarta/finance"),
    ("Bisnis & Ekspor", "jakarta/seminars"),
    ("Networking & Relasi", "jakarta/startups"),
    ("Bisnis & Ekspor", "tangerang/business"),
    ("Networking & Relasi", "bogor/business"),
    ("Bisnis & Ekspor", "bekasi/business"),
]

MEETUP_QUERIES = [
    ("AI & Technology", "AI"),
    ("AI & Technology", "Technology"),
    ("Networking & Relasi", "Networking"),
    ("Bisnis & Ekspor", "Business"),
    ("Financials & Market", "Finance"),
    ("Networking & Relasi", "Startup"),
]

# Offline-only Google News RSS queries (explicitly exclude webinar/online/zoom)
GOOGLE_NEWS_QUERIES = [
    (
        "IDX & Pasar Modal",
        '("Sekolah Pasar Modal" OR "Public Expose" OR "Capital Market" OR "Bursa Efek Indonesia" OR IDX) '
        '(seminar OR forum OR konferensi OR summit OR pendaftaran OR jadwal) '
        '(Jakarta OR Jabodetabek OR SCBD OR BEI) -webinar -online -zoom -daring when:10d',
    ),
    (
        "Bisnis & Ekspor",
        '(seminar OR workshop OR pelatihan OR forum OR expo OR pameran) '
        '(ekspor OR bisnis OR perdagangan OR UMKM OR Kemendag OR PPEJP) '
        '(Jakarta OR Jabodetabek OR Depok OR Tangerang OR BSD OR Bekasi OR Bogor) '
        '-webinar -online -zoom -daring when:10d',
    ),
    (
        "AI & Technology",
        '(seminar OR conference OR summit OR hackathon OR workshop OR meetup) '
        '(AI OR "artificial intelligence" OR teknologi OR startup OR networking) '
        '(Jakarta OR Jabodetabek OR BSD OR Tangerang OR Depok OR Bekasi OR Bogor) '
        '-webinar -online -zoom -daring when:10d',
    ),
    (
        "Financials & Market",
        '(seminar OR forum OR summit OR outlook OR konferensi) '
        '(investasi OR saham OR finansial OR market OR fintech OR perbankan) '
        '(Jakarta OR Jabodetabek OR SCBD OR Kuningan OR Sudirman) '
        '-webinar -online -zoom -daring when:10d',
    ),
]


def _clean_html(text: str) -> str:
    if not text:
        return ""
    soup = BeautifulSoup(text, "html.parser")
    return re.sub(r"\s+", " ", soup.get_text(" ")).strip()


def _parse_iso_future(dt_str: str | None) -> bool:
    """Return True if dt_str is missing/unparseable or in the future (with 6h grace)."""
    if not dt_str:
        return True
    try:
        dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        return dt.timestamp() >= (now.timestamp() - 6 * 3600)
    except Exception:
        return True


def fetch_allevents_jabodetabek() -> list[dict[str, Any]]:
    """Fetch upcoming offline seminars, conferences, expos & meetups in Jabodetabek from AllEvents."""
    results: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for topic_hint, path in ALLEVENTS_FEEDS:
        url = f"https://allevents.in/{path}"
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for card in soup.select("li.event-card"):
                link = (card.get("data-link") or "").strip()
                if not link or link in seen_urls:
                    continue
                title_el = card.select_one(".title h3") or card.select_one("h3")
                date_el = card.select_one(".date")
                loc_el = card.select_one(".location") or card.select_one(".subtitle")
                if not title_el:
                    continue

                title = title_el.get_text(" ", strip=True)
                date_raw = date_el.get_text(" ", strip=True) if date_el else ""
                loc_raw = loc_el.get_text(" ", strip=True) if loc_el else "Jabodetabek"

                # Strict offline check
                combined_check = f"{title} {loc_raw}".lower()
                if any(w in combined_check for w in ["online", "webinar", "virtual", "zoom"]):
                    continue

                seen_urls.add(link)
                results.append(
                    {
                        "source": "AllEvents Jabodetabek",
                        "topic_hint": topic_hint,
                        "title": title,
                        "url": link,
                        "date_raw": date_raw,
                        "location_raw": loc_raw,
                        "organizer": "",
                        "description": f"Offline event di {loc_raw}. Jadwal: {date_raw}.",
                        "is_upcoming_listing": True,
                    }
                )
        except Exception as exc:
            print(f"[WARN] AllEvents ({path}) failed: {exc}")

    return results


def fetch_meetup_jakarta_inperson() -> list[dict[str, Any]]:
    """Fetch strictly PHYSICAL (in-person) upcoming Meetup events in Jakarta."""
    results: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for topic_hint, keyword in MEETUP_QUERIES:
        url = (
            "https://www.meetup.com/find/?"
            f"keywords={urllib.parse.quote(keyword)}&location=id--Jakarta&source=EVENTS&eventType=inPerson"
        )
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            match = re.search(
                r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
                resp.text,
                re.S,
            )
            if not match:
                continue
            nd = json.loads(match.group(1))
            apollo = nd.get("props", {}).get("pageProps", {}).get("__APOLLO_STATE__", {})

            for key, val in apollo.items():
                if not (key.startswith("Event:") and isinstance(val, dict)):
                    continue
                # STRICT: reject online/virtual events
                if val.get("eventType") != "PHYSICAL":
                    continue
                title = (val.get("title") or "").strip()
                event_url = (val.get("eventUrl") or "").strip()
                dt_str = val.get("dateTime") or ""
                if not title or not event_url or event_url in seen_urls:
                    continue
                if not _parse_iso_future(dt_str):
                    continue

                venue_name = ""
                venue_city = ""
                venue_ref = val.get("venue")
                if isinstance(venue_ref, dict) and venue_ref.get("__ref"):
                    vobj = apollo.get(venue_ref["__ref"], {})
                    venue_name = (vobj.get("name") or "").strip()
                    venue_city = (vobj.get("city") or "").strip()

                group_name = ""
                group_ref = val.get("group")
                if isinstance(group_ref, dict) and group_ref.get("__ref"):
                    gobj = apollo.get(group_ref["__ref"], {})
                    group_name = (gobj.get("name") or "").strip()

                loc_parts = [p for p in [venue_name, venue_city] if p]
                location = ", ".join(loc_parts) if loc_parts else "Jakarta (In-Person)"

                seen_urls.add(event_url)
                results.append(
                    {
                        "source": "Meetup Jakarta (Offline)",
                        "topic_hint": topic_hint,
                        "title": title,
                        "url": event_url,
                        "date_raw": dt_str,
                        "location_raw": location,
                        "organizer": group_name,
                        "description": _clean_html(val.get("description") or "")[:400],
                        "is_upcoming_listing": True,
                    }
                )
        except Exception as exc:
            print(f"[WARN] Meetup ({keyword}) failed: {exc}")

    return results


def fetch_luma_jakarta_offline() -> list[dict[str, Any]]:
    """Fetch upcoming OFFLINE Luma events in Jakarta."""
    results: list[dict[str, Any]] = []
    url = (
        "https://api.lu.ma/discover/get-paginated-events?"
        f"discover_place_api_id={LUMA_JAKARTA_PLACE_ID}&pagination_limit=30"
    )
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return results
        entries = resp.json().get("entries", [])
        for entry in entries:
            ev = entry.get("event") or {}
            # Strict offline only
            if (ev.get("location_type") or "").lower() == "online":
                continue
            title = (ev.get("name") or "").strip()
            slug = (ev.get("url") or "").strip()
            start_at = ev.get("start_at") or ""
            if not title or not slug or not _parse_iso_future(start_at):
                continue

            geo = ev.get("geo_address_info") or {}
            location = (
                geo.get("full_address")
                or geo.get("address")
                or geo.get("city_state")
                or "Jakarta"
            )

            results.append(
                {
                    "source": "Luma Jakarta (Offline)",
                    "topic_hint": "AI & Technology",
                    "title": title,
                    "url": f"https://lu.ma/{slug}",
                    "date_raw": start_at,
                    "location_raw": location,
                    "organizer": (entry.get("calendar") or {}).get("name", ""),
                    "description": "",
                    "is_upcoming_listing": True,
                }
            )
    except Exception as exc:
        print(f"[WARN] Luma Jakarta failed: {exc}")

    return results


def fetch_google_news_rss() -> list[dict[str, Any]]:
    """Fetch upcoming offline seminar/conference announcements via Google News RSS."""
    results: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    for topic_hint, query in GOOGLE_NEWS_QUERIES:
        url = (
            "https://news.google.com/rss/search?"
            f"q={urllib.parse.quote(query)}&hl=id&gl=ID&ceid=ID:id"
        )
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            root = ET.fromstring(resp.content)
            for item in root.findall(".//item")[:10]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub_date = (item.findtext("pubDate") or "").strip()
                desc = _clean_html(item.findtext("description") or "")
                source_el = item.find("source")
                source_name = (
                    source_el.text.strip()
                    if source_el is not None and source_el.text
                    else "Google News"
                )

                norm_t = title.lower()
                if not title or not link or norm_t in seen_titles:
                    continue
                seen_titles.add(norm_t)

                results.append(
                    {
                        "source": f"News Radar ({source_name})",
                        "topic_hint": topic_hint,
                        "title": title,
                        "url": link,
                        "date_raw": pub_date,
                        "location_raw": "Jabodetabek (Offline — cek venue di link)",
                        "organizer": source_name,
                        "description": desc[:350],
                        "is_upcoming_listing": False,
                    }
                )
        except Exception as exc:
            print(f"[WARN] Google News ({topic_hint}) failed: {exc}")

    return results


def collect_all_candidates() -> list[dict[str, Any]]:
    """Run all offline-focused collectors, prioritizing official Luma/Meetup links over AllEvents mirrors."""
    candidates: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    for name, fn in [
        ("Luma Jakarta (Offline)", fetch_luma_jakarta_offline),
        ("Meetup Jakarta (Offline)", fetch_meetup_jakarta_inperson),
        ("AllEvents Jabodetabek", fetch_allevents_jabodetabek),
        ("Google News RSS (Offline)", fetch_google_news_rss),
    ]:
        items = fn()
        kept = 0
        for item in items:
            norm_title = re.sub(r"[^a-z0-9]+", " ", item["title"].lower()).strip()
            if norm_title in seen_titles:
                continue
            seen_titles.add(norm_title)
            candidates.append(item)
            kept += 1
        print(f"[INFO] Collected {kept} unique candidates from {name} (raw: {len(items)})")
    return candidates
