@echo off
echo ==========================================
echo   Starting RythuMitra AI Server...
echo ==========================================

if not exist .venv (
    echo Creating Python virtual environment...
    python -m venv .venv
)

call .venv\Scripts\activate.bat
echo Installing dependencies...
pip install -q -r backend\requirements.txt

if not exist .env (
    copy .env.example .env >nul
    echo Created .env from .env.example. Add your GEMINI_API_KEY inside .env!
)

echo.
echo Open in browser: http://127.0.0.1:8000
echo Press CTRL+C to stop the server.
echo.
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
pause
