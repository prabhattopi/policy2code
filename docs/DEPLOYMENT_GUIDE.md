# Policy2Code — Free Production Deployment Guide (Render + Vercel)

Follow these exact steps to deploy **Policy2Code** live at **$0 cost** for hackathon judging.

---

## Step 1: Push Project to Public GitHub Repository

1. Create a new **Public** repository on GitHub named `policy2code` (do NOT initialize with README/license since our local repo already has them).
2. From `~/OneDrive/Desktop/policy2code` in Git Bash:
   ```bash
   git remote add origin https://github.com/<YOUR_GITHUB_USERNAME>/policy2code.git
   git push -u origin main
   ```
3. Verify on GitHub that `.env` and `.venv` and `node_modules` are **NOT** uploaded (`.gitignore` protects them).

---

## Step 2: Deploy Backend (`apps/api` + Playwright) on Render (Free Tier)

Because Playwright Chromium requires Linux system libraries, we deploy using our root [`Dockerfile`](../Dockerfile) + [`render.yaml`](../render.yaml):

1. Go to `https://dashboard.render.com` → Sign in with GitHub.
2. Click **New +** → **Blueprint** (or **Web Service** → select your `policy2code` repo).
   - If using **Web Service** manually:
     - **Language / Runtime:** `Docker`
     - **Region:** Closest to you (e.g., Singapore / Oregon)
     - **Instance Type:** `Free`
     - **Health Check Path:** `/health`
3. Under **Environment Variables**, add:
   - `APP_ENV` = `production`
   - `GEMINI_API_KEY` = *(your Google AI Studio key)*
   - `GEMINI_MODEL` = `gemini-3.5-flash-lite`
   - `GROQ_API_KEY` = *(your Groq key)*
   - `GROQ_MODEL` = `openai/gpt-oss-120b`
   - `OPENROUTER_API_KEY` = *(your OpenRouter key)*
   - `OPENROUTER_MODEL` = `openrouter/free`
   - `CORS_ORIGINS` = `http://localhost:3000` *(we will add your Vercel URL in Step 4!)*
4. Click **Deploy Web Service**. Wait ~4–6 minutes for the Docker build (Chromium OS dependencies install automatically).
5. Once live, test `https://<your-render-service>.onrender.com/health` in your browser!

> **Note on Render Free Tier:** Free instances spin down after 15 minutes of inactivity. Before recording your demo video (and mention in Devpost README), visit `/health` once so the container is warm (~30s first cold start).

---

## Step 3: Deploy Frontend (`apps/web`) on Vercel (Free Hobby Tier)

1. Go to `https://vercel.com/new` → Sign in with GitHub → Import `policy2code`.
2. **CRITICAL — Set Root Directory:**
   - Click **Edit** next to **Root Directory** and choose `apps/web`.
3. Under **Environment Variables**, add:
   - `NEXT_PUBLIC_API_URL` = `https://<your-render-service>.onrender.com` *(NO trailing slash!)*
4. Click **Deploy**. In ~60 seconds, Vercel gives you `https://<your-app>.vercel.app`.

---

## Step 4: Connect CORS & Verify End-to-End Live

1. Go back to **Render Dashboard** → your `policy2code-api` service → **Environment**.
2. Update `CORS_ORIGINS` to include your Vercel URL (comma-separated, no spaces needed):
   ```text
   https://<your-app>.vercel.app,http://localhost:3000
   ```
3. Save (Render auto-restarts in ~15s).
4. Open `https://<your-app>.vercel.app`:
   - Verify top-right says **`API Online | gemini → groq → openrouter`**.
   - Click **"Load NovaPulse Demo"** → **"Run Audit"**!
   - Confirm live React Flow graph animates, Compliance Score `5/100` appears, and Unified Diff patches render cleanly!
