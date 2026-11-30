# Demo walkthrough

Use a fresh demo database for a recording. Keep the demonstration distinct from real customer records. Enable Wispr Flow on your own machine and use its shortcut in the Sell command box. The submission deck is [KiranaVani-pitch-deck.pdf](KiranaVani-pitch-deck.pdf); the exact seeded commands are in [../samples/demo_commands.md](../samples/demo_commands.md).

The seeded rice is ₹62/kg and the milk is ₹28, so the sample bill is ₹152. If you change a price during the demo, use the new total consistently.

## Suggested 3-minute recording

1. Show the app starting with `docker compose up`. Open the local URL and briefly show the seeded inventory and language selector.
2. In Sell, dictate: “Add two kilos of Sona Masoori rice and one Amul milk to Ramesh Kumar's bill”. Review the inserted text, then Send. The seeded total is INR 152.
3. Dictate “Full cash received”. Explain that stock has not yet changed. Click Confirm & save, show the saved bill and printed receipt preview.
4. Start a new bill. Dictate the same items for Ramesh Yadav, then “Full credit”. Confirm. Open Khata and show the increased balance.
5. Record a cash collection of INR 50 in Khata. Show the updated balance and ledger. This is bookkeeping, not a payment transfer.
6. Open Inventory. Show a stock receipt or counted-stock update and movement history. Open Today and show sales/collections and CSV export.
7. Switch to Hindi or Telugu and dictate one sample. State whether the demo uses desktop Flow, direct Sarvam recording or typed samples.

Record the actual prototype and your real Flow use. Do not describe a typed or generated demonstration as voice-authored. The public YouTube link is a required submission artifact and must be provided by the team.

## Honest closing

Describe this as a single-shop prototype with a working local command interpreter. State that external speech and model services need credentials and that noisy-store accuracy, pricing and pilot adoption remain validation work.
