# RythuMitra AI — Multi-Profession Voice-First Business, Stock & Weather Assistant

RythuMitra AI is a Telugu, Tenglish, and English voice-first financial, inventory, and weather advisory assistant. Built originally for farmers (**RythuMitra AI**), it seamlessly switches into **Builder (`BuildMitra AI`)**, **Shopkeeper (`ShopMitra AI`)**, and **Voice-Created Custom Business** modes while keeping every mode's books strictly isolated.

## Key Features
- **Multi-Profession Workspaces:** Switch between **Farmer**, **Builder**, **Shopkeeper**, or create a **Custom Business** (type a description or tap **Speak to Fill Form** and AI configures categories, labels, and stock tracking automatically).
- **Telugu / Tenglish / English Voice Agent:** Real `MediaRecorder` upload → **Deepgram Nova-3** STT (with domain keyterm boosting & browser Web Speech fallback) → **Google Gemini (`gemini-3.5-flash-lite`)** → **Deepgram Flux Telugu TTS** (`flux-pavan-te`, `flux-ravi-te`, `flux-sravani-te`) with Indian-system Telugu number-to-words conversion (`₹3,000` → *మూడు వేల రూపాయలు*).
- **Strict Financial Accounting Rules:** Expenses, sales/payments, and losses/wastage are always separated — **crop losses, material wastage, and damaged stock are never subtracted from net result**, and net result is always framed as an **estimate**.
- **Inventory & Stock Tracker:** Automatic stock-in / stock-used updates from voice or bill scans, quick +/- adjustment buttons, and low-stock badges.
- **AI Bill & Invoice Scanner:** Multimodal Gemini Vision extracts line items from farm receipts, cement/brick invoices, or wholesale bills with one-tap batch save.
- **Live Weather & Smart Gemini Advisor:** Open-Meteo weather + Nominatim geocoding (works with towns, sub-areas, and GPS). Sowing/planting questions (Farmer) and concrete/slab/brickwork/painting questions (Builder) route live weather directly into Gemini for tailored go/no-go advice.
- **Budget Limits, Charts & Passbook Export:** Per-mode spending limits with warning/exceeded alerts, 3 interactive Chart.js charts (Expense Breakdown, Income vs Expense, Est. Net Profit), Dark/Light theme, date/sort filters, CSV export, WhatsApp Share, and printable PDF Passbook.
- **Cross-Device Mobile Support:** Responsive PWA-ready layout (`manifest.json`, SVG icon), mobile sticky action dock, and Safari/Chrome audio MIME detection (`webm`/`m4a`/`ogg`/`wav`).

## Tech Stack
- **Frontend:** HTML, CSS, Vanilla JavaScript, Chart.js (`Noto Sans Telugu` + `Plus Jakarta Sans`)
- **Backend:** Python, FastAPI, SQLite (or Postgres via `DATABASE_URL`), SQLModel, `httpx`
- **AI & Voice:** Google Gemini (`gemini-3.5-flash-lite`), Deepgram Nova-3 STT & Flux TTS, Open-Meteo + OpenStreetMap Nominatim

## Folder Structure
```text
rythumitra-ai/
├── README.md
├── render.yaml
├── vercel.json
├── start.bat
├── .env.example
├── .gitignore
├── backend/
│   ├── main.py
│   ├── ai_agent.py
│   ├── voice.py
│   ├── profiles.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   ├── tools.py
│   ├── requirements.txt
│   └── services/
│       ├── ai_service.py
│       ├── voice_service.py
│       ├── analytics_service.py
│       └── weather_service.py
└── frontend/
    ├── index.html
    ├── styles.css
    ├── app.js
    ├── favicon.svg
    └── manifest.json
```

## Deploy to Render (Permanent Public HTTPS URL)
This repo includes [`render.yaml`](./render.yaml) for single-service deployment (backend API + frontend UI served together over HTTPS).

1. Go to [render.com](https://render.com) and sign in with GitHub.
2. Click **New +** → **Blueprint**, select **`sunhith2805/rythumitra-ai`**.
3. When prompted for environment variables, enter:
   - `GEMINI_API_KEY` — from [Google AI Studio](https://aistudio.google.com/apikey)
   - `DEEPGRAM_API_KEY` — from [Deepgram Console](https://console.deepgram.com/)
4. Click **Apply** and wait ~2 minutes for the build to go **Live**.
5. Open your permanent URL (e.g. `https://rythumitra-ai.onrender.com`) on desktop or mobile!

> **Free-tier note:** Render free services spin down after 15 minutes idle (first request takes ~30–50s to wake up), and local SQLite resets on redeploy/restart. Set `DATABASE_URL` to a managed Postgres instance for permanent storage.

## Local Quick Start (Windows)
1. Clone the repository and open a terminal inside the project folder.
2. Run:
   ```powershell
   python -m venv .venv
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   .venv\Scripts\activate
   pip install -r backend/requirements.txt
   copy .env.example backend\.env
   uvicorn backend.main:app --reload
   ```
   *(Or double-click `start.bat`.)*
3. Fill in `GEMINI_API_KEY` (and optional `DEEPGRAM_API_KEY`) inside `backend/.env`.
4. Open **http://127.0.0.1:8000** in Chrome or Edge.
