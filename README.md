# Seminar Radar AI — Jabodetabek (Offline Only)

Sistem AI otomatis (Rp0 / gratis) untuk memantau **seminar, konferensi, workshop, expo, dan networking event OFFLINE (tatap muka — tanpa webinar)** di **Jabodetabek** lalu mengirim ringkasannya langsung ke **Gmail** 2x sehari (07.00 & 18.00 WIB).

## Topik yang Dipantau
- **AI & Technology**
- **Networking & Relasi** (founder meetup, startup pitch, business networking)
- **IDX & Pasar Modal** (Sekolah Pasar Modal offline, Public Expose tatap muka, event BEI)
- **Bisnis & Ekspor** (pameran dagang/trade show, Kemendag/PPEJP, forum bisnis B2B)
- **Financials & Market** (seminar investasi, perbankan, fintech, market outlook)

## Sumber Data (Offline Only)
1. **AllEvents Jabodetabek** (Jakarta, Tangerang/BSD, Bogor, Bekasi/Cikarang — Business, Tech, Finance, Seminars, Startups)
2. **Meetup Jakarta In-Person** (`eventType=PHYSICAL` saja, menolak event online)
3. **Luma Jakarta Offline** (`lu.ma/jakarta`)
4. **Google News RSS (Offline)** (query khusus jadwal seminar/forum tatap muka IDX, Ekspor, AI, Market dengan filter `-webinar -online -zoom`)

## Setup Cepat (2 Menit)

Buka repo ini di GitHub → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**, lalu tambahkan:

| Secret Name | Wajib? | Cara Dapat |
|---|---|---|
| `GMAIL_USER` | Wajib | Alamat Gmail kamu (misal `nama@gmail.com`) |
| `GMAIL_APP_PASSWORD` | Wajib | Buat 16-digit App Password di [Google Account → App Passwords](https://myaccount.google.com/apppasswords) (pastikan 2-Step Verification aktif) |
| `GEMINI_API_KEY` | Disarankan (Gratis) | Ambil gratis di [Google AI Studio](https://aistudio.google.com/apikey). Kalau kosong, sistem otomatis pakai filter lokal. |
| `GMAIL_TO` | Opsional | Email penerima jika berbeda dari `GMAIL_USER` |

## Tes Manual
- Di GitHub: buka tab **Actions** → **Seminar Radar AI (Jabodetabek)** → klik **Run workflow**.
- Di lokal:
  ```bash
  pip install -r requirements.txt
  python main.py --dry-run
  ```
