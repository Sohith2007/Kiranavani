from decimal import Decimal

from app.services.catalog import load_customer_refs, load_product_refs, resolve_customer
from app.services.interpreter import interpret, parse_amount_paise
from app.services.matching import resolve_item, search_customers


def _refs(db):
    return load_product_refs(db), load_customer_refs(db)


def test_hindi_sale_extracts_customer_and_two_items(db):
    products, customers = _refs(db)
    command = interpret(
        "रमेश कुमार के बिल में दो किलो सोना मसूरी चावल और एक अमूल दूध",
        language="hi",
        products=products,
        customers=customers,
    )
    assert command.intent == "add_items"
    assert command.customer_query == "रमेश कुमार"
    assert len(command.items) == 2
    assert command.items[0].product_query == "सोना मसूरी चावल"
    assert command.items[0].quantity == Decimal(2)
    assert command.items[0].unit == "kg"
    assert command.items[1].quantity == Decimal(1)


def test_english_sale_and_payment_are_understood(db):
    products, customers = _refs(db)
    add = interpret(
        "Add two kilos of Sona Masoori rice and one Amul milk to Ramesh Kumar's bill",
        language="en",
        products=products,
        customers=customers,
    )
    assert add.intent == "add_items"
    assert len(add.items) == 2

    payment = interpret(
        "Full cash received",
        language="en",
        state="draft_editing",
        draft_product_ids={add.items[0].product_query},
        products=products,
        customers=customers,
    )
    assert payment.intent == "set_payment"
    assert payment.payment is not None
    assert payment.payment.method == "cash"
    assert payment.payment.full_payment is True


def test_telugu_payment_parses_hundreds_and_rupees(db):
    products, customers = _refs(db)
    command = interpret(
        "ఇమ్రాన్ నుంచి నాలుగు వందల రూపాయలు cash వచ్చాయి",
        language="te",
        products=products,
        customers=customers,
    )
    assert command.intent == "record_payment"
    assert command.customer_query == "ఇమ్రాన్"
    assert command.amount_paise == 40000
    assert command.method == "cash"


def test_telugu_stock_adjustment_keeps_unit(db):
    products, customers = _refs(db)
    command = interpret(
        "సోనా మసూరి బియ్యం స్టాక్ ఐదు కిలోలకు సెట్ చేయి",
        language="te",
        products=products,
        customers=customers,
    )
    assert command.intent == "adjust_stock"
    assert command.quantity == Decimal(5)
    assert command.unit == "kg"


def test_amount_parser_ignores_quantities_without_a_rupee_marker():
    assert parse_amount_paise("दो किलो चावल") is None
    assert parse_amount_paise("पांच सौ रुपये") == 50000
    assert parse_amount_paise("₹1,250.50") == 125050


def test_duplicate_customer_names_are_ambiguous_until_specific(db):
    products, customers = _refs(db)
    status, customer, candidates = resolve_customer(db, "रमेश")
    assert status == "ambiguous"
    assert customer is None
    assert {ref.name for ref in candidates} >= {"Ramesh Kumar", "Ramesh Yadav"}

    status, customer, _ = resolve_customer(db, "रमेश यादव")
    assert status == "ok"
    assert customer is not None and customer.name == "Ramesh Yadav"

    matches = search_customers("ramesh", customers)
    assert {ref.name for ref in matches} == {"Ramesh Kumar", "Ramesh Yadav"}


def test_pack_size_filters_product_resolution(db):
    products, _ = _refs(db)
    # Basmati is only sold as a 5 kg pack, so 2 kg cannot be satisfied.
    mismatch = resolve_item("basmati rice", 2, "kg", products)
    assert mismatch.status == "unit_mismatch"

    exact = resolve_item("basmati rice", 5, "kg", products)
    assert exact.status == "ok"
    assert exact.product is not None
    assert exact.product.name == "India Gate Basmati Rice 5 kg"

    loose = resolve_item("chawal", 2, "kg", products)
    assert loose.status == "ok"
    assert loose.product is not None
    assert loose.product.name == "Sona Masoori Rice (loose)"


def test_bare_product_with_quantity_in_draft_is_a_correction(db):
    products, customers = _refs(db)
    rice = next(ref for ref in products if ref.name == "Sona Masoori Rice (loose)")
    command = interpret(
        "सोना मसूरी चावल तीन किलो कर दो",
        language="hi",
        state="draft_editing",
        draft_product_ids={rice.id},
        products=products,
        customers=customers,
    )
    assert command.intent == "update_quantity"
    assert command.quantity == Decimal(3)
    assert command.unit == "kg"


def test_confirmation_and_cancellation_words(db):
    products, customers = _refs(db)
    for text, language in (("हाँ कन्फर्म करो", "hi"), ("సరే", "te"), ("yes save it", "en")):
        command = interpret(
            text,
            language=language,
            state="awaiting_confirmation",
            products=products,
            customers=customers,
        )
        assert command.intent == "confirm", text

    for text, language in (("रद्द करो", "hi"), ("వద్దు", "te"), ("cancel", "en")):
        command = interpret(text, language=language, products=products, customers=customers)
        assert command.intent == "cancel", text


def test_voice_change_requests_are_commands_not_queries(db):
    products, customers = _refs(db)
    price = interpret(
        "सोना मसूरी चावल का रेट 65 रुपये करो",
        language="hi",
        products=products,
        customers=customers,
    )
    assert price.intent == "change_price"
    assert price.price_paise == 6500

    stock = interpret(
        "सोना मसूरी चावल का स्टॉक दस किलो आया",
        language="hi",
        products=products,
        customers=customers,
    )
    assert stock.intent == "receive_stock"
    assert stock.quantity == Decimal(10)
