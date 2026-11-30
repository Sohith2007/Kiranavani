"""Seeded demonstration shop.

One shop, 20 products and 5 customers (including two customers called Ramesh,
so duplicate-name clarification can be demonstrated). All names are fictional.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Customer, CustomerAlias, Product, ProductAlias, Shop, StockMovement, utcnow
from .money import units_to_milli
from .text import normalize

logger = logging.getLogger(__name__)

# name, brand, pack_label, selling_unit, base_unit, pack_size_milli, price_rupees,
# opening_qty, low_threshold, is_loose, aliases
PRODUCTS: list[tuple] = [
    (
        "India Gate Basmati Rice 5 kg",
        "India Gate",
        "5 kg",
        "packet",
        "kg",
        5000,
        "650",
        "8",
        "2",
        False,
        [
            "basmati", "basmati rice", "basmati chawal", "india gate", "india gate rice",
            "बासमती", "बासमती चावल", "इंडिया गेट", "బాస్మతి", "బాస్మతి బియ్యం", "ఇండియా గేట్",
            "rice", "chawal", "चावल", "బియ్యం",
        ],
    ),
    (
        "Sona Masoori Rice (loose)",
        None,
        "",
        "kg",
        "kg",
        None,
        "62",
        "120",
        "20",
        True,
        [
            "sona masoori", "sona masuri", "sona masoori rice", "loose rice", "sona",
            "सोना मसूरी", "सोना मसूरी चावल", "సోనా మసూరి", "సోనా మసూరి బియ్యం",
            "rice", "chawal", "चावल", "బియ్యం",
        ],
    ),
    (
        "Fortune Sunflower Oil 1 L",
        "Fortune",
        "1 L",
        "packet",
        "litre",
        1000,
        "145",
        "24",
        "6",
        False,
        [
            "fortune", "fortune oil", "fortune sunflower oil", "sunflower oil", "oil",
            "fortune 1 litre", "fortune ek litre", "fortune one litre",
            "फॉर्च्यून", "फॉर्च्यून तेल", "सूरजमुखी तेल", "तेल",
            "ఫార్చ్యూన్", "ఫార్చ్యూన్ నూనె", "సూర్యకాంతి నూనె", "నూనె",
        ],
    ),
    (
        "Fortune Sunflower Oil 5 L",
        "Fortune",
        "5 L",
        "packet",
        "litre",
        5000,
        "690",
        "10",
        "3",
        False,
        [
            "fortune 5 litre", "fortune 5 l", "fortune bada", "fortune 5 litre oil",
            "फॉर्च्यून 5 लीटर", "फॉर्च्यून पांच लीटर", "ఫార్చ్యూన్ 5 లీటర్", "ఫార్చ్యూన్ ఐదు లీటర్",
            "fortune oil", "oil", "फॉर्च्यून तेल", "तेल", "ఫార్చ్యూన్ నూనె", "నూనె",
        ],
    ),
    (
        "Saffola Gold Oil 1 L",
        "Saffola",
        "1 L",
        "packet",
        "litre",
        1000,
        "185",
        "12",
        "4",
        False,
        [
            "saffola", "saffola gold", "saffola oil", "saffola gold oil",
            "सैफोला", "सैफोला तेल", "సఫోలా", "సఫోలా నూనె", "oil", "तेल", "నూనె",
        ],
    ),
    (
        "P Mark Mustard Oil 1 L",
        "P Mark",
        "1 L",
        "packet",
        "litre",
        1000,
        "160",
        "18",
        "4",
        False,
        [
            "mustard oil", "sarson tel", "sarso tel", "mustard", "p mark",
            "सरसों तेल", "सरसों", "ఆవాల నూనె", "ఆవాల", "oil", "तेल", "నూనె",
        ],
    ),
    (
        "Amul Taaza Milk 500 ml",
        "Amul",
        "500 ml",
        "packet",
        "litre",
        500,
        "28",
        "40",
        "10",
        False,
        [
            "milk", "doodh", "amul", "amul milk", "amul taaza", "taaza", "dudh",
            "दूध", "अमूल", "अमूल दूध", "पाला", "పాలు", "అమూల్", "అమూల్ పాలు", "తాజా",
        ],
    ),
    (
        "Amul Butter 100 g",
        "Amul",
        "100 g",
        "packet",
        "kg",
        100,
        "58",
        "15",
        "4",
        False,
        [
            "butter", "makhan", "amul butter", "मक्खन", "अमूल मक्खन",
            "వెన్న", "బటర్", "అమూల్ వెన్న",
        ],
    ),
    (
        "Tata Salt 1 kg",
        "Tata",
        "1 kg",
        "packet",
        "kg",
        1000,
        "28",
        "30",
        "8",
        False,
        [
            "salt", "namak", "tata salt", "नमक", "टाटा नमक",
            "ఉప్పు", "టాటా ఉప్పు",
        ],
    ),
    (
        "Madhur Sugar 1 kg",
        "Madhur",
        "1 kg",
        "packet",
        "kg",
        1000,
        "52",
        "25",
        "6",
        False,
        [
            "sugar", "cheeni", "chini", "madhur", "शक्कर", "चीनी", "मधुर",
            "చక్కెర", "పంచదార", "మధుర",
        ],
    ),
    (
        "Aashirvaad Atta 5 kg",
        "Aashirvaad",
        "5 kg",
        "packet",
        "kg",
        5000,
        "260",
        "12",
        "3",
        False,
        [
            "atta", "aata", "flour", "wheat flour", "aashirvaad", "ashirvaad",
            "आटा", "गेहूं का आटा", "आशीर्वाद", "గోధుమ పిండి", "పిండి", "ఆశీర్వాద్",
        ],
    ),
    (
        "Toor Dal (loose)",
        None,
        "",
        "kg",
        "kg",
        None,
        "140",
        "40",
        "8",
        True,
        [
            "toor dal", "tur dal", "arhar dal", "dal", "pappu", "toovar",
            "तूर दाल", "अरहर दाल", "दाल", "తుర్ పప్పు", "కంది పప్పు", "పప్పు",
        ],
    ),
    (
        "Chana Dal (loose)",
        None,
        "",
        "kg",
        "kg",
        None,
        "95",
        "35",
        "8",
        True,
        [
            "chana dal", "channa dal", "chenaga pappu", "chana",
            "छना दाल", "चना दाल", "శనగ పప్పు", "చనా దాల్",
        ],
    ),
    (
        "Moong Dal (loose)",
        None,
        "",
        "kg",
        "kg",
        None,
        "120",
        "20",
        "5",
        True,
        [
            "moong dal", "mung dal", "moong", "pesara pappu",
            "मूंग दाल", "मूंग", "పెసర పప్పు",
        ],
    ),
    (
        "Parle-G Biscuit 250 g",
        "Parle",
        "250 g",
        "packet",
        "kg",
        250,
        "30",
        "50",
        "12",
        False,
        [
            "biscuit", "biscuits", "parle", "parle g", "parle-g", "glucose biscuit",
            "बिस्किट", "पारले", "पारले जी", "బిస్కెట్", "పార్లే",
        ],
    ),
    (
        "Colgate Toothpaste 100 g",
        "Colgate",
        "100 g",
        "packet",
        "kg",
        100,
        "95",
        "18",
        "5",
        False,
        [
            "toothpaste", "colgate", "tooth paste",
            "टूथपेस्ट", "कोलगेट", "టూత్‌పేస్ట్", "కోల్‌గేట్",
        ],
    ),
    (
        "Onion (loose)",
        None,
        "",
        "kg",
        "kg",
        None,
        "35",
        "50",
        "10",
        True,
        [
            "onion", "onions", "pyaz", "pyaaz", "kanda",
            "प्याज", "कांदा", "ఉల్లిపాయ", "ఉల్లి",
        ],
    ),
    (
        "Potato (loose)",
        None,
        "",
        "kg",
        "kg",
        None,
        "28",
        "60",
        "15",
        True,
        [
            "potato", "potatoes", "aloo", "alu",
            "आलू", "బంగాళాదుంప", "ఆలు", "బంగాళా దుంప",
        ],
    ),
    (
        "Eggs (piece)",
        None,
        "",
        "piece",
        "count",
        None,
        "7",
        "120",
        "24",
        False,
        [
            "egg", "eggs", "anda", "ande", "अंडा", "अंडे",
            "గుడ్డు", "గుడ్లు",
        ],
    ),
    (
        "Rin Detergent Powder 1 kg",
        "Rin",
        "1 kg",
        "packet",
        "kg",
        1000,
        "110",
        "14",
        "4",
        False,
        [
            "detergent", "rin", "surf", "washing powder", "detergent powder",
            "डिटर्जेंट", "रिन", "సర్ఫ్", "డిటర్జెంట్",
        ],
    ),
]

# name, detail, opening_balance_rupees, aliases
CUSTOMERS: list[tuple] = [
    (
        "Ramesh Kumar",
        "Shop ke saamne, pan tapri",
        "450",
        ["ramesh", "ramesh kumar", "ramesh bhai", "रमेश", "रमेश कुमार", "రమేష్", "రమేష్ కుమార్"],
    ),
    (
        "Sunita Devi",
        "Morning regular, school teacher",
        "0",
        ["sunita", "sunita devi", "सुनीता", "सुनीता देवी", "సునీత", "సునీత దేవి"],
    ),
    (
        "Imran Sheikh",
        "Chai stall, galli ke andar",
        "1200",
        ["imran", "imran sheikh", "इमरान", "इमरान शेख", "ఇమ్రాన్", "ఇమ్రాన్ షేక్"],
    ),
    (
        "Ramesh Yadav",
        "Cycle repair shop, main road",
        "0",
        ["ramesh", "ramesh yadav", "yadav", "रमेश", "रमेश यादव", "రమేష్ యాదవ్", "యాదవ్"],
    ),
    (
        "Lakshmi",
        "Tailor, gali ke andar",
        "0",
        ["lakshmi", "laxmi", "लक्ष्मी", "లక్ష్మి"],
    ),
]


def seed_demo_data(db: Session, *, force: bool = False) -> bool:
    """Idempotent seed. Returns True when rows were inserted."""
    existing = db.scalar(select(Shop).limit(1))
    if existing is not None and not force:
        return False

    shop = existing or Shop(
        name="Sharma Kirana Store",
        address="12, Gandhi Market, Pune",
        phone="9876543210",
        default_language="hi",
    )
    if existing is None:
        db.add(shop)
        db.flush()

    if db.scalar(select(Product).limit(1)) is None:
        for index, row in enumerate(PRODUCTS):
            (
                name,
                brand,
                pack_label,
                selling_unit,
                base_unit,
                pack_size,
                price,
                opening,
                low,
                is_loose,
                aliases,
            ) = row
            opening_milli = units_to_milli(opening)
            product = Product(
                name=name,
                brand=brand,
                pack_label=pack_label,
                selling_unit=selling_unit,
                base_unit=base_unit,
                pack_size_milli=pack_size,
                price_paise=int(round(float(price) * 100)),
                opening_stock_milli=opening_milli,
                stock_milli=opening_milli,
                low_stock_threshold_milli=units_to_milli(low),
                is_loose=is_loose,
                is_active=True,
            )
            db.add(product)
            db.flush()
            seen: set[str] = set()
            for alias in aliases:
                normalized = normalize(alias)
                if normalized and normalized not in seen:
                    seen.add(normalized)
                    db.add(ProductAlias(product_id=product.id, alias=alias, normalized=normalized))
            db.add(
                StockMovement(
                    product_id=product.id,
                    qty_change_milli=opening_milli,
                    balance_after_milli=opening_milli,
                    reason="opening",
                    note="Seeded opening stock",
                    business_date=utcnow().date(),
                )
            )

    if db.scalar(select(Customer).limit(1)) is None:
        for name, detail, opening, aliases in CUSTOMERS:
            customer = Customer(
                name=name,
                detail=detail,
                opening_balance_paise=int(round(float(opening) * 100)),
            )
            db.add(customer)
            db.flush()
            seen = set()
            for alias in aliases:
                normalized = normalize(alias)
                if normalized and normalized not in seen:
                    seen.add(normalized)
                    db.add(CustomerAlias(customer_id=customer.id, alias=alias, normalized=normalized))

    db.commit()
    logger.info("Seeded demo shop, products and customers")
    return True
