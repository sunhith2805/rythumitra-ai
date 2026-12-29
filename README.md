# RythuMitra AI — Voice-First Farm Budget Assistant

RythuMitra AI is a Telugu, Tenglish, and English voice-based farm financial assistant built to help farmers track **expenses**, **crop losses**, **crop sales**, and **net profit** effortlessly.

## Tech Stack
- **Frontend:** HTML, CSS, Vanilla JavaScript (Green & White mobile-responsive UI, Vercel-ready)
- **Backend:** Python, FastAPI, SQLite, SQLModel
- **AI & Voice:** Google Gemini (`gemini-3.5-flash-lite`), Deepgram STT / Sarvam Saaras STT & Sarvam Bulbul TTS, plus zero-key Browser Web Speech API fallback

## Folder Structure
```text
rythumitra-ai/
├── README.md
├── .env.example
├── .gitignore
├── vercel.json
├── start.bat
├── backend/
│   ├── main.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   ├── requirements.txt
│   └── services/
│       ├── ai_service.py
│       ├── voice_service.py
│       └── analytics_service.py
└── frontend/
    ├── index.html
    ├── styles.css
    └── app.js
```

## Quick Start (Windows)
1. Extract `rythumitra-ai.zip`.
2. Double-click **`start.bat`** (it automatically creates `.venv`, installs dependencies, copies `.env.example` to `.env`, and starts the server).
3. Open **http://127.0.0.1:8000** in Chrome or Edge.

## Manual Setup (VS Code Terminal)
```bash
cd rythumitra-ai
python -m venv .venv
.venv\Scripts\activate
pip install -r backend/requirements.txt
copy .env.example .env
uvicorn backend.main:app --reload
```

## Adding API Keys
Edit `.env`:
- `GEMINI_API_KEY` — Free key from https://aistudio.google.com/apikey
- `DEEPGRAM_API_KEY` — Optional (for `/api/voice` audio uploads)
- `SARVAM_API_KEY` — Optional (for Telugu Bulbul TTS & Saaras STT)

> **Demo Safety:** Even if no API keys are added yet, the app automatically falls back to built-in Telugu/Tenglish/English parsing and Browser Voice (`te-IN` / `en-IN`), so your live demo will never crash.
