# Sample commands

These are seeded demo interactions for the local prototype. The interpreter is deterministic, so the same text should produce the same draft or proposal. Every voice-requested change still needs an explicit **Confirm** in the UI.

The seed shop is **Sharma Kirana Store** with 20 products and 5 fictional customers. Opening balances: Ramesh Kumar ₹450, Imran Sheikh ₹1,200, everyone else ₹0.

## The ₹152 sale

Use this in the 3-minute recording. The seeded price is ₹62/kg for loose Sona Masoori rice and ₹28 for Amul Taaza Milk 500 ml.

| Language | Say or type | Expected draft |
| --- | --- | --- |
| English | Add two kilos of Sona Masoori rice and one Amul milk to Ramesh Kumar's bill | 2 kg rice ₹124 + 1 milk ₹28 = ₹152; customer Ramesh Kumar |
| Hindi | रमेश कुमार के बिल में दो किलो सोना मसूरी चावल और एक अमूल दूध | Same draft; reply in Hindi |
| Telugu | రమేష్ కుమార్ బిల్లులో రెండు కిలో సోనా మసూరి బియ్యం మరియు ఒక అమూల్ పాలు | Same draft; reply in Telugu |

Then:

| Language | Say or type | Expected result |
| --- | --- | --- |
| English | Full cash received | Proposal: paid in full by cash. Confirm to save. |
| Hindi | पूरा cash मिला | Same proposal in Hindi. |
| Telugu | పూర్తి cash వచ్చింది | Same proposal in Telugu. |

After confirmation, stock falls by 2 kg rice and 1 milk. The receipt shows bill #1 and ₹152 paid.

## Khata sale and collection

| Language | Say or type | Expected result |
| --- | --- | --- |
| English | Add two kilos of Sona Masoori rice and one Amul milk to Ramesh Yadav's bill | Draft for Ramesh Yadav, ₹152 |
| English | Full credit | Proposal: ₹152 added to Ramesh Yadav's khata |
| English | Received fifty rupees cash from Ramesh Yadav | Payment proposal: ₹50; confirm to reduce the balance to ₹102 |
| Hindi | रमेश यादव से पचास रुपये cash मिले | Same payment proposal in Hindi |
| Telugu | రమేష్ యాదవ్ నుంచి యాభై రూపాయలు cash వచ్చాయి | Same payment proposal in Telugu |

Direct **Record payment** on the Khata screen creates and confirms an auditable payment proposal in one step. That is bookkeeping, not a real money transfer.

## Queries

| Language | Say or type | Expected result |
| --- | --- | --- |
| English | What is Ramesh Kumar's balance | ₹450 opening balance |
| Hindi | रमेश कुमार का बाकी कितना है | Same balance in Hindi |
| Telugu | రమేష్ కుమార్ బాకీ ఎంత | Same balance in Telugu |
| English | How much Fortune 1 litre is left | Seeded stock: 24 packets |
| English | Which items are low stock | Products at or below their alert level |
| English | Tell me today's sales | Sales, collections and bill count for the IST business day |

## Price and stock changes

These are proposals too; confirm before they change the catalogue.

| Language | Say or type | Expected result |
| --- | --- | --- |
| English | Set Sona Masoori rice price to 65 rupees | Price change ₹62 → ₹65 |
| Hindi | सोना मसूरी चावल का रेट 65 रुपये करो | Same proposal in Hindi |
| Telugu | సోనా మసూరి బియ్యం ధర 65 రూపాయలు చేయి | Same proposal in Telugu |
| English | Ten kilos of Sona Masoori rice stock arrived | Stock receipt +10 kg; new stock 130 kg |
| English | Set Sona Masoori rice stock to five kilos | Counted stock set to 5 kg |
| Hindi | सोना मसूरी चावल का स्टॉक पांच किलो सेट करो | Same counted-stock proposal in Hindi |
| Telugu | సోనా మసూరి బియ్యం స్టాక్ ఐదు కిలోలకు సెట్ చేయి | Same counted-stock proposal in Telugu |

## Notes

- Commands are interpreted as text. With `SARVAM_API_KEY`, the microphone path sends audio to Sarvam and feeds the transcript into the same pipeline. Without a key, use Wispr Flow or type.
- Amounts are integer paise and quantities are integer milli-units. A line total is rounded half-up to the nearest paise.
- The interpreter accepts natural variants and aliases, but this is not a claim of noisy-store speech accuracy. The fixed 45-scenario acceptance report is in `samples/acceptance_report.json`.
- If a product or customer is ambiguous, the app asks a clarification question instead of guessing. The two seeded customers named Ramesh are intentional: use “Ramesh Kumar” or “Ramesh Yadav”.
