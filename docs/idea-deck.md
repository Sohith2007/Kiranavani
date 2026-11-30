# KiranaVani pitch deck

The submission deck is [KiranaVani-pitch-deck.pdf](KiranaVani-pitch-deck.pdf) — eight 16:9 slides. It is generated from [deck.html](deck.html) by [../scripts/build_deck.py](../scripts/build_deck.py). The source screenshots are in [assets](assets).

This outline is the reviewable script. It deliberately separates what the prototype demonstrates from market and field claims that have not been validated.

## 1. Title — Your shop, in your words

KiranaVani is a single-shop prototype for voice-first billing, khata and inventory. A shopkeeper speaks or dictates in Hindi, Telugu or English, reviews the structured draft, and confirms before anything is saved. The sample receipt is the seeded ₹152 cash sale: 2 kg Sona Masoori rice at ₹62/kg plus one Amul Taaza Milk at ₹28.

## 2. Problem — the counter stops when the typing starts

Three friction points:

- Khata and collections live across a notebook, a phone and memory.
- Product names, packs and half-kilo quantities are messy.
- Typing line items and part-payments interrupts the sale and invites arithmetic mistakes.

The quote is illustrative. This is a hypothesis from the brief; interviews and observed counter sessions are planned, not claimed.

## 3. Solution — speak naturally, keep the ledger exact

1. Say or dictate the sale, using Wispr Flow in the command box, typed text, or the optional Sarvam microphone.
2. Review a structured draft. The interpreter extracts intent and entities; product aliases, packs and ambiguous names are resolved before a proposal appears.
3. Confirm once. Stock, sale and khata move together; the proposal version is rechecked and a repeated confirmation cannot bill twice.

The boundary is the point: the model interprets, the backend calculates. Prices, arithmetic, stock and balances never depend on generated text.

## 4. Product — one counter, four surfaces

- **Sell:** voice/text commands, quick-add, customer selection, cash/UPI/credit, review, receipt.
- **Khata:** customer balances, ledger history, auditable collections.
- **Inventory:** products, aliases, packs, prices, stock receipts, counted stock, movements.
- **Today:** sales, collections, credit given, seven-day history, low-stock alerts, CSV export.

## 5. Working proof — a ledger, not a mock

- 45/45 fixed multilingual scenarios passed; 15 each in Hindi, Telugu and English.
- 100% intent and entity accuracy per language against the deterministic interpreter.
- 34 backend tests and 4 UI workflow tests passing.
- The ₹152 bill is calculated from integer paise, and stock moves only on confirmation.

This is fixed-text acceptance, not noisy-store speech accuracy. The live Sarvam and LLM adapters are optional and tested with mocks.

## 6. Architecture — the model proposes, the backend disposes

Voice/Flow/Text → interpreter (local rules plus optional LLM) → versioned proposal → explicit confirmation → SQLite ledger in one transaction.

Guarantees: integer paise, integer milli-units, half-up line rounding, preserved historical prices, stock revalidation at confirmation, stale-version rejection, idempotent confirms. The commit boundary is `BEGIN → revalidate version and stock → write sale/items/stock/khata → COMMIT`; any failure rolls back.

## 7. Market and go-to-market — start with one neighbourhood

The initial cohort is an explicitly assumed 100 reachable shops. At a hypothetical ₹300 per shop per month, full adoption would be ₹30,000 monthly revenue before costs. These are planning assumptions, not estimates of India's market.

Proposed two-week assisted pilot: interview 10 shopkeepers, recruit 3 consenting shops, load their catalogue and aliases, then measure billing time, correction rate, ledger reconciliation and weekly retention. No market size, willingness to pay, traction or field accuracy is claimed.

## 8. Close — the next bill is spoken

Next work: noisy-store accuracy, authentication/backup/operations, and discovery for tax, returns and multi-shop. The prototype runs with `docker compose up` at `localhost:8080` on seeded data with no API keys.

## Claims checklist

- Say “prototype”, not “product in market”.
- Say “fixed text scenarios”, not “speech accuracy”.
- Say “hypothetical price” and “assumed cohort” for the market slide.
- Say “not a payment transfer” for khata collections.
- Do not claim live Sarvam, LLM or Wispr Flow verification without performing it.
