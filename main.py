"""Main entrypoint for Seminar Radar AI (Jabodetabek)."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

from ai_filter import filter_with_gemini
from notifier import build_email_html, send_gmail_smtp
from sources import collect_all_candidates

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
SEEN_PATH = BASE_DIR / "seen_events.json"


def _event_id(ev: dict[str, Any]) -> str:
    raw = (ev.get("url") or ev.get("title") or "").strip().lower()
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def load_seen() -> dict[str, str]:
    if not SEEN_PATH.exists():
        return {}
    try:
        data = json.loads(SEEN_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
        return {}
    except Exception:
        return {}


def save_seen(seen: dict[str, str]) -> None:
    """Persist seen event IDs and prune entries older than 60 days."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
    pruned = {k: v for k, v in seen.items() if v >= cutoff}
    SEEN_PATH.write_text(json.dumps(pruned, indent=2, sort_keys=True), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seminar Radar AI for Jabodetabek")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run collectors & AI filter without sending email or updating seen_events.json",
    )
    args = parser.parse_args()

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    seen = load_seen()

    raw_candidates = collect_all_candidates()

    # Deduplicate against seen_events.json and within this run
    new_candidates: list[dict[str, Any]] = []
    batch_ids: set[str] = set()
    for ev in raw_candidates:
        eid = _event_id(ev)
        if eid in seen or eid in batch_ids:
            continue
        batch_ids.add(eid)
        ev["_eid"] = eid
        new_candidates.append(ev)

    print(f"[INFO] {len(new_candidates)} new unseen candidates (total raw: {len(raw_candidates)})")

    if not new_candidates:
        print("[INFO] No new candidates found. Skipping email.")
        return

    approved, mode_used = filter_with_gemini(new_candidates, config)
    print(f"[INFO] {len(approved)} events approved via {mode_used}")

    if not approved:
        print("[INFO] No relevant upcoming Jabodetabek events after filtering. Skipping email.")
        return

    subject, html_body, plain_body = build_email_html(approved, mode_used)

    if args.dry_run:
        preview_path = BASE_DIR / "preview_digest.html"
        preview_path.write_text(html_body, encoding="utf-8")
        print(f"\n[DRY-RUN] Preview saved to {preview_path}")
        print(f"[DRY-RUN] Subject: {subject}\n")
        print(plain_body)
        return

    send_gmail_smtp(subject, html_body, plain_body)

    now_iso = datetime.now(timezone.utc).isoformat()
    for ev in approved:
        seen[_event_id(ev)] = now_iso
    save_seen(seen)
    print(f"[OK] Updated seen_events.json ({len(seen)} tracked events)")


if __name__ == "__main__":
    main()
