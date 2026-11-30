# Verification record

Checked on 30 November 2026 against the local repository. This record separates automated checks, local browser QA and things that still require the team or external accounts.

## Passed

- **Backend:** 34 pytest tests passing, including billing, cancellation, stale proposals, duplicate confirmation, overselling, exact money, multilingual extraction, catalogue quick-add, zero counted stock and mocked speech/LLM contracts.
- **Acceptance gate:** 45/45 fixed scenarios, 15 each in Hindi, Telugu and English. Intent and entity accuracy is 100% per language in `samples/acceptance_report.json`. The threshold is 90%.
- **Frontend unit tests:** 3 Node tests for exact paise, milli-units and rejected inputs.
- **Frontend UI tests:** 4 jsdom workflow tests covering explicit bill confirmation, duplicate-click protection, lost-response recovery, zero counted stock and khata payment submission.
- **Build:** `npm run build` produced the production bundle.
- **Browser QA:** Chromium, isolated QA database, no console errors. Verified: cash sale (₹152), khata credit sale (₹152), khata collection (₹152), voice price change (₹28 → ₹30), stock receipt (+12 packets), Inventory, Khata ledger, Today and Settings. Screenshots are in `docs/assets/`.
- **Compose configuration:** `docker compose config --quiet` validates.
- **Deck:** `docs/KiranaVani-pitch-deck.pdf`, 8 pages at 16:9 (960 × 540 pt), generated from `docs/deck.html` by `scripts/build_deck.py` and Chrome headless.
- **Git:** local repository initialized; credentials, runtime databases, virtual environments and generated frontend dependencies are ignored.

## Not verified

- **Container build/run:** Docker Desktop was launched, but its Linux engine pipe (`dockerDesktopLinuxEngine`) was unavailable in this session. Compose configuration validation does not establish that the image builds or that the named volume persists across restarts. Run `docker compose up --build` on a machine with Docker Desktop running and confirm `/api/health` plus a restart.
- **Live Sarvam and LLM calls:** no live provider trial was performed. Provider tests use HTTP mocks. A real microphone recording and a real API key are still needed to verify transcription, TTS playback and remote interpretation.
- **Actual Wispr Flow dictation:** the command box accepts normal desktop text insertion. The team must perform genuine Flow dictation and retain build-process evidence; no usage claim is fabricated here.
- **Real-device and noisy-store testing:** browser QA is desktop Chromium against seeded data, not a shop-floor trial.
- **Official Round 2 template and exact problem statement:** not present locally; dashboard access was denied. Template compliance and the exact submission wording remain unverified.
- **Public repo, walkthrough video and dashboard upload:** not published or submitted. The 3-minute video cannot be recorded in this environment. See `docs/submission-checklist.md`.
