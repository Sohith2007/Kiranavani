# KiranaVani

A working single-shop prototype for voice-first kirana billing, khata and inventory. Speak or dictate in Hindi, Telugu or English, review the interpreted bill, then confirm to save it.

## Start with Docker

Install and start Docker Desktop (Linux containers), then run from this directory:

```sh
docker compose up --build
```

Open **http://localhost:8080**. Future starts can use `docker compose up`. No API keys or `.env` file are needed for the seeded demo. The image builds the React frontend, serves it through FastAPI, applies the database migration and seeds products/customers on first start. A named volume preserves shop records across restarts.

`docker compose down` stops the app and keeps the records. Do not add `--volumes` unless you intend to delete the database.

This Compose file is project-authored. The official hackathon template was not supplied and could not be retrieved from the gated dashboard, so template compliance is not yet verified.

## What works

- Sell: multilingual commands, quick-add products, customer selection, draft corrections, cash/UPI/credit recording, review/confirm/cancel and receipt printing.
- Khata: customers, opening balances, ledger history and payment collection with retry protection.
- Inventory: product creation/editing/archiving, aliases, prices, stock receipt, counted stock (including zero), movement history and low-stock alerts.
- Today: sales, collections, credit issued, seven-day history, recent bills and CSV export.
- Settings: shop information, default response language and service status.
- Recovery: per-tab checkout session, resumable drafts, persistent confirmation keys, idempotent commits and server-side stock checks.

Money uses integer paise. Quantities use integer thousandths of a selling unit. The model never calculates totals or writes ledger entries.

![KiranaVani Sell screen](docs/assets/sell-hero.jpg)

More screens: [Khata](docs/assets/khata.jpg) · [Inventory](docs/assets/inventory.jpg) · [Today](docs/assets/today.jpg) · [review before saving](docs/assets/sell-confirm.jpg).

## Voice and Wispr Flow

**Wispr Flow desktop dictation:** open Flow, focus the command textarea in Sell, use your configured Flow shortcut, dictate, review, then Send. This uses Flow's normal text insertion, not an embedded Wispr API. The UI does not claim to detect or authenticate Flow.

**Direct microphone:** set `SARVAM_API_KEY` to enable recording inside the app. Recordings stop automatically after 60 seconds. The backend sends audio to Sarvam, processes it in memory and does not write audio files. API keys stay on the server. Without a key, the UI shows Flow/text mode.

**Replies:** enable the speaker button for optional spoken responses. Sarvam TTS falls back to available browser speech synthesis. Hindi/Telugu browser voices depend on the device. Use HTTPS for microphone access on a remote deployment; localhost is supported for local testing.

The organiser's Round 2 email requires using Flow while building: dictate requirements, coding prompts, README and deck. Code compatibility with Flow does not prove that build-process requirement. See [submission checklist](docs/submission-checklist.md). Actual participant dictation and its evidence must be supplied by the team.

## Optional environment variables

Copy `.env.example` to `.env` only if you want to change the defaults. Never commit credentials.

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | `8080` | Local Compose port |
| `SEED_DEMO_DATA` | `true` | Seed a new database with sample shop data |
| `SARVAM_API_KEY` | empty | Direct microphone transcription and server playback |
| `SARVAM_STT_MODEL` | `saaras:v4` | Speech recognition model; verify account availability |
| `SARVAM_TTS_MODEL` | `bulbul:v4-flash` | Speech synthesis model; verify account availability |
| `TTS_ENABLED` | `true` | Enable Sarvam playback when configured |
| `LLM_PROVIDER` | `rules` | Set `openai-compatible` to enable remote command extraction |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible endpoint |
| `LLM_MODEL` | `gpt-4o-mini` | Configured model identifier |
| `LLM_API_KEY` | empty | Server-side model credential |

The optional LLM falls back to the local interpreter on provider failures. Keys enable paid external services under your own provider account. Live provider success is not implied by a configured key; use a short real recording to verify it.

For local development, `DATABASE_URL`, `AUTO_MIGRATE`, `CORS_ORIGINS` and speech timeout/speaker settings are also available in `backend/app/config.py`. Compose pins the database to its persistent volume.

## Local development

Python 3.10+ and Node.js 22 are supported. In PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
cd frontend
npm ci
npm run build
cd ..
.\scripts\start.ps1
```

Open **http://localhost:8000**. For frontend hot reload, run `npm run dev` in `frontend` in a second terminal and use http://localhost:5173. Its `/api` proxy targets the backend at port 8000.

The existing Windows Store Python installation may not launch inside a restricted automation sandbox. Run it in a normal terminal or grant the test process access; recreating the environment is not necessary when it works outside the sandbox.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests
cd frontend
npm test
npm run test:ui
npm run build
```

Backend tests use a dedicated `backend/data/test_kirana.db`, recreated for every test. They do not use the shop database. The acceptance gate exercises 45 fixed text scenarios: 15 per language, at least 90% intent/entity accuracy per language. This is not a speech-recognition benchmark or field trial.

Visual QA was also run in Chromium against an isolated QA database: cash sale, khata credit sale, khata collection, voice price change, stock receipt, inventory and Today. No browser console errors were observed. This is local desktop QA, not a real-device or noisy-store trial.

API docs: http://localhost:8080/docs. Health check: http://localhost:8080/api/health.

## Submission artifacts

- [Pitch deck (PDF, 8 slides)](docs/KiranaVani-pitch-deck.pdf), generated from [docs/deck.html](docs/deck.html) by [scripts/build_deck.py](scripts/build_deck.py).
- [Architecture summary](docs/architecture.md)
- [3-minute demo walkthrough](docs/demo-walkthrough.md)
- [Sample commands and expected results](samples/demo_commands.md)
- [Acceptance report](samples/acceptance_report.json) and [scenarios](samples/acceptance_scenarios.json)
- [Submission checklist and known gaps](docs/submission-checklist.md)

To rebuild the deck, run `.\\.venv\\Scripts\\python.exe scripts\\build_deck.py`, then print `docs/deck.html` to PDF with Chrome or Edge (16:9, no headers/footers). The generated PDF is committed so the deck can be reviewed without a browser.

## Boundaries

This is a local single-shop hackathon prototype. It records cash/UPI payments and does not initiate transfers. There is no authentication, multi-shop tenancy, tax/GST engine, returns workflow or production backup service. Compose binds to localhost. Add authentication, HTTPS and a backup plan before exposing customer data on a public server. Keep one application worker with the SQLite deployment.

The frontend is React 19 + Vite in JSX. The PRD's TypeScript preference is not implemented; the HTTP contract is validated with Pydantic on the backend. The deck and demo walkthrough are written for the submission; the required public video and dashboard upload still need the team.

Project notes: [architecture](docs/architecture.md), [demo walkthrough](docs/demo-walkthrough.md), [submission checklist](docs/submission-checklist.md).
