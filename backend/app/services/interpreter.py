"""Deterministic multilingual command interpretation.

This module extracts intent and entities only. It never prices, discounts,
checks stock or writes to the database. The LLM adapter returns the same
Command shape, so the rest of the backend has one contract regardless of
provider. With no LLM configured this engine handles every turn locally.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from ..money import MoneyError, rupees_to_paise
from ..text import normalize, tokens
from .matching import CustomerRef, ProductRef, customer_mentions, product_mentions

Intent = Literal[
    "add_items",
    "update_quantity",
    "remove_item",
    "set_customer",
    "set_payment",
    "checkout",
    "confirm",
    "cancel",
    "cancel_draft",
    "query_balance",
    "query_stock",
    "query_today",
    "query_low_stock",
    "query_history",
    "query_price",
    "record_payment",
    "change_price",
    "receive_stock",
    "adjust_stock",
    "help",
    "unknown",
]


class ItemCommand(BaseModel):
    product_query: str = ""
    quantity: Decimal | None = None
    unit: str | None = None
    raw: str | None = None


class PaymentCommand(BaseModel):
    amount_paise: int | None = None
    method: Literal["cash", "upi"] | None = None
    full_credit: bool = False
    full_payment: bool = False


class Command(BaseModel):
    intent: Intent
    language: str | None = None
    customer_query: str | None = None
    items: list[ItemCommand] = Field(default_factory=list)
    payment: PaymentCommand | None = None
    product_query: str | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    price_paise: int | None = None
    amount_paise: int | None = None
    method: Literal["cash", "upi"] | None = None
    confidence: float = 0.0
    source: str = "rules"
    raw_text: str = ""
    notes: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Lexicons
# ---------------------------------------------------------------------------

NUMBERS: dict[str, Decimal] = {
    # English
    "zero": Decimal(0), "one": Decimal(1), "two": Decimal(2), "three": Decimal(3),
    "four": Decimal(4), "five": Decimal(5), "six": Decimal(6), "seven": Decimal(7),
    "eight": Decimal(8), "nine": Decimal(9), "ten": Decimal(10), "eleven": Decimal(11),
    "twelve": Decimal(12), "thirteen": Decimal(13), "fourteen": Decimal(14),
    "fifteen": Decimal(15), "sixteen": Decimal(16), "seventeen": Decimal(17),
    "eighteen": Decimal(18), "nineteen": Decimal(19), "twenty": Decimal(20),
    "thirty": Decimal(30), "forty": Decimal(40), "fifty": Decimal(50),
    "sixty": Decimal(60), "seventy": Decimal(70), "eighty": Decimal(80),
    "ninety": Decimal(90), "hundred": Decimal(100), "thousand": Decimal(1000),
    "half": Decimal("0.5"), "quarter": Decimal("0.25"),
    # Hindi (Latin)
    "ek": Decimal(1), "aik": Decimal(1), "do": Decimal(2), "teen": Decimal(3),
    "tin": Decimal(3), "char": Decimal(4), "chaar": Decimal(4), "panch": Decimal(5),
    "paanch": Decimal(5), "chhe": Decimal(6), "che": Decimal(6), "chah": Decimal(6),
    "chhah": Decimal(6), "saat": Decimal(7), "sat": Decimal(7), "aath": Decimal(8),
    "ath": Decimal(8), "nau": Decimal(9), "no": Decimal(9), "das": Decimal(10),
    "dus": Decimal(10), "gyarah": Decimal(11), "gyara": Decimal(11), "barah": Decimal(12),
    "bara": Decimal(12), "terah": Decimal(13), "chaudah": Decimal(14),
    "pandrah": Decimal(15), "pandra": Decimal(15), "solah": Decimal(16),
    "satrah": Decimal(17), "atharah": Decimal(18), "unnis": Decimal(19),
    "bees": Decimal(20), "bis": Decimal(20), "pachees": Decimal(25),
    "pachchis": Decimal(25), "tees": Decimal(30), "tis": Decimal(30),
    "chalees": Decimal(40), "pachas": Decimal(50), "pachaas": Decimal(50),
    "saath": Decimal(60), "sattar": Decimal(70), "assi": Decimal(80),
    "nabbe": Decimal(90), "sau": Decimal(100), "hazaar": Decimal(1000),
    "hazar": Decimal(1000), "lakh": Decimal(100000),
    "dedh": Decimal("1.5"), "dhai": Decimal("2.5"), "aadha": Decimal("0.5"),
    "adha": Decimal("0.5"), "sava": Decimal("1.25"), "paav": Decimal("0.25"),
    # Telugu (Latin)
    "okati": Decimal(1), "oka": Decimal(1), "ok": Decimal(1), "rendu": Decimal(2),
    "rend": Decimal(2), "moodu": Decimal(3), "mudu": Decimal(3), "nalugu": Decimal(4),
    "nalgu": Decimal(4), "naalugu": Decimal(4), "aidu": Decimal(5), "aaidu": Decimal(5),
    "aaru": Decimal(6), "aru": Decimal(6), "edu": Decimal(7), "yedu": Decimal(7),
    "enimidi": Decimal(8), "enimi": Decimal(8), "tommidi": Decimal(9),
    "tommadhi": Decimal(9), "padi": Decimal(10), "padhi": Decimal(10),
    "padihenu": Decimal(15), "iravai": Decimal(20), "muppai": Decimal(30),
    "nalabhai": Decimal(40), "nalabai": Decimal(40), "yabhai": Decimal(50),
    "yaabhai": Decimal(50), "vandha": Decimal(100), "vanda": Decimal(100),
    "veyyi": Decimal(1000), "vei": Decimal(1000), "laksha": Decimal(100000),
    "ardha": Decimal("0.5"), "sagham": Decimal("0.5"),
    # Hindi (Devanagari)
    "एक": Decimal(1), "दो": Decimal(2), "तीन": Decimal(3), "चार": Decimal(4),
    "पांच": Decimal(5), "पाँच": Decimal(5), "छह": Decimal(6), "छः": Decimal(6),
    "सात": Decimal(7), "आठ": Decimal(8), "नौ": Decimal(9), "दस": Decimal(10),
    "ग्यारह": Decimal(11), "बारह": Decimal(12), "तेरह": Decimal(13),
    "चौदह": Decimal(14), "पंद्रह": Decimal(15), "सोलह": Decimal(16),
    "सत्रह": Decimal(17), "अठारह": Decimal(18), "उन्नीस": Decimal(19),
    "बीस": Decimal(20), "पच्चीस": Decimal(25), "तीस": Decimal(30),
    "चालीस": Decimal(40), "पचास": Decimal(50), "साठ": Decimal(60),
    "सत्तर": Decimal(70), "अस्सी": Decimal(80), "नब्बे": Decimal(90),
    "सौ": Decimal(100), "हज़ार": Decimal(1000), "हजार": Decimal(1000),
    "लाख": Decimal(100000), "डेढ़": Decimal("1.5"), "ढाई": Decimal("2.5"),
    "आधा": Decimal("0.5"), "सवा": Decimal("1.25"), "पाव": Decimal("0.25"),
    # Telugu (script)
    "ఒకటి": Decimal(1), "ఒక": Decimal(1), "రెండు": Decimal(2), "మూడు": Decimal(3),
    "నాలుగు": Decimal(4), "ఐదు": Decimal(5), "ఆరు": Decimal(6), "ఏడు": Decimal(7),
    "ఎనిమిది": Decimal(8), "తొమ్మిది": Decimal(9), "పది": Decimal(10),
    "పదిహేను": Decimal(15), "ఇరవై": Decimal(20), "ముప్పై": Decimal(30),
    "నలభై": Decimal(40), "యాభై": Decimal(50), "వంద": Decimal(100),
    "వందలు": Decimal(100), "వందల": Decimal(100),
    "వేయి": Decimal(1000), "వేలు": Decimal(1000), "వేల": Decimal(1000),
    "లక్ష": Decimal(100000), "లక్షలు": Decimal(100000), "లక్షల": Decimal(100000),
    "సగం": Decimal("0.5"),
}

MULTIPLIERS = {Decimal(100), Decimal(1000), Decimal(100000)}

UNITS: dict[str, tuple[str, str]] = {}
for surface in (
    "kg", "kilo", "kilos", "kilogram", "kilograms", "केजी", "किलो", "किलोग्राम",
    "కిలో", "కిలోలు", "కిలోల", "కిలోలకు", "కిలోలలో", "కిలోగ్రాము",
    "కేజీ", "కేజీలు", "కేజీల", "కేజీలకు",
):
    UNITS[surface] = ("kg", "kg")
for surface in (
    "g", "gm", "gms", "gram", "grams", "ग्राम", "గ్రాము", "గ్రాములు",
    "గ్రాముల", "గ్రాములకు",
):
    UNITS[surface] = ("g", "kg")
for surface in (
    "litre", "liter", "litres", "liters", "ltr", "lt", "l", "लीटर",
    "లీటర్", "లీటర్లు", "లీటర్ల", "లీటర్లకు", "లీటర్లలో",
):
    UNITS[surface] = ("litre", "litre")
for surface in (
    "ml", "millilitre", "milliliter", "millilitres", "milliliters",
    "मिलीलीटर", "మిల్లీలీటర్", "మిల్లీలీటర్లు", "మిల్లీలీటర్ల",
):
    UNITS[surface] = ("ml", "litre")
for surface in (
    "packet", "packets", "pack", "packs", "pkt", "pkts", "पैकेट", "पैकेट्स",
    "ప్యాకెట్", "ప్యాకెట్లు", "ప్యాకెట్ల", "ప్యాకెట్లకు", "పాకెట్",
):
    UNITS[surface] = ("packet", "count")
for surface in (
    "piece", "pieces", "pcs", "pc", "नग", "पीस", "పీస్", "పీసులు", "పీసుల",
):
    UNITS[surface] = ("piece", "count")
for surface in ("dozen", "darjan", "dazan", "दर्जन", "डजन", "డజన్"):
    UNITS[surface] = ("dozen", "count")

CASH_WORDS = {
    "cash", "nakad", "nagad", "कैश", "नकद", "నగదు", "క్యాష్", "నకదు",
}
UPI_WORDS = {
    "upi", "gpay", "google pay", "phonepe", "phone pe", "paytm", "online",
    "यूपीआई", "जीपे", "फोनपे", "యూపీఐ", "జీపే", "ఫోన్‌పే", "ఆన్‌లైన్",
}
CREDIT_WORDS = {
    "udhaar", "udhar", "udhari", "credit", "khata", "bakaya", "baaki", "baki",
    "उधार", "उधारी", "खाता", "बाकी", "बकाया", "అప్పు", "ఖాతా", "బాకీ",
}

CONFIRM_WORDS = {
    "confirm", "confirmed", "yes", "yeah", "yep", "ok", "okay", "save", "save it",
    "done", "correct", "sahi", "sahi hai", "theek", "theek hai", "thik", "thik hai",
    "haan", "han", "ha", "haa", "bilkul",
    "हाँ", "हां", "ठीक", "ठीक है", "सही", "सही है", "बिल्कुल", "कन्फर्म", "सेव",
    "avunu", "sare", "sari", "sarey", "confirm chey", "save chey",
    "అవును", "సరే", "సరి", "కన్ఫర్మ్", "సేవ్",
}

CANCEL_WORDS = {
    "cancel", "cancelled", "radd", "radd karo", "band karo", "rehne do", "rahne do",
    "no", "nahi", "nahin", "na", "mat karo",
    "रद्द", "रद्द करो", "कैंसिल", "बंद करो", "नहीं", "ना", "मत करो",
    "vaddu", "raddu", "cancel chey", "వద్దు", "రద్దు", "క్యాన్సిల్", "కాదు",
}

CANCEL_DRAFT_WORDS = {
    "bill cancel", "cancel bill", "draft cancel", "cancel draft", "bill radd",
    "bill hatao", "बिल रद्द", "बिल कैंसिल", "बिल हटाओ", "బిల్లు రద్దు", "బిల్ క్యాన్సిల్",
    "poora bill cancel",
}

ADD_WORDS = {
    "add", "add karo", "add kar", "daalo", "dal do", "daal do", "lagao", "laga do",
    "jodo", "jod do", "kharido", "chahiye", "de do", "dedo", "bill mein",
    "जोड़ो", "जोड़ दो", "डालो", "डाल दो", "लगाओ", "लगा दो", "चाहिए", "बिल में",
    "jodincu", "jodandi", "cheyandi", "పెట్టు", "పెట్టండి", "జోడించు", "జోడించండి",
    "కావాలి", "ఇవ్వు", "ఇవ్వండి", "బిల్లులో",
}

REMOVE_WORDS = {
    "remove", "remove it", "hatao", "hata do", "nikalo", "nikaal do", "delete",
    "हटाओ", "हटा दो", "निकालो", "निकाल दो", "मिटाओ",
    "teeseyi", "theeseyi", "తీసేయి", "తీసేయండి", "తొలగించు", "తొలగించండి",
}

UPDATE_WORDS = {
    "change", "update", "badlo", "badal do", "kar do", "karo", "make it", "set",
    "बदलो", "बदल दो", "कर दो", "करो", "सेट",
    "marchu", "marchandi", "మార్చు", "మార్చండి", "చేయి", "చేయండి",
}

CHECKOUT_WORDS = {
    "checkout", "check out", "bill banao", "bill bana do", "bill bana", "bill ready",
    "bill do", "total batao", "total bata do", "kitna hua", "kitna hai", "bill karo",
    "payment karo", "make the bill", "finish bill", "ready to pay",
    "बिल बनाओ", "बिल बना दो", "बिल बना", "कुल कितना",
    "कितना हुआ", "बिल दो", "बिल करो", "भुगतान",
    "bill chey", "bill cheyandi", "billu chey", "mottam cheppu",
    "బిల్లు చేయి", "బిల్లు చేయండి", "బిల్ చేయి", "మొత్తం చెప్పు", "ఎంత అయింది",
}

BALANCE_WORDS = {
    "balance", "outstanding", "kitna baki", "kitna bakaya", "baki", "bakaya",
    "khata", "how much does", "owe",
    "बैलेंस", "बाकी", "कितना बाकी", "बकाया", "खाता",
    "balance entha", "baki", "బ్యాలెన్స్", "బాకీ", "ఎంత బాకీ", "ఖాతా",
}

HISTORY_WORDS = {
    "history", "ledger", "transactions", "purani", "purana", "statement", "hisab",
    "हिसाब", "इतिहास", "लेनदेन", "पुराना", "खाता विवरण",
    "charitra", "ledger", "history cheppu", "హిసాబ్", "చరిత్ర", "లెడ్జర్", "పాత",
}

LOW_STOCK_WORDS = {
    "low stock", "kam stock", "stock kam", "khatam", "khatm", "reorder", "finish",
    "कम स्टॉक", "स्टॉक कम", "खत्म", "ख़त्म", "कम हो गया",
    "takkuva stock", "stock takkuva", "అయిపోయింది", "తక్కువ స్టాక్", "స్టాక్ తక్కువ",
}

STOCK_WORDS = {
    "stock", "kitne bache", "kitna bacha", "kitne bache hain", "bacha", "bache",
    "left", "available", "how many", "kitna hai", "kitne hain",
    "स्टॉक", "बचे", "बचा", "कितने बचे", "कितना बचा", "उपलब्ध",
    "stock entha", "migilindi", "స్టాక్", "మిగిలింది", "ఎంత మిగిలింది", "ఎంత ఉంది",
}

TODAY_WORDS = {
    "today", "aaj", "aaj ki", "sales", "sale", "collection", "collections",
    "dina", "आज", "बिक्री", "वसूली", "आज की बिक्री", "कलेक्शन",
    "eeroju", "ammakalu", "vasoolu", "ఈరోజు", "అమ్మకాలు", "వసూళ్లు", "కలెక్షన్",
}

PRICE_WORDS = {
    "price", "rate", "daam", "dam", "kimat", "keemat", "mrp", "bhav",
    "कीमत", "रेट", "दाम", "भाव", "मूल्य",
    "dhara", "rate", "ధర", "రేటు", "ధర ఎంత",
}

RECEIVE_WORDS = {
    "aaya", "aa gaya", "aayi", "mil gaya", "received", "receipt", "stock in",
    "arrived", "stock arrived", "came in", "new stock",
    "maal aaya", "stock aaya", "add stock", "stock add", "stock mein daalo",
    "आया", "आ गया", "माल आया", "स्टॉक आया", "स्टॉक में डालो", "रसीद", "नया स्टॉक",
    "vachindi", "vacchindi", "stock vachindi", "సరుకు వచ్చింది", "స్టాక్ వచ్చింది",
    "వచ్చింది", "వచ్చాయి", "కొత్త స్టాక్", "అందింది",
}

ADJUST_WORDS = {
    "adjust", "set", "set stock", "stock set", "stock adjust", "stock kar do",
    "सेट", "सेट करो", "सेट कर दो", "स्टॉक सेट", "स्टॉक एडजस्ट", "स्टॉक कर दो",
    "stock set chey", "సెట్", "సెట్ చేయి", "స్టాక్ సెట్", "స్టాక్ అడ్జస్ట్",
}

PAYMENT_RECEIVED_WORDS = {
    "mila", "mile", "mili", "mil gaya", "milgaya", "jama", "jama karo", "collect",
    "collected", "received", "received from", "got", "payment from", "se liya",
    "diya", "paid me", "vasool", "vasuli",
    "मिला", "मिले", "मिली", "मिल गया", "जमा", "जमा हुआ", "वसूल", "वसूली",
    "से लिया", "दिया", "भुगतान मिला", "प्राप्त",
    "vachindi", "vacchindi", "vachchayi", "vacchayi", "teesukunnaru", "vasoolu",
    "జమ", "వసూల్", "వచ్చింది", "వచ్చాయి", "అందాయి", "తీసుకున్నారు", "ఇచ్చారు",
}

KHATA_MARKERS = {
    "khata", "khate", "khata mein", "jama", "jama karo", "baaki", "bakaya",
    "udhaar", "udhar", "purana", "old balance",
    "खाता", "खाते", "खाते में", "जमा", "बाकी", "बकाया", "उधार", "पुराना",
    "ఖాతా", "ఖాతాలో", "జమ", "బాకీ", "అప్పు", "పాత",
}

HELP_WORDS = {
    "help", "kya kar sakte", "how to", "madad", "मदद", "क्या कर सकते", "सहायता",
    "sahayam", "ఎలా", "సహాయం",
}

PAYMENT_WORDS = {
    "payment", "pay", "bhugtan", "bhugatan", "paisa", "paise", "paisa mila",
    "भुगतान", "पैसा", "पैसे", "पेमेंट", "चुकाया",
    "payment", "paisa", "డబ్బు", "పేమెంట్", "చెల్లింపు", "చెల్లించారు",
}

QUESTION_WORDS = {
    "kitna", "kitne", "kitni", "kya", "kaun", "how much", "how many", "what",
    "which", "entha", "enti", "evaru", "कितना", "कितने", "कितनी", "क्या", "कौन",
    "ఎంత", "ఎంతమంది", "ఏమి", "ఎవరు",
}

SET_CUSTOMER_WORDS = {
    "bill for", "bill to", "customer", "ke naam", "ke naam par", "naam par",
    "के नाम", "के नाम पर", "नाम पर", "ग्राहक",
    "పేరుతో", "కస్టమర్", "బిల్లు",
}

ORDINAL_FIRST = {"first", "pehla", "pehli", "pahla", "modati", "modatti", "1", "1st"}
ORDINAL_SECOND = {"second", "doosra", "dusra", "dusri", "rendu", "2", "2nd"}

AFFIRM_SHORT = {"yes", "haan", "han", "ha", "ok", "okay", "sure", "sare", "sari", "avunu", "हाँ", "हां", "ठीक", "సరే", "అవును"}
NEGATE_SHORT = {"no", "nahi", "nahin", "na", "cancel", "vaddu", "नहीं", "ना", "వద్దు", "కాదు"}

RUPEES_MARKERS = {"rupee", "rupees", "rupaye", "rupaya", "rupay", "rs", "inr", "रुपये", "रुपया", "రూపాయలు", "రూపాయి", "रु"}
CURRENCY_SYMBOLS = {"₹"}


def detect_language(text: str, fallback: str = "en") -> str:
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te"
    return fallback if fallback in {"hi", "te", "en"} else "en"


def _has(norm: str, phrases: set[str]) -> bool:
    padded = f" {norm} "
    return any(f" {p} " in padded for p in phrases if p)


def _expanded_tokens(text: str) -> list[str]:
    out: list[str] = []
    for token in tokens(text):
        match = re.fullmatch(r"(\d+(?:\.\d+)?)([^\W\d_]+)", token)
        if match:
            out.extend([match.group(1), match.group(2)])
        else:
            out.append(token)
    return out


def parse_number(raw_tokens: list[str]) -> Decimal | None:
    """Parse a run of number words/digits into a Decimal (Indian/English style)."""
    values: list[Decimal] = []
    for token in raw_tokens:
        if token in {"and", "&"}:
            continue
        if re.fullmatch(r"\d+(?:\.\d+)?", token):
            values.append(Decimal(token))
        elif token in NUMBERS:
            values.append(NUMBERS[token])
        else:
            return None
    if not values:
        return None
    total = Decimal(0)
    current = Decimal(0)
    for value in values:
        if value in MULTIPLIERS:
            current = (current or Decimal(1)) * value
            total += current
            current = Decimal(0)
        else:
            current += value
    return total + current


def parse_quantity_phrase(raw_tokens: list[str]) -> tuple[Decimal | None, str | None]:
    """Return (quantity, unit) from a phrase such as "do kilo" or "500g"."""
    expanded = _expanded_tokens(" ".join(raw_tokens))
    unit: str | None = None
    unit_index: int | None = None
    for index in range(len(expanded) - 1, -1, -1):
        if expanded[index] in UNITS:
            unit = UNITS[expanded[index]][0]
            unit_index = index
            break

    if unit_index is not None:
        run: list[str] = []
        cursor = unit_index - 1
        while cursor >= 0:
            token = expanded[cursor]
            if re.fullmatch(r"\d+(?:\.\d+)?", token) or token in NUMBERS or token == "and":
                run.insert(0, token)
                cursor -= 1
                if len(run) >= 5:
                    break
            else:
                break
        quantity = parse_number(run) if run else Decimal(1)
        return quantity, unit

    # No unit: use the last numeric run in the phrase.
    run = []
    for token in reversed(expanded):
        if re.fullmatch(r"\d+(?:\.\d+)?", token) or token in NUMBERS:
            run.insert(0, token)
        elif run:
            break
    if run:
        return parse_number(run), None
    return None, None


def parse_amount_paise(raw_text: str) -> int | None:
    """Extract a rupee amount.

    A rupee marker wins ("do sau rupaye"). Otherwise the last numeric run that
    is not immediately followed by a unit is used, so "500 cash" works while
    "2 kilo chawal" is never mistaken for money.
    """
    norm = normalize(raw_text)
    expanded = _expanded_tokens(norm)

    def collect_run(end_index: int) -> list[str]:
        run: list[str] = []
        cursor = end_index
        while cursor >= 0:
            candidate = expanded[cursor]
            if re.fullmatch(r"\d+(?:\.\d+)?", candidate) or candidate in NUMBERS or candidate == "and":
                run.insert(0, candidate)
                cursor -= 1
                if len(run) >= 5:
                    break
            else:
                break
        return run

    for index, token in enumerate(expanded):
        if token in RUPEES_MARKERS or token in CURRENCY_SYMBOLS:
            value = parse_number(collect_run(index - 1))
            if value is not None and value > 0:
                try:
                    return rupees_to_paise(value)
                except MoneyError:
                    return None

    runs: list[Decimal] = []
    index = 0
    while index < len(expanded):
        token = expanded[index]
        if re.fullmatch(r"\d+(?:\.\d+)?", token) or token in NUMBERS:
            run: list[str] = []
            while index < len(expanded) and (
                re.fullmatch(r"\d+(?:\.\d+)?", expanded[index])
                or expanded[index] in NUMBERS
                or expanded[index] == "and"
            ):
                run.append(expanded[index])
                index += 1
            next_token = expanded[index] if index < len(expanded) else ""
            if next_token not in UNITS:
                value = parse_number(run)
                if value is not None and value > 0:
                    runs.append(value)
        else:
            index += 1
    if runs:
        try:
            return rupees_to_paise(runs[-1])
        except MoneyError:
            return None
    return None


def _payment_from_text(norm: str, text: str) -> PaymentCommand | None:
    method: str | None = None
    if _has(norm, CASH_WORDS):
        method = "cash"
    elif _has(norm, UPI_WORDS):
        method = "upi"

    credit = _has(norm, CREDIT_WORDS)
    full_markers = _has(
        norm,
        {"full", "fully", "poora", "pura", "puri", "sab", "pura cash", "poora cash",
         "पूरा", "पूरे", "पूरी", "सब", "पूरा कैश", "పూర్తి", "మొత్తం", "పూర్తి క్యాష్"},
    )
    amount = parse_amount_paise(text)

    if credit and amount is None:
        return PaymentCommand(method=method, full_credit=True, full_payment=False)
    if method is None and amount is None:
        return None
    if method is not None and amount is None:
        return PaymentCommand(method=method, full_credit=False, full_payment=True)
    return PaymentCommand(
        amount_paise=amount,
        method=method,  # type: ignore[arg-type]
        full_credit=False,
        full_payment=bool(full_markers and amount is None),
    )


def _detect_customer(norm: str, customers: list[CustomerRef]) -> str | None:
    mentions = customer_mentions(norm, customers)
    if not mentions:
        return None
    # Longest surface mention is the most specific.
    mention = max(mentions, key=lambda m: m.end - m.start)
    return mention.surface


def _items_from_text(norm: str, products: list[ProductRef]) -> list[ItemCommand]:
    mentions = product_mentions(norm, products)
    items: list[ItemCommand] = []
    for index, mention in enumerate(mentions):
        prefix_start = mentions[index - 1].end if index else 0
        prefix = norm[prefix_start : mention.start]
        # Quantity phrase must belong to this clause, not a previous item.
        clause_start = 0
        for conjunction in (" aur ", " and ", " మరియు ", " plus ", " ke saath ", " కూడా "):
            pos = prefix.rfind(conjunction)
            if pos >= 0:
                clause_start = max(clause_start, pos + len(conjunction))
        quantity_text = prefix[clause_start:]
        qty_tokens = quantity_text.split()[-5:]
        quantity, unit = parse_quantity_phrase(qty_tokens)
        if quantity is None:
            suffix_end = mentions[index + 1].start if index + 1 < len(mentions) else len(norm)
            suffix = norm[mention.end : suffix_end]
            for conjunction in (" aur ", " and ", " మరియు ", " plus "):
                pos = suffix.find(conjunction)
                if pos >= 0:
                    suffix = suffix[:pos]
            quantity, unit = parse_quantity_phrase(suffix.split()[:4])
        items.append(
            ItemCommand(
                product_query=mention.surface,
                quantity=quantity,
                unit=unit,
                raw=f"{quantity_text.strip()} {mention.surface}".strip(),
            )
        )
    return items


def _find_product_query(norm: str, products: list[ProductRef]) -> str | None:
    mentions = product_mentions(norm, products)
    if not mentions:
        return None
    mention = max(mentions, key=lambda m: m.end - m.start)
    return mention.surface


def _contains_number(norm: str) -> bool:
    return any(
        token in NUMBERS or re.fullmatch(r"\d+(?:\.\d+)?", token)
        for token in norm.split()
    )


def interpret(
    text: str,
    *,
    language: str = "en",
    state: str = "idle",
    draft_product_ids: set[int] | None = None,
    products: list[ProductRef] | None = None,
    customers: list[CustomerRef] | None = None,
) -> Command:
    products = products or []
    customers = customers or []
    draft_product_ids = draft_product_ids or set()
    raw = text or ""
    norm = normalize(raw)
    detected = detect_language(raw, language)
    base = dict(language=detected, raw_text=raw, source="rules")

    if not norm:
        return Command(intent="unknown", confidence=0.0, **base)

    awaiting = state == "awaiting_confirmation"
    short = norm.strip()

    # 1. Confirmation / cancellation of a specific pending proposal.
    if awaiting:
        if short in NEGATE_SHORT or _has(norm, CANCEL_WORDS):
            return Command(intent="cancel", confidence=0.95, **base)
        if short in AFFIRM_SHORT or _has(norm, CONFIRM_WORDS):
            return Command(intent="confirm", confidence=0.95, **base)

    if _has(norm, CANCEL_DRAFT_WORDS):
        return Command(intent="cancel_draft", confidence=0.9, **base)
    if short in NEGATE_SHORT or _has(norm, CANCEL_WORDS):
        return Command(intent="cancel", confidence=0.85, **base)
    if _has(norm, CONFIRM_WORDS):
        return Command(intent="confirm", confidence=0.8, **base)

    customer_query = _detect_customer(norm, customers)
    product_query = _find_product_query(norm, products)
    has_draft = bool(draft_product_ids)
    bill_context = _has(norm, {"bill", "बिल", "బిల్లు"})
    question = _has(norm, QUESTION_WORDS)
    payment = _payment_from_text(norm, raw)
    record_marker = _has(norm, PAYMENT_RECEIVED_WORDS)
    payment_word = _has(norm, PAYMENT_WORDS)
    khata_context = _has(norm, KHATA_MARKERS) and not question
    # With an open bill, "poora cash mila" pays the bill. It is a khata
    # collection only when the shopkeeper names a customer or says jama/khata.
    bill_payment = has_draft and (
        bill_context or (payment is not None and not customer_query and not khata_context)
    )

    # 2. Khata collection beats balance questions when money was actually received.
    if not product_query and not bill_payment:
        if record_marker and payment is not None:
            return Command(
                intent="record_payment",
                customer_query=customer_query,
                amount_paise=payment.amount_paise,
                method=payment.method,
                confidence=0.9,
                **base,
            )
        if record_marker and payment_word:
            return Command(
                intent="record_payment",
                customer_query=customer_query,
                confidence=0.8,
                **base,
            )
        if payment_word and customer_query and not question:
            return Command(
                intent="record_payment",
                customer_query=customer_query,
                amount_paise=payment.amount_paise if payment else None,
                method=payment.method if payment else None,
                confidence=0.75,
                **base,
            )

    # 3. Read-only questions.
    if _has(norm, LOW_STOCK_WORDS):
        return Command(intent="query_low_stock", confidence=0.9, **base)
    if _has(norm, TODAY_WORDS):
        return Command(intent="query_today", confidence=0.9, **base)
    if _has(norm, HISTORY_WORDS):
        return Command(intent="query_history", customer_query=customer_query, confidence=0.9, **base)
    if _has(norm, BALANCE_WORDS) or (question and payment_word and customer_query):
        return Command(intent="query_balance", customer_query=customer_query, confidence=0.9, **base)

    if _has(norm, PRICE_WORDS):
        if _contains_number(norm) and not question:
            return Command(
                intent="change_price",
                product_query=product_query,
                price_paise=parse_amount_paise(raw),
                confidence=0.85,
                **base,
            )
        if question:
            qty, unit = parse_quantity_phrase(norm.split())
            return Command(
                intent="query_price",
                product_query=product_query,
                quantity=qty,
                unit=unit,
                confidence=0.85,
                **base,
            )
        return Command(
            intent="change_price",
            product_query=product_query,
            confidence=0.7,
            **base,
        )

    # 4. Stock mutations that require confirmation. These must be checked
    # before read-only stock questions: "stock 10 kg aaya" is a receipt.
    if _has(norm, ADJUST_WORDS) and _has(norm, {"stock", "स्टॉक", "స్టాక్"}):
        qty, unit = parse_quantity_phrase(norm.split())
        return Command(
            intent="adjust_stock",
            product_query=product_query,
            quantity=qty,
            unit=unit,
            confidence=0.8,
            **base,
        )

    if _has(norm, RECEIVE_WORDS) and (
        product_query or _has(norm, {"stock", "maal", "स्टॉक", "माल", "సరుకు", "స్టాక్"})
    ):
        items = _items_from_text(norm, products)
        item = items[0] if items else None
        qty, unit = (item.quantity, item.unit) if item else parse_quantity_phrase(norm.split())
        return Command(
            intent="receive_stock",
            product_query=item.product_query if item else product_query,
            quantity=qty,
            unit=unit,
            confidence=0.85,
            **base,
        )

    if _has(norm, STOCK_WORDS) and not _has(norm, ADD_WORDS):
        qty, unit = parse_quantity_phrase(norm.split())
        return Command(
            intent="query_stock",
            product_query=product_query,
            quantity=qty,
            unit=unit,
            confidence=0.85,
            **base,
        )

    if _has(norm, REMOVE_WORDS):
        items = _items_from_text(norm, products)
        return Command(intent="remove_item", items=items, confidence=0.85, **base)

    # 5. Bill edits.
    items = _items_from_text(norm, products)
    explicit_add = _has(norm, ADD_WORDS)
    explicit_update = _has(norm, UPDATE_WORDS)

    if items:
        update_in_draft = any(
            item.product_query
            and any(ref.id in draft_product_ids for ref in _refs_for_surface(item.product_query, products))
            for item in items
        )
        if explicit_update and not explicit_add and update_in_draft:
            item = items[0]
            return Command(
                intent="update_quantity",
                items=items,
                product_query=item.product_query,
                quantity=item.quantity,
                unit=item.unit,
                confidence=0.85,
                **base,
            )
        # A bare product + quantity when the product is already on the bill is
        # treated as a correction ("chawal teen kilo").
        if update_in_draft and not explicit_add and all(item.quantity is not None for item in items):
            item = items[0]
            return Command(
                intent="update_quantity",
                items=items,
                product_query=item.product_query,
                quantity=item.quantity,
                unit=item.unit,
                confidence=0.75,
                **base,
            )
        return Command(
            intent="add_items",
            items=items,
            customer_query=customer_query,
            confidence=0.85,
            **base,
        )

    # 6. Payments and checkout.
    checkout_requested = _has(norm, CHECKOUT_WORDS)
    if payment is not None:
        named_khata_customer = bool(customer_query) and not bill_context
        bill_on_credit = payment.full_credit and not customer_query
        if has_draft and not named_khata_customer and (not khata_context or bill_on_credit):
            return Command(
                intent="set_payment",
                customer_query=customer_query,
                payment=payment,
                confidence=0.85,
                **base,
            )
        return Command(
            intent="record_payment",
            customer_query=customer_query,
            amount_paise=payment.amount_paise,
            method=payment.method,
            confidence=0.8,
            **base,
        )
    if checkout_requested:
        return Command(intent="checkout", customer_query=customer_query, confidence=0.85, **base)
    if payment_word and customer_query:
        return Command(intent="record_payment", customer_query=customer_query, confidence=0.7, **base)

    if _has(norm, HELP_WORDS):
        return Command(intent="help", confidence=0.8, **base)

    # A bare customer name, or an explicit "bill for ...", sets the customer.
    if customer_query and (
        len(norm.split()) <= 4 or _has(norm, SET_CUSTOMER_WORDS)
    ):
        return Command(intent="set_customer", customer_query=customer_query, confidence=0.7, **base)

    return Command(intent="unknown", customer_query=customer_query, confidence=0.2, **base)


def _refs_for_surface(surface: str, products: list[ProductRef]) -> list[ProductRef]:
    surface = normalize(surface)
    return [
        ref
        for ref in products
        if any(normalize(alias) == surface for alias in ref.aliases)
        or normalize(ref.name) == surface
    ]
