"""AI filter & structured extractor using Gemini Free Tier (strictly OFFLINE Jabodetabek)."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from typing import Any

import requests

WIB = timezone(timedelta(hours=7))

ONLINE_BANNED_PATTERNS = [
    r"\bwebinar\b",
    r"\bonline event\b",
    r"\bonline workshop\b",
    r"\bonline seminar\b",
    r"\bvirtual event\b",
    r"\bvirtual summit\b",
    r"\bvia zoom\b",
    r"\bzoom meeting\b",
    r"\bgoogle meet\b",
    r"\bdaring\b",
    r"\blivestream\b",
    r"\blive streaming\b",
]

NON_SEMINAR_BANNED_PATTERNS = [
    r"\btennis\b",
    r"\bbasketball\b",
    r"\bbadminton\b",
    r"\bpickleball\b",
    r"\bchristmas party\b",
    r"\bcomedy\b",
    r"\bbook swap\b",
    r"\btrek\b",
    r"\bmount\b",
    r"\bhiking\b",
    r"\bdopamine land\b",
    r"\bpet expo\b",
    r"\bkaraoke\b",
    r"\bfun run\b",
    r"\bkonser\b",
]

PLACEHOLDER_SPAM_PATTERNS = [
    r"\blorem ipsum\b",
    r"\bpolished, professional tone\b",
    r"\badditional organizer guidance\b",
]

PAST_RECAP_PATTERNS = [
    r"\bgelar seminar\b",
    r"\bhadirkan seminar\b",
    r"\bhadiri\b",
    r"\bdiikuti\s+\d+",
    r"\btelah digelar\b",
    r"\btelah berlangsung\b",
    r"\bsukses digelar\b",
    r"\bberhasil digelar\b",
    r"\bmenggelar seminar\b",
    r"\bmengadakan seminar\b",
    r"\bsukses selenggarakan\b",
]

EVENT_REQUIRED_KEYWORDS = [
    "seminar", "workshop", "pelatihan", "meetup", "summit", "conference",
    "konferensi", "forum", "public expose", "paparan publik",
    "sekolah pasar modal", "pendampingan", "bootcamp", "talkshow", "networking",
    "pendaftaran", "registrasi", "expo", "exhibition", "hackathon", "salon", "pitch",
]

TOPIC_KEYWORDS: dict[str, list[str]] = {
    "IDX & Pasar Modal": [
        "idx", "bursa efek", "pasar modal", "sekolah pasar modal", "public expose",
        "paparan publik", "saham", "emiten", "ipo", "ojk", "ticmi", "reksa dana", "bei",
    ],
    "AI & Technology": [
        "ai", "artificial intelligence", "machine learning", "llm", "genai",
        "chatgpt", "gemini", "tech", "teknologi", "cloud", "data", "developer",
        "hackathon", "digital innovation", "machines", "robotics",
    ],
    "Networking & Relasi": [
        "networking", "relasi", "meetup", "founder", "startup", "profesional",
        "professional", "mixer", "entrepreneur", "pitch", "co-founder", "apéro", "apero",
        "pertemuan", "deepcircle", "community",
    ],
    "Bisnis & Ekspor": [
        "ekspor", "export", "impor", "bisnis", "business", "umkm", "kemendag",
        "ppejp", "perdagangan", "trade", "b2b", "logistics", "warehousing",
        "exhibition", "furniture", "industrial", "supply chain", "miner", "franchise",
    ],
    "Financials & Market": [
        "finance", "financial", "finansial", "market", "investasi", "investing",
        "ekonomi", "fintech", "wealth", "makro", "banking", "insurance", "perbankan",
    ],
}


def _is_stale_news(raw: str, max_age_days: int = 10) -> bool:
    if not raw:
        return False
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age_days = (datetime.now(timezone.utc) - dt.astimezone(timezone.utc)).total_seconds() / 86400
        return age_days > max_age_days
    except Exception:
        return False


def _format_wib_date(raw: str) -> str:
    if not raw:
        return "Cek link pendaftaran"
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(WIB)
        days = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]
        months = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
        return f"{days[dt.weekday()]}, {dt.day} {months[dt.month - 1]} {dt.year} • {dt.strftime('%H:%M')} WIB"
    except Exception:
        return raw[:42]


def _pre_filter_candidates(
    candidates: list[dict[str, Any]], config: dict[str, Any]
) -> list[dict[str, Any]]:
    """Strictly remove webinars/online events, non-Jabodetabek cities, sports/party events, and stale recaps."""
    excluded_cities = [c.lower() for c in config.get("excluded_cities", [])]
    jabodetabek_terms = [
        "jakarta", "jabodetabek", "bogor", "depok", "tangerang", "bsd",
        "bekasi", "cikarang", "jiexpo", "westin", "scbd", "sudirman", "kuningan", "e-disc",
    ]
    cleaned: list[dict[str, Any]] = []

    for ev in candidates:
        title_desc = f"{ev['title']} {ev.get('description', '')} {ev.get('location_raw', '')}".lower()

        # 1. Strictly reject webinars & online events
        if config.get("offline_only", True):
            if any(re.search(pat, title_desc) for pat in ONLINE_BANNED_PATTERNS):
                continue

        # 2. Reject non-seminar leisure/sports events and placeholder/lorem-ipsum spam
        if any(re.search(pat, title_desc) for pat in NON_SEMINAR_BANNED_PATTERNS):
            continue
        if any(re.search(pat, title_desc) for pat in PLACEHOLDER_SPAM_PATTERNS):
            continue

        # 3. Reject excluded cities outside Jabodetabek
        if any(city in title_desc for city in excluded_cities) and not any(
            j in title_desc for j in jabodetabek_terms
        ):
            continue

        # 4. For news RSS items, reject stale news, past recaps, and non-event articles
        if not ev.get("is_upcoming_listing"):
            if _is_stale_news(ev.get("date_raw", ""), max_age_days=10):
                continue
            if any(re.search(pat, title_desc) for pat in PAST_RECAP_PATTERNS):
                continue
            if not any(kw in title_desc for kw in EVENT_REQUIRED_KEYWORDS):
                continue

        cleaned.append(ev)
    return cleaned


def _local_fallback_filter(
    candidates: list[dict[str, Any]], config: dict[str, Any]
) -> list[dict[str, Any]]:
    """Rule-based filter used when GEMINI_API_KEY is not set or API fails."""
    min_score = int(config.get("min_relevance_score", 6))
    approved: list[dict[str, Any]] = []

    for ev in candidates:
        text = f"{ev['title']} {ev.get('description', '')} {ev.get('location_raw', '')}".lower()

        best_cat = ev.get("topic_hint", "AI & Technology")
        best_hits = 0
        total_hits = 0
        for cat, kws in TOPIC_KEYWORDS.items():
            hits = sum(1 for kw in kws if re.search(rf"\b{re.escape(kw)}\b", text))
            total_hits += hits
            if hits > best_hits:
                best_hits = hits
                best_cat = cat

        if total_hits == 0:
            continue

        score = 6 + min(3, total_hits) + (1 if ev.get("is_upcoming_listing") else 0)
        if score < min_score:
            continue

        loc = ev.get("location_raw", "Jabodetabek")
        approved.append(
            {
                "title": ev["title"],
                "url": ev["url"],
                "category": best_cat,
                "score": min(10, score),
                "date_display": _format_wib_date(ev.get("date_raw", "")),
                "location_display": f"Offline — {loc}",
                "price_status": "Gratis" if "gratis" in text or "free" in text else "Cek Link",
                "why_attend": (
                    f"Event tatap muka di {loc} terkait {best_cat}"
                    + (f" oleh {ev['organizer']}" if ev.get("organizer") else "")
                    + "."
                ),
                "source": ev["source"],
            }
        )

    approved.sort(key=lambda x: (-x["score"], x["title"]))
    return approved[: int(config.get("max_events_per_email", 15))]


def filter_with_gemini(
    candidates: list[dict[str, Any]], config: dict[str, Any]
) -> tuple[list[dict[str, Any]], str]:
    """
    Filter and structure candidates in a single Gemini API batch call.
    Returns (filtered_events, mode_used).
    """
    candidates = _pre_filter_candidates(candidates, config)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("[INFO] GEMINI_API_KEY not set; using smart local fallback filter.")
        return _local_fallback_filter(candidates, config), "local-fallback"

    if not candidates:
        return [], "gemini"

    model = config.get("gemini_model", "gemini-2.5-flash")
    today_wib = datetime.now(WIB).strftime("%Y-%m-%d %H:%M WIB")
    min_score = int(config.get("min_relevance_score", 6))
    max_events = int(config.get("max_events_per_email", 15))

    batch = []
    for idx, ev in enumerate(candidates[:45]):
        batch.append(
            {
                "id": idx,
                "source": ev["source"],
                "is_upcoming_listing": ev.get("is_upcoming_listing", False),
                "title": ev["title"],
                "date_raw": ev.get("date_raw", ""),
                "location_raw": ev.get("location_raw", ""),
                "organizer": ev.get("organizer", ""),
                "snippet": ev.get("description", "")[:220],
            }
        )

    prompt = f"""Kamu adalah asisten AI kurator SEMINAR & EVENT OFFLINE (TATAP MUKA) untuk user di JABODETABEK (Jakarta, Bogor, Depok, Tangerang/BSD, Bekasi/Cikarang), Indonesia.
Waktu sekarang: {today_wib}.

Topik yang dicari user:
1. AI & Technology
2. Networking & Relasi (founder meetup, business networking, startup pitch, professional mixer)
3. IDX & Pasar Modal (Sekolah Pasar Modal offline, Public Expose tatap muka, event BEI/IDX)
4. Bisnis & Ekspor (seminar ekspor, pameran dagang/trade show, Kemendag/PPEJP, forum bisnis B2B)
5. Financials & Market (seminar investasi, perbankan, fintech, market outlook)

ATURAN SANGAT KETAT:
- HANYA TERIMA event OFFLINE / TATAP MUKA di wilayah JABODETABEK.
- TOLAK SEMUA WEBINAR, event online, virtual, Zoom, daring, atau livestreaming.
- TOLAK berita liputan acara yang SUDAH LEWAT (misal "hadiri", "sukses digelar", "telah berlangsung").
- TOLAK event offline di LUAR Jabodetabek (Bali, Surabaya, Bandung, Jogja, Singapore, dll).
- TOLAK event hiburan/olahraga/non-profesional (tenis, basket, konser, pesta, pet expo).
- Beri skor relevansi 1-10. Kembalikan hanya event dengan skor >= {min_score}, maksimal {max_events} event terbaik.
- Kembalikan HANYA JSON array valid (tanpa markdown fence) dengan schema:
[
  {{
    "id": <int sesuai input>,
    "category": "<pilih satu: AI & Technology | Networking & Relasi | IDX & Pasar Modal | Bisnis & Ekspor | Financials & Market>",
    "score": <int 6-10>,
    "date_display": "<tanggal & jam rapi format WIB, atau 'Cek link pendaftaran'>",
    "location_display": "<misal 'Offline — The Westin Jakarta' atau 'Offline — ICE BSD Tangerang'>",
    "price_status": "<Gratis | Berbayar | Cek Link>",
    "why_attend": "<1 kalimat singkat bahasa Indonesia kenapa seminar/event tatap muka ini bagus untuk belajar atau cari relasi>"
  }}
]

Daftar kandidat event:
{json.dumps(batch, ensure_ascii=False)}
"""

    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        f"?key={api_key}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }

    try:
        resp = requests.post(endpoint, json=payload, timeout=45)
        resp.raise_for_status()
        data = resp.json()
        raw_text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        raw_text = re.sub(r"^```json\s*|\s*```$", "", raw_text, flags=re.S).strip()
        parsed = json.loads(raw_text)

        approved: list[dict[str, Any]] = []
        for item in parsed:
            idx = item.get("id")
            if not isinstance(idx, int) or idx < 0 or idx >= len(candidates):
                continue
            orig = candidates[idx]
            score = int(item.get("score", 6))
            if score < min_score:
                continue
            approved.append(
                {
                    "title": orig["title"],
                    "url": orig["url"],
                    "category": item.get("category", orig.get("topic_hint", "AI & Technology")),
                    "score": score,
                    "date_display": item.get("date_display") or _format_wib_date(orig.get("date_raw", "")),
                    "location_display": item.get("location_display") or f"Offline — {orig.get('location_raw', 'Jabodetabek')}",
                    "price_status": item.get("price_status", "Cek Link"),
                    "why_attend": item.get("why_attend", ""),
                    "source": orig["source"],
                }
            )

        approved.sort(key=lambda x: (-x["score"], x["title"]))
        return approved[:max_events], f"gemini ({model})"
    except Exception as exc:
        print(f"[WARN] Gemini API failed ({exc}); falling back to local filter.")
        return _local_fallback_filter(candidates, config), "local-fallback"
