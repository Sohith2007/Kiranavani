"""Short, translated response templates.

Every reply is generated on the server so the same wording is used for text,
speech and the confirmation card. Product names and brand names stay in
English, which is how shopkeepers actually speak.
"""

from __future__ import annotations

from ..money import format_inr, qty_label

LANGS = {"hi", "te", "en"}
METHOD = {
    "hi": {"cash": "cash", "upi": "UPI"},
    "te": {"cash": "cash", "upi": "UPI"},
    "en": {"cash": "cash", "upi": "UPI"},
}
JOIN = {"hi": " और ", "te": " మరియు ", "en": ", "}
LAST = {"hi": " और ", "te": " మరియు ", "en": " and "}


def lang_of(language: str | None) -> str:
    return language if language in LANGS else "en"


def method_label(method: str | None, lang: str) -> str:
    return METHOD[lang].get(method or "", method or "")


def join_items(parts: list[str], lang: str) -> str:
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + LAST[lang] + parts[-1]


def item_phrase(name: str, qty_milli: int, unit: str, line_total: int, lang: str) -> str:
    return f"{qty_label(qty_milli, unit)} {name} — {format_inr(line_total)}"


def bill_line(items: list[dict], total: int, lang: str) -> str:
    parts = [
        item_phrase(item["name"], item["qty_milli"], item["unit"], item["line_total_paise"], lang)
        for item in items
    ]
    body = join_items(parts, lang)
    if lang == "hi":
        return f"बिल: {body}। कुल {format_inr(total)}।"
    if lang == "te":
        return f"బిల్లు: {body}. మొత్తం {format_inr(total)}."
    return f"Bill: {body}. Total {format_inr(total)}."


def greeting(lang: str) -> str:
    return {
        "hi": "नमस्ते! बोलिए — बिल, खाता या स्टॉक?",
        "te": "నమస్తే! చెప్పండి — బిల్లు, ఖాతా లేదా స్టాక్?",
        "en": "Namaste! Tell me — bill, khata or stock?",
    }[lang]


def help_text(lang: str) -> str:
    return {
        "hi": "आप कह सकते हैं: ‘रमेश कुमार के बिल में दो किलो चावल’, ‘रमेश का बाकी’, ‘आज की बिक्री’, ‘फॉर्च्यून 1 लीटर कितना बचा’।",
        "te": "మీరు చెప్పవచ్చు: ‘రమేష్ కుమార్ బిల్లులో రెండు కిలో బియ్యం’, ‘రమేష్ బాకీ’, ‘ఈరోజు అమ్మకాలు’, ‘ఫార్చ్యూన్ 1 లీటర్ ఎంత మిగిలింది’.",
        "en": "You can say: ‘add two kilos of rice to Ramesh Kumar's bill’, ‘Ramesh's balance’, ‘today's sales’, ‘how much Fortune 1 litre is left’.",
    }[lang]


def not_understood(lang: str) -> str:
    return {
        "hi": "समझ नहीं आया। दोबारा बोलिए या नीचे लिखिए।",
        "te": "అర్థం కాలేదు. మళ్లీ చెప్పండి లేదా కింద రాయండి.",
        "en": "I didn't catch that. Please say it again or type below.",
    }[lang]


def added(items: list[str], total: int, customer_name: str | None, lang: str) -> str:
    body = join_items(items, lang)
    if lang == "hi":
        prefix = f"{customer_name} के बिल में " if customer_name else "बिल में "
        return f"{prefix}{body} जोड़ दिया। कुल {format_inr(total)}।"
    if lang == "te":
        prefix = f"{customer_name} బిల్లులో " if customer_name else "బిల్లులో "
        return f"{prefix}{body} జోడించాను. మొత్తం {format_inr(total)}."
    prefix = f"Added to {customer_name}'s bill: " if customer_name else "Added: "
    return f"{prefix}{body}. Total {format_inr(total)}."


def updated(item: str, total: int, lang: str) -> str:
    return {
        "hi": f"{item} कर दिया। कुल {format_inr(total)}।",
        "te": f"{item} మార్చాను. మొత్తం {format_inr(total)}.",
        "en": f"Updated {item}. Total {format_inr(total)}.",
    }[lang]


def removed(item: str, total: int, lang: str) -> str:
    return {
        "hi": f"{item} हटा दिया। कुल {format_inr(total)}।",
        "te": f"{item} తీసేశాను. మొత్తం {format_inr(total)}.",
        "en": f"Removed {item}. Total {format_inr(total)}.",
    }[lang]


def empty_bill(lang: str) -> str:
    return {
        "hi": "बिल खाली है। पहले कोई सामान जोड़िए।",
        "te": "బిల్లు ఖాళీగా ఉంది. ముందు ఏదైనా సరుకు జోడించండి.",
        "en": "The bill is empty. Add an item first.",
    }[lang]


def no_draft(lang: str) -> str:
    return {
        "hi": "अभी कोई बिल नहीं है। पहले बिल शुरू करें।",
        "te": "ఇప్పుడు బిల్లు లేదు. ముందు బిల్లు మొదలుపెట్టండి.",
        "en": "There is no open bill. Start one first.",
    }[lang]


def clarify_product(query: str, options: list[str], lang: str) -> str:
    opts = join_items(options, lang)
    return {
        "hi": f"‘{query}’ में कौन सा — {opts}?",
        "te": f"‘{query}’లో ఏది — {opts}?",
        "en": f"Which {query} do you mean — {opts}?",
    }[lang]


def clarify_customer(name: str, options: list[str], lang: str) -> str:
    opts = join_items(options, lang)
    return {
        "hi": f"‘{name}’ नाम के दो ग्राहक हैं — {opts}?",
        "te": f"‘{name}’ పేరుతో ఇద్దరు కస్టమర్లు ఉన్నారు — {opts}?",
        "en": f"There are two customers called {name} — {opts}?",
    }[lang]


def ask_customer(lang: str) -> str:
    return {
        "hi": "यह बिल किसके नाम पर है? ग्राहक का नाम बोलिए।",
        "te": "ఈ బిల్లు ఎవరి పేరుతో? కస్టమర్ పేరు చెప్పండి.",
        "en": "Whose bill is this? Tell me the customer's name.",
    }[lang]


def ask_balance_customer(lang: str) -> str:
    return {
        "hi": "किस ग्राहक का बाकी देखना है? नाम बोलिए।",
        "te": "ఎవరి బాకీ చూడాలి? పేరు చెప్పండి.",
        "en": "Whose balance do you want? Say the customer's name.",
    }[lang]


def ask_payment_customer(lang: str) -> str:
    return {
        "hi": "किस ग्राहक से पैसे मिले? नाम बोलिए।",
        "te": "ఎవరి నుంచి డబ్బు వచ్చింది? పేరు చెప్పండి.",
        "en": "Which customer paid? Say the customer's name.",
    }[lang]


def ask_method(lang: str) -> str:
    return {
        "hi": "पैसे कैसे मिले — cash या UPI?",
        "te": "డబ్బు ఎలా వచ్చింది — cash లేదా UPI?",
        "en": "Was it cash or UPI?",
    }[lang]


def customer_set(name: str, lang: str) -> str:
    return {
        "hi": f"ठीक है, बिल {name} के नाम पर है।",
        "te": f"సరే, బిల్లు {name} పేరుతో ఉంది.",
        "en": f"Okay, the bill is for {name}.",
    }[lang]


def payment_exceeds_bill(total: int, attempted: int, lang: str) -> str:
    return {
        "hi": f"बिल सिर्फ {format_inr(total)} का है। {format_inr(attempted)} नहीं ले सकते। राशि बदलिए।",
        "te": f"బిల్లు {format_inr(total)} మాత్రమే. {format_inr(attempted)} తీసుకోలేము. మొత్తం మార్చండి.",
        "en": f"The bill is only {format_inr(total)}. {format_inr(attempted)} is too much. Correct the amount.",
    }[lang]


def item_not_in_bill(query: str, lang: str) -> str:
    return {
        "hi": f"‘{query}’ बिल में नहीं है।",
        "te": f"‘{query}’ బిల్లులో లేదు.",
        "en": f"‘{query}’ is not on the bill.",
    }[lang]


def no_history(name: str, lang: str) -> str:
    return {
        "hi": f"{name} का अभी कोई लेनदेन नहीं है।",
        "te": f"{name}కి ఇంకా లావాదేవీలు లేవు.",
        "en": f"{name} has no transactions yet.",
    }[lang]


def price(product_name: str, price_paise: int, lang: str) -> str:
    return {
        "hi": f"{product_name} का रेट {format_inr(price_paise)} है।",
        "te": f"{product_name} ధర {format_inr(price_paise)}.",
        "en": f"{product_name} is {format_inr(price_paise)}.",
    }[lang]


def ask_payment(total: int, lang: str) -> str:
    return {
        "hi": f"बिल {format_inr(total)} का है। कितना पैसा मिला और कैसे — cash या UPI?",
        "te": f"బిల్లు {format_inr(total)}. ఎంత డబ్బు వచ్చింది, ఎలా — cash లేదా UPI?",
        "en": f"The bill is {format_inr(total)}. How much was paid, and how — cash or UPI?",
    }[lang]


def sale_proposal(
    items: list[dict], total: int, paid: int, method: str | None, credit: int, lang: str
) -> str:
    body = bill_line(items, total, lang)
    if paid <= 0:
        payment = {
            "hi": "पूरा उधार।",
            "te": "పూర్తి అప్పు.",
            "en": "Full credit.",
        }[lang]
    elif credit <= 0:
        payment = {
            "hi": f"पूरा {format_inr(paid)} {method_label(method, lang)} मिला।",
            "te": f"పూర్తి {format_inr(paid)} {method_label(method, lang)} వచ్చింది.",
            "en": f"Paid in full by {method_label(method, lang)}.",
        }[lang]
    else:
        payment = {
            "hi": f"{format_inr(paid)} {method_label(method, lang)} मिले; बाकी {format_inr(credit)} खाते में।",
            "te": f"{format_inr(paid)} {method_label(method, lang)} వచ్చింది; మిగిలిన {format_inr(credit)} ఖాతాలో.",
            "en": f"Paid {format_inr(paid)} by {method_label(method, lang)}; {format_inr(credit)} goes to khata.",
        }[lang]
    confirm = {"hi": "कन्फर्म करें?", "te": "నిర్ధారించాలా?", "en": "Confirm?"}[lang]
    return f"{body} {payment} {confirm}"


def sale_committed(customer_name: str | None, total: int, credit: int, lang: str) -> str:
    if lang == "hi":
        if credit > 0:
            return f"बिल सेव हो गया। {customer_name} के खाते में {format_inr(credit)} बाकी जोड़ दिया।"
        return f"बिल सेव हो गया। {format_inr(total)} पूरा मिल गया।"
    if lang == "te":
        if credit > 0:
            return f"బిల్లు సేవ్ అయింది. {customer_name} ఖాతాలో {format_inr(credit)} బాకీ చేరింది."
        return f"బిల్లు సేవ్ అయింది. {format_inr(total)} పూర్తిగా వచ్చింది."
    if credit > 0:
        return f"Bill saved. {format_inr(credit)} added to {customer_name}'s khata."
    return f"Bill saved. Paid in full: {format_inr(total)}."


def balance(customer_name: str, amount: int, lang: str) -> str:
    return {
        "hi": f"{customer_name} का बाकी {format_inr(amount)} है।",
        "te": f"{customer_name} బాకీ {format_inr(amount)}.",
        "en": f"{customer_name}'s balance is {format_inr(amount)}.",
    }[lang]


def zero_balance(customer_name: str, lang: str) -> str:
    return {
        "hi": f"{customer_name} का कोई बाकी नहीं है।",
        "te": f"{customer_name} బాకీ లేదు.",
        "en": f"{customer_name} has no outstanding balance.",
    }[lang]


def history(customer_name: str, amount: int, entries: list[str], lang: str) -> str:
    body = join_items(entries, lang)
    return {
        "hi": f"{customer_name} का बाकी {format_inr(amount)}। हाल के लेनदेन: {body}।",
        "te": f"{customer_name} బాకీ {format_inr(amount)}. ఇటీవలి లావాదేవీలు: {body}.",
        "en": f"{customer_name}'s balance is {format_inr(amount)}. Recent entries: {body}.",
    }[lang]


def payment_proposal(customer_name: str, amount: int, method: str | None, balance_after: int, lang: str) -> str:
    method_text = method_label(method, lang)
    return {
        "hi": f"{customer_name} से {format_inr(amount)} {method_text} मिले। बाकी {format_inr(balance_after)} रहेगा। कन्फर्म करें?",
        "te": f"{customer_name} నుంచి {format_inr(amount)} {method_text} వచ్చింది. బాకీ {format_inr(balance_after)} ఉంటుంది. నిర్ధారించాలా?",
        "en": f"Received {format_inr(amount)} from {customer_name} by {method_text}. Balance will be {format_inr(balance_after)}. Confirm?",
    }[lang]


def payment_committed(customer_name: str, amount: int, balance_after: int, lang: str) -> str:
    return {
        "hi": f"{format_inr(amount)} जमा हो गया। {customer_name} का बाकी अब {format_inr(balance_after)} है।",
        "te": f"{format_inr(amount)} జమ అయింది. {customer_name} బాకీ ఇప్పుడు {format_inr(balance_after)}.",
        "en": f"{format_inr(amount)} recorded. {customer_name}'s balance is now {format_inr(balance_after)}.",
    }[lang]


def payment_exceeds(balance_amount: int, attempted: int, lang: str) -> str:
    return {
        "hi": f"बाकी सिर्फ {format_inr(balance_amount)} है। {format_inr(attempted)} जमा नहीं कर सकते। राशि बदलिए।",
        "te": f"బాకీ {format_inr(balance_amount)} మాత్రమే. {format_inr(attempted)} జమ చేయలేము. మొత్తం మార్చండి.",
        "en": f"Only {format_inr(balance_amount)} is outstanding. {format_inr(attempted)} cannot be recorded. Please correct the amount.",
    }[lang]


def payment_needs_amount(customer_name: str, lang: str) -> str:
    return {
        "hi": f"{customer_name} से कितने रुपये मिले?",
        "te": f"{customer_name} నుంచి ఎంత డబ్బు వచ్చింది?",
        "en": f"How much did you receive from {customer_name}?",
    }[lang]


def stock(product_name: str, stock_text: str, is_low: bool, lang: str) -> str:
    suffix = {
        "hi": " यह कम स्टॉक है।",
        "te": " ఇది తక్కువ స్టాక్.",
        "en": " This is low stock.",
    }[lang]
    return {
        "hi": f"{product_name}: {stock_text} बचा है।",
        "te": f"{product_name}: {stock_text} మిగిలింది.",
        "en": f"{product_name}: {stock_text} left.",
    }[lang] + (suffix if is_low else "")


def stock_short(product_name: str, requested: str, available: str, lang: str) -> str:
    return {
        "hi": f"{product_name} में सिर्फ {available} बचा है, {requested} नहीं है। मात्रा बदलिए या स्टॉक अलग से ठीक करें।",
        "te": f"{product_name}లో {available} మాత్రమే ఉంది, {requested} లేదు. పరిమాణం మార్చండి లేదా స్టాక్ విడిగా సరిచేయండి.",
        "en": f"Only {available} of {product_name} is in stock, not {requested}. Revise the quantity or correct stock separately.",
    }[lang]


def low_stock(parts: list[str], lang: str) -> str:
    body = join_items(parts, lang)
    return {
        "hi": f"कम स्टॉक: {body}।",
        "te": f"తక్కువ స్టాక్: {body}.",
        "en": f"Low stock: {body}.",
    }[lang]


def no_low_stock(lang: str) -> str:
    return {
        "hi": "अभी कोई सामान कम स्टॉक में नहीं है।",
        "te": "ఇప్పుడు తక్కువ స్టాక్‌లో ఏమీ లేదు.",
        "en": "Nothing is low on stock right now.",
    }[lang]


def today_summary(sales: int, count: int, collections: int, outstanding: int, lang: str) -> str:
    return {
        "hi": f"आज की बिक्री {format_inr(sales)} ({count} बिल), वसूली {format_inr(collections)}, कुल बाकी {format_inr(outstanding)}।",
        "te": f"ఈరోజు అమ్మకాలు {format_inr(sales)} ({count} బిల్లులు), వసూళ్లు {format_inr(collections)}, మొత్తం బాకీ {format_inr(outstanding)}.",
        "en": f"Today's sales {format_inr(sales)} ({count} bills), collections {format_inr(collections)}, outstanding credit {format_inr(outstanding)}.",
    }[lang]


def proposal_price(product_name: str, old_price: int, new_price: int, lang: str) -> str:
    return {
        "hi": f"{product_name} का रेट {format_inr(old_price)} से {format_inr(new_price)} करें? कन्फर्म करें।",
        "te": f"{product_name} ధర {format_inr(old_price)} నుంచి {format_inr(new_price)}కి మార్చాలా? నిర్ధారించండి.",
        "en": f"Change {product_name} price from {format_inr(old_price)} to {format_inr(new_price)}? Confirm.",
    }[lang]


def price_committed(product_name: str, new_price: int, lang: str) -> str:
    return {
        "hi": f"{product_name} का नया रेट {format_inr(new_price)} सेव हो गया।",
        "te": f"{product_name} కొత్త ధర {format_inr(new_price)} సేవ్ అయింది.",
        "en": f"{product_name} price updated to {format_inr(new_price)}.",
    }[lang]


def proposal_stock(product_name: str, added_text: str, new_stock: str, kind: str, lang: str) -> str:
    if kind == "stock_adjust":
        return {
            "hi": f"{product_name} का स्टॉक {new_stock} सेट करें? कन्फर्म करें।",
            "te": f"{product_name} స్టాక్ {new_stock} సెట్ చేయాలా? నిర్ధారించండి.",
            "en": f"Set {product_name} stock to {new_stock}? Confirm.",
        }[lang]
    return {
        "hi": f"{product_name} में {added_text} स्टॉक जोड़ें? नया स्टॉक {new_stock} होगा। कन्फर्म करें।",
        "te": f"{product_name} స్టాక్‌లో {added_text} జోడించాలా? కొత్త స్టాక్ {new_stock}. నిర్ధారించండి.",
        "en": f"Add {added_text} to {product_name}? New stock will be {new_stock}. Confirm.",
    }[lang]


def stock_committed(product_name: str, new_stock: str, lang: str) -> str:
    return {
        "hi": f"{product_name} का स्टॉक अब {new_stock} है।",
        "te": f"{product_name} స్టాక్ ఇప్పుడు {new_stock}.",
        "en": f"{product_name} stock is now {new_stock}.",
    }[lang]


def cancelled(lang: str) -> str:
    return {
        "hi": "कन्फर्मेशन रद्द। बिल अभी खुला है।",
        "te": "నిర్ధారణ రద్దు అయింది. బిల్లు ఇంకా తెరిచే ఉంది.",
        "en": "Confirmation cancelled. The bill is still open.",
    }[lang]


def draft_cancelled(lang: str) -> str:
    return {
        "hi": "बिल रद्द कर दिया। कोई बिक्री सेव नहीं हुई।",
        "te": "బిల్లు రద్దు చేశాను. ఏ అమ్మకం సేవ్ కాలేదు.",
        "en": "Draft cancelled. Nothing was saved.",
    }[lang]


def no_pending(lang: str) -> str:
    return {
        "hi": "अभी कोई कन्फर्मेशन बाकी नहीं है।",
        "te": "ఇప్పుడు నిర్ధారణ పెండింగ్‌లో లేదు.",
        "en": "There is no confirmation pending.",
    }[lang]


def nothing_to_cancel(lang: str) -> str:
    return {
        "hi": "रद्द करने के लिए कुछ नहीं है।",
        "te": "రద్దు చేయడానికి ఏమీ లేదు.",
        "en": "There is nothing to cancel.",
    }[lang]


def ask_product(lang: str) -> str:
    return {
        "hi": "कौन सा सामान? नाम बोलिए।",
        "te": "ఏ సరుకు? పేరు చెప్పండి.",
        "en": "Which product? Say the name.",
    }[lang]


def ask_quantity(product_name: str, lang: str) -> str:
    return {
        "hi": f"{product_name} की कितनी मात्रा?",
        "te": f"{product_name} ఎంత పరిమాణం?",
        "en": f"How much {product_name}?",
    }[lang]


def ask_price(lang: str) -> str:
    return {
        "hi": "नया रेट कितना है?",
        "te": "కొత్త ధర ఎంత?",
        "en": "What is the new price?",
    }[lang]


def item_not_found(query: str, lang: str) -> str:
    return {
        "hi": f"‘{query}’ कैटलॉग में नहीं मिला। दूसरा नाम बोलिए।",
        "te": f"‘{query}’ కేటలాగ్‌లో లేదు. వేరే పేరు చెప్పండి.",
        "en": f"I couldn't find ‘{query}’ in the catalogue. Try another name.",
    }[lang]


def customer_not_found(query: str, lang: str) -> str:
    return {
        "hi": f"‘{query}’ नाम का ग्राहक नहीं मिला। नाम दोबारा बोलिए।",
        "te": f"‘{query}’ పేరుతో కస్టమర్ లేరు. పేరు మళ్లీ చెప్పండి.",
        "en": f"I couldn't find a customer called ‘{query}’. Say the name again.",
    }[lang]


def unit_mismatch(product_name: str, lang: str) -> str:
    return {
        "hi": f"{product_name} इस पैक में नहीं मिलता। पैक का साइज़ बोलिए।",
        "te": f"{product_name} ఈ ప్యాక్‌లో లేదు. ప్యాక్ సైజ్ చెప్పండి.",
        "en": f"{product_name} is not sold in that pack size. Say the pack size.",
    }[lang]


def price_missing(lang: str) -> str:
    return {
        "hi": "नया रेट समझ नहीं आया। जैसे ‘चावल का रेट 65 रुपये करो’।",
        "te": "కొత్త ధర అర్థం కాలేదు. ఉదా: ‘బియ్యం ధర 65 రూపాయలు చేయి’.",
        "en": "I didn't get the new price. For example: ‘set rice price to 65 rupees’.",
    }[lang]


def quantity_missing(lang: str) -> str:
    return {
        "hi": "मात्रा समझ नहीं आई। जैसे ‘दो किलो’ या ‘एक पैकेट’।",
        "te": "పరిమాణం అర్థం కాలేదు. ఉదా: ‘రెండు కిలో’ లేదా ‘ఒక ప్యాకెట్’.",
        "en": "I didn't get the quantity. For example: ‘two kilos’ or ‘one packet’.",
    }[lang]


def commit_failed(lang: str) -> str:
    return {
        "hi": "सेव नहीं हो पाया। कुछ नहीं बदला। दोबारा कोशिश करें।",
        "te": "సేవ్ కాలేదు. ఏమీ మారలేదు. మళ్లీ ప్రయత్నించండి.",
        "en": "Could not save. Nothing was changed. Please try again.",
    }[lang]


def speech_unavailable(lang: str) -> str:
    return {
        "hi": "आवाज़ सेवा उपलब्ध नहीं है। नीचे लिखकर बोलिए।",
        "te": "వాయిస్ సేవ అందుబాటులో లేదు. కింద రాయండి.",
        "en": "Speech service is not available. Please type instead.",
    }[lang]
