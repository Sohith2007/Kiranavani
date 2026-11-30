"""Regression checks for the UI's stock and payment flows."""
from tests.conftest import customer_by_name, product_by_name


def test_counted_stock_can_be_zero_but_receipt_cannot(client):
    product = product_by_name(client, "Sona Masoori Rice (loose)")
    url = f"/api/products/{product['id']}/stock"
    response = client.post(url, json={"mode": "set", "qty_milli": 0})
    assert response.status_code == 200
    assert response.json()["product"]["stock_milli"] == 0
    assert response.json()["product"]["is_low_stock"] is True
    assert client.post(url, json={"mode": "receive", "qty_milli": 0}).status_code == 422
    assert client.post(url, json={"mode": "set", "qty_milli": -1}).status_code == 422


def test_manual_collection_retry_is_not_double_counted(client):
    customer = client.post('/api/customers', json={"name": "UI payment test", "opening_balance_paise": 10000}).json()
    body = {"amount_paise": 2500, "method": "cash", "idempotency_key": "ui-payment-retry"}
    url = f"/api/customers/{customer['id']}/payments"
    first = client.post(url, json=body)
    second = client.post(url, json=body)
    assert first.status_code == second.status_code == 200
    assert first.json()['payment_id'] == second.json()['payment_id']
    assert client.get(f"/api/customers/{customer['id']}").json()['balance_paise'] == 7500


def test_every_quick_add_product_is_understood(client):
    products = client.get('/api/products').json()['products']
    for product in products:
        conversation = client.post('/api/conversations', json={"session_id": f"quick-{product['id']}", "language": "en"}).json()
        response = client.post(f"/api/conversations/{conversation['id']}/turns", json={"text": f"Add 1 {product['selling_unit']} {product['name']}"})
        assert response.status_code == 200
        result = response.json()
        assert result['draft'] and len(result['draft']['items']) == 1, (product['name'], result)
        assert result['draft']['items'][0]['product_id'] == product['id']
        assert result['draft']['items'][0]['qty_milli'] == 1000, (product['name'], result)
