from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DATABASE_URL", f"sqlite:///{(BACKEND_DIR / 'data' / 'smoke.db').as_posix()}")

from app.db import SessionLocal  # noqa: E402
from app.services.catalog import load_customer_refs, load_product_refs  # noqa: E402
from app.services.interpreter import interpret  # noqa: E402
from app.services.matching import product_mentions  # noqa: E402
from app.text import normalize  # noqa: E402

TEXTS = [
    ("hi", "सुनीता के बिल में एक अमूल मक्खन और दो पारले जी बिस्किट"),
    ("te", "సునీత బిల్లులో ఒక అమూల్ వెన్న మరియు రెండు పార్లే బిస్కెట్"),
    ("en", "Add one Amul butter and two Parle-G biscuits to Sunita's bill"),
    ("te", "ఇమ్రాన్ నుంచి నాలుగు వందల రూపాయలు cash వచ్చాయి"),
    ("te", "సోనా మసూరి బియ్యం స్టాక్ ఐదు కిలోలకు సెట్ చేయి"),
]

with SessionLocal() as db:
    customers = load_customer_refs(db)
    products = load_product_refs(db)
    for language, text in TEXTS:
        print("\n>>", language, text)
        print("norm:", normalize(text))
        print(
            "mentions:",
            [(m.surface, m.start, m.end, [r.name for r in m.refs]) for m in product_mentions(text, products)],
        )
        command = interpret(text, language=language, products=products, customers=customers)
        print(command.model_dump(exclude_none=True))
