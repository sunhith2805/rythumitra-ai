# RythuMitra AI — Android App (Capacitor 7)

This folder wraps the RythuMitra AI web UI (`../frontend/`) into a native Android APK using **Capacitor 7**, with native microphone, camera, gallery, GPS location, and dark-green theme permissions preconfigured.

- **App ID:** `com.rythumitra.ai`
- **App Name:** `RythuMitra AI`
- **Default Backend API:** `https://rythumitra-ai.onrender.com`

## Download the APK (No Android Studio Needed)
GitHub Actions automatically builds `RythuMitra-AI.apk` whenever `frontend/` or `mobile/` changes on `main`:

1. Open the repository's **Actions** tab on GitHub.
2. Click **Build Android APK** → pick the latest green run.
3. Under **Artifacts**, download **`RythuMitra-AI-Android-APK`** and unzip **`RythuMitra-AI.apk`**.
4. Copy to your Android phone, tap the APK, allow **Install unknown apps**, and open **RythuMitra AI**.

## Rebuild with a Different Backend URL
In GitHub **Actions** → **Build Android APK** → **Run workflow**, enter your custom HTTPS backend URL in **`api_base_url`**.

## Local Development (Optional, requires Android Studio)
```bash
cd mobile
npm install
node scripts/sync-web.mjs
npx cap sync android
npx cap open android
```
