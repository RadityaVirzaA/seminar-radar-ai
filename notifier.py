"""HTML Gmail digest builder & SMTP sender."""

from __future__ import annotations

import html
import os
import smtplib
from datetime import datetime, timezone, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

WIB = timezone(timedelta(hours=7))

CATEGORY_COLORS = {
    "AI & Technology": ("#1d4ed8", "#dbeafe"),
    "Networking & Relasi": ("#7e22ce", "#f3e8ff"),
    "IDX & Pasar Modal": ("#047857", "#d1fae5"),
    "Bisnis & Ekspor": ("#b45309", "#fef3c7"),
    "Financials & Market": ("#be123c", "#ffe4e6"),
}


def build_email_html(events: list[dict[str, Any]], mode_used: str) -> tuple[str, str, str]:
    """Return (subject, html_body, plain_text_body)."""
    now_wib = datetime.now(WIB)
    date_label = now_wib.strftime("%d %b %Y")
    subject = f"Seminar Offline Jabodetabek ({len(events)} Event Baru) — {date_label}"

    cards_html: list[str] = []
    plain_lines: list[str] = [
        f"SEMINAR RADAR JABODETABEK — {date_label}",
        f"Ditemukan {len(events)} event relevan (filter: {mode_used})",
        "=" * 50,
        "",
    ]

    for i, ev in enumerate(events, 1):
        cat = ev.get("category", "AI & Technology")
        fg, bg = CATEGORY_COLORS.get(cat, ("#334155", "#f1f5f9"))
        title = html.escape(ev["title"])
        url = html.escape(ev["url"], quote=True)
        date_disp = html.escape(ev.get("date_display", "Cek link"))
        loc_disp = html.escape(ev.get("location_display", "Jabodetabek"))
        price = html.escape(ev.get("price_status", "Cek Link"))
        why = html.escape(ev.get("why_attend", ""))
        source = html.escape(ev.get("source", ""))
        score = ev.get("score", 7)

        cards_html.append(
            f"""
            <div style="border:1px solid #e2e8f0;border-radius:12px;padding:16px;margin-bottom:14px;background:#ffffff;">
              <div style="margin-bottom:8px;">
                <span style="display:inline-block;padding:3px 10px;border-radius:999px;font-size:12px;font-weight:600;color:{fg};background:{bg};">
                  {html.escape(cat)}
                </span>
                <span style="display:inline-block;margin-left:6px;padding:3px 8px;border-radius:999px;font-size:11px;font-weight:600;color:#475569;background:#f1f5f9;">
                  Skor {score}/10 • {price}
                </span>
              </div>
              <div style="font-size:16px;font-weight:700;color:#0f172a;line-height:1.35;margin-bottom:6px;">
                {i}. {title}
              </div>
              <div style="font-size:13px;color:#334155;margin-bottom:6px;">
                📅 <strong>{date_disp}</strong> &nbsp;|&nbsp; 📍 {loc_disp}
              </div>
              <div style="font-size:13px;color:#475569;line-height:1.45;margin-bottom:12px;">
                {why} <span style="color:#94a3b8;">({source})</span>
              </div>
              <a href="{url}" target="_blank" style="display:inline-block;padding:8px 14px;background:#0f172a;color:#ffffff;text-decoration:none;border-radius:8px;font-size:13px;font-weight:600;">
                Daftar / Cek Detail →
              </a>
            </div>
            """
        )

        plain_lines.extend(
            [
                f"{i}. [{cat}] {ev['title']} (Skor {score}/10 | {price})",
                f"   Tanggal : {ev.get('date_display', 'Cek link')}",
                f"   Lokasi  : {ev.get('location_display', 'Jabodetabek')}",
                f"   Info    : {ev.get('why_attend', '')}",
                f"   Link    : {ev['url']}",
                "",
            ]
        )

    html_body = f"""<!DOCTYPE html>
<html>
<body style="margin:0;padding:16px;background:#f8fafc;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
  <div style="max-width:640px;margin:0 auto;">
    <div style="background:#0f172a;color:#ffffff;padding:20px 22px;border-radius:14px;margin-bottom:16px;">
      <div style="font-size:12px;letter-spacing:0.06em;text-transform:uppercase;color:#94a3b8;margin-bottom:4px;">
        AI Seminar Radar • Offline Only Jabodetabek (Tanpa Webinar)
      </div>
      <div style="font-size:20px;font-weight:700;">
        {len(events)} Seminar &amp; Event Tatap Muka — {date_label}
      </div>
      <div style="font-size:13px;color:#cbd5e1;margin-top:6px;">
        Topik: AI &amp; Tech • Networking/Relasi • IDX/Pasar Modal • Bisnis &amp; Ekspor • Financials/Market
      </div>
    </div>

    {''.join(cards_html)}

    <div style="text-align:center;font-size:12px;color:#94a3b8;margin-top:18px;">
      Dikirim otomatis oleh Seminar Radar AI ({html.escape(mode_used)}) • Event yang sudah dikirim tidak akan diulang.
    </div>
  </div>
</body>
</html>"""

    return subject, html_body, "\n".join(plain_lines)


def send_gmail_smtp(subject: str, html_body: str, plain_body: str) -> None:
    """Send HTML email via Gmail SMTP using App Password."""
    gmail_user = os.getenv("GMAIL_USER", "").strip()
    gmail_pass = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    gmail_to = os.getenv("GMAIL_TO", "").strip() or gmail_user

    if not gmail_user or not gmail_pass:
        raise RuntimeError(
            "GMAIL_USER and GMAIL_APP_PASSWORD environment variables are required to send email."
        )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"Seminar Radar AI <{gmail_user}>"
    msg["To"] = gmail_to

    msg.attach(MIMEText(plain_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
        server.login(gmail_user, gmail_pass)
        server.sendmail(gmail_user, [gmail_to], msg.as_string())

    print(f"[OK] Email sent to {gmail_to}: {subject}")
