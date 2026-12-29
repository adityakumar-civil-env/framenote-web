# FrameNote Full-Stack (Flask + Neon PostgreSQL / SQLite + Razorpay + SEO)

Complete production-ready web backend for **FrameNote** — matching the architecture of an indie SaaS with real authentication, cloud notebook sync, public shareable links, Razorpay checkout, legal compliance pages, and SEO lecture note pages.

## What's Included
- **Real Auth** (`/api/auth/register`, `/api/auth/login`, `/api/auth/logout`, `/api/auth/me`) — Werkzeug password hashing + DB session tokens (works with both web cookies and Chrome Extension `Bearer` tokens).
- **Cloud Database Auto-Switch** — Works zero-config locally with SQLite (`framenote.db`), automatically switches to **Neon PostgreSQL** when `DATABASE_URL` is set.
- **Extension ↔ Website Sync** (`POST /api/sync/frame`) — Ready for FrameNote v2 extension (see `extension_sync_snippet.js`).
- **Real Shareable Links** (`/share/<share_id>`) — Read-only public handout view with clickable YouTube timestamps.
- **Razorpay Checkout Ready** (`POST /api/payments/create-order`, `POST /api/payments/verify`) — HMAC-SHA256 verified ₹99/mo & ₹708/yr upgrades.
- **Chrome/Edge Web Store Legal Pages** (`/privacy`, `/terms`, `/contact`) + `/install` store redirect.
- **SEO & Public Lecture Library** (`/lectures`, `/lectures/<slug>`, `/llms.txt`, `/robots.txt`, `/sitemap.xml`).

## Run Locally
```bash
pip install -r requirements.txt
python app.py
```
Open `http://localhost:5000`.

## Deploy on Render (Free Tier)
1. Push this folder to a new GitHub repo.
2. In Render, click **New → Web Service** (or **Blueprint** using `render.yaml`).
3. Set env vars: `DATABASE_URL` (your Neon Postgres URL), `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `EXTENSION_STORE_URL`.
4. Deploy — tables auto-create on first boot!
