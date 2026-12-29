# RythuMitra AI (రైతుమిత్ర AI)

**An AI-powered Telugu voice assistant for farmers** — track farming expenses, crop damage reports, agricultural sales, and estimated net results through simple Telugu, Tenglish, or English voice and text commands.

> **Disclaimer:** Any financial figures used during demos are illustrative sample inputs only. Estimated net results represent simple revenue minus expense calculations (`total_sales_revenue − total_expenses`), **not** guaranteed profit. Farmer-reported crop damage is tracked separately and never double-counted as an expense.

---

## Key Features

- **Telugu, Tenglish & English Voice Assistant:** Farmers can speak naturally or type commands and receive Telugu voice confirmations.
- **Strict Separation of Financial Records:** Separate SQLite tables for `Expense`, `CropLoss` (tagged `farmer_reported`), and `CropSale` (auto-calculated as `quantity × price_per_unit`).
- **Financial Summary:** Live totals for expenses, sales revenue, crop damage reports, and estimated net result.
- **Text Input Backup:** Full keyboard/text alternative when background noise or Wi-Fi affects microphone capture.
- **Mobile & Laptop Responsive UI:** Built for rural farmers with HTTPS microphone support.

---

## Architecture

```mermaid
flowchart LR
    U["Farmer (Laptop / Mobile HTTPS)"] --> FE["Frontend (Vercel)<br/>HTML / CSS / JS"]
    FE -->|REST API| BE["Backend (Render)<br/>Python + FastAPI"]
    BE --> DG["Deepgram API<br/>Nova-3 STT & Flux Telugu TTS"]
    BE --> GM["Gemini API<br/>Intent & Telugu Reply"]
    BE --> DB[("SQLite<br/>rythumitra.db")]
```

| Layer | Technology | Role |
| :--- | :--- | :--- |
| **Frontend** | HTML, CSS, JavaScript (Vercel) | Farmer-friendly UI, mic recording, Telugu/English toggle, dashboard |
| **Backend** | Python, FastAPI, SQLModel (Render) | API routes, strict accounting tools (`tools.py`), CORS, env var management |
| **Speech** | Deepgram Nova-3 STT & Flux Telugu TTS (+ optional Sarvam / browser fallback) | Telugu Speech-to-Text (`te`) and MP3 voice confirmations |
| **AI Brain** | Google Gemini (`gemini-3.5-flash-lite`) + offline fallback parser | Intent detection, structured extraction, Telugu replies |
| **Database** | SQLite | Lightweight local database (`rythumitra.db`) |

---

## Project Structure

```text
rythumitra-ai/
├── backend/
│   ├── main.py                  # FastAPI server & API routes
│   ├── database.py              # SQLite engine & session helpers
│   ├── models.py                # Expense, CropLoss, CropSale, Transaction, ChatLog
│   ├── tools.py                 # Core accounting helpers & financial summary
│   ├── ai_agent.py              # Member 1: Gemini AI intent & reply engine
│   ├── voice.py                 # Member 1: Deepgram Nova-3 STT & Flux Telugu TTS
│   ├── schemas.py               # Pydantic request/response schemas
│   ├── requirements.txt         # Python dependencies
│   ├── .env.example             # Safe API key template (never commit .env)
│   └── services/
│       ├── ai_service.py        # Gemini AI + offline Telugu/Tenglish/English parser
│       ├── analytics_service.py # Dashboard analytics & CSV export
│       └── voice_service.py     # Deepgram STT & optional Sarvam STT/TTS
├── frontend/                    # Web UI (served by Vercel in production)
│   ├── index.html
│   ├── style.css
│   └── script.js
├── start.bat                    # Windows local startup helper
├── vercel.json                  # Vercel static config (optional)
├── README.md                    # Project overview, QA checklist & deployment guide
└── .gitignore                   # Blocks .env, venv/, *.db, and *.mp3 from GitHub
```

---

## Local Setup

### 1. Clone the repository
```bash
git clone https://github.com/sunhith2805/rythumitra-ai.git
cd rythumitra-ai
```

### 2. Set up the Backend
```bash
cd backend
python -m venv venv
# Windows (PowerShell):
venv\Scripts\Activate.ps1
# macOS / Linux:
# source venv/bin/activate

pip install -r requirements.txt
```

Copy `backend/.env.example` to `backend/.env` (never commit `backend/.env` to GitHub):
```env
GEMINI_API_KEY=your_gemini_api_key_here
DEEPGRAM_API_KEY=your_deepgram_api_key_here
```

Start the FastAPI server from `backend/`:
```bash
uvicorn main:app --reload
```
Open **http://127.0.0.1:8000** (or API docs at **http://127.0.0.1:8000/docs**).

---

## End-to-End Hackathon QA Checklist

Run all four official demo sentences **in order** against a clean database (`₹0` starting state):

| Step | Farmer Voice / Text Input | Expected System Behavior |
| :---: | :--- | :--- |
| **1** | *"I spent ₹3,000 on fertilizers."* (or Telugu/Tenglish equivalent) | Adds ₹3,000 under `fertilizers`. Total Expenses = **₹3,000**. Plays Telugu confirmation. |
| **2** | *"My one acre of crop was damaged due to heavy rain."* | Logs 1 crop loss marked `farmer_reported`. Total Expenses stays **₹3,000** (no double counting). |
| **3** | *"I sold 20 quintals of rice at ₹15,000 per quintal."* | Calculates **₹3,00,000** Sales Revenue automatically. Estimated Net Result = **₹2,97,000**. |
| **4** | *"Tell me my financial summary."* | Speaks & displays: Expenses **₹3,000**, Revenue **₹3,00,000**, Estimated Net **₹2,97,000**, and **1 acre** reported damaged. |

---

## Deployment Guide

### Backend — Render
1. Merge all team PRs into `main` on GitHub (verify `backend/.env` never appears in `git status`).
2. Go to [render.com](https://render.com) → sign in with GitHub → **New +** → **Web Service**.
3. Select `sunhith2805/rythumitra-ai` and configure:
   - **Root Directory:** `backend`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
4. Open **Environment Variables** in Render and add:
   - `GEMINI_API_KEY`
   - `DEEPGRAM_API_KEY`
5. Click **Deploy Web Service** and copy the live backend URL (e.g., `https://rythumitra-api.onrender.com`).

### Frontend — Vercel
1. Update **line 1** of `frontend/script.js` so `API_BASE` points to your live Render URL, then push to GitHub.
2. Go to [vercel.com](https://vercel.com) → sign in with GitHub → **Add New Project**.
3. Import `sunhith2805/rythumitra-ai`, set **Root Directory** to `frontend`, and click **Deploy**.
4. Open the live Vercel **HTTPS** link on both a laptop and a mobile phone (HTTPS is required for microphone access on mobile browsers) and re-run the 4-step QA checklist.

---

## Security & Demo Preparation Checklist

- [ ] Confirm `backend/.env`, `backend/venv/`, `*.db`, and `*.mp3` never appear in `git status` or GitHub commits.
- [ ] Delete `rythumitra.db` (or restart with a clean database) right before judging so numbers update live from **₹0**.
- [ ] Warm up the Render backend URL ~2 minutes before presenting (free tier services sleep after inactivity).
- [ ] Tell judges explicitly that demo figures are illustrative and net results are estimates, not guaranteed profit.
- [ ] Keep the text input box ready as a backup in case hackathon hall Wi-Fi or background noise interferes with the microphone.
