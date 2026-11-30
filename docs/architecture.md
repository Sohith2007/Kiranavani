# Architecture

The React/Vite frontend calls same-origin `/api` endpoints. FastAPI owns input validation, pricing, arithmetic, stock checks and transactions. SQLAlchemy stores records in SQLite, and Alembic applies schema changes.

## Command flow

1. Text arrives from keyboard input, Wispr Flow dictation or Sarvam transcription.
2. The optional OpenAI-compatible adapter extracts intent/entities. The built-in interpreter is the default and provider-failure fallback.
3. Product/customer matching resolves aliases and asks for clarification when needed.
4. The conversation service edits a draft or prepares a proposal.
5. The shopkeeper reviews and explicitly confirms.
6. The proposal service checks version, idempotency key, stock and balance, then commits related records in a transaction.

Manual stock/catalog edits use explicit form saves. Manual khata collections create and confirm an auditable payment proposal. Nothing in the UI initiates a real payment.

## Data

The database contains shop, products and aliases, customers and aliases, conversations, draft bills/items, proposals, confirmations, sales/items, payments and stock movements. Money is integer paise; quantities are integer milli-units. Confirmed sales reduce stock and add unpaid amounts to khata. A khata collection reduces a balance without moving stock.

## Deployment

A multi-stage Docker build compiles the frontend. FastAPI serves `frontend/dist` and the API in one container. A named volume stores SQLite data. Initial startup applies migrations and optional sample data. The default host bind is loopback because the prototype has no login or shop-level authorization.

## Tests and limits

Backend tests cover billing, cancellations, stale proposals, duplicate confirmation, overselling, exact money, multilingual extraction, catalogue quick-add and zero counted stock. Frontend tests cover rupee/quantity conversion. Speech/LLM mock tests exercise contracts and failure handling where present; live providers require credentials and a real audio trial. Fixed sample accuracy is distinct from noisy shop-floor recognition accuracy.
