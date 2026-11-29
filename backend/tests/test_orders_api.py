import uuid

from fastapi.testclient import TestClient

COMPLETE_ORDER = {
    "patient_first_name": "Ada",
    "patient_last_name": "Lovelace",
    "patient_dob": "1975-03-14",
    "provider_name": "Grace Hopper",
    "provider_npi": "1234567893",
}


def create(client: TestClient, body: dict) -> dict:
    response = client.post("/api/orders", json=body)
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_create_complete_order_is_valid(client: TestClient) -> None:
    order = create(client, COMPLETE_ORDER)

    assert order["status"] == "valid"
    assert order["patient_dob"] == "1975-03-14"
    assert order["fields"]["provider_npi"] == {
        "value": "1234567893",
        "raw_text": None,
        "evidence": None,
        "page": None,
        "confidence": None,
        "status": "ok",
        "reasons": [],
        "source": "manual",
    }


def test_create_with_missing_field_is_incomplete_and_keeps_null(client: TestClient) -> None:
    body = {**COMPLETE_ORDER, "provider_npi": None}

    order = create(client, body)

    assert order["status"] == "incomplete"
    assert order["provider_npi"] is None
    assert order["fields"]["provider_npi"]["value"] is None
    assert order["fields"]["provider_npi"]["status"] == "missing"


def test_create_treats_blank_text_as_missing(client: TestClient) -> None:
    order = create(client, {**COMPLETE_ORDER, "patient_first_name": "   "})

    assert order["status"] == "incomplete"
    assert order["patient_first_name"] is None
    assert order["fields"]["patient_first_name"]["status"] == "missing"


def test_create_rejects_unknown_field(client: TestClient) -> None:
    response = client.post("/api/orders", json={**COMPLETE_ORDER, "status": "valid"})

    assert response.status_code == 422
    assert response.json()["success"] is False
    assert "status" in response.json()["error"]


def test_create_rejects_impossible_date(client: TestClient) -> None:
    response = client.post("/api/orders", json={**COMPLETE_ORDER, "patient_dob": "2024-02-30"})

    assert response.status_code == 422
    assert "patient_dob" in response.json()["error"]


def test_get_order_by_id(client: TestClient) -> None:
    created = create(client, COMPLETE_ORDER)

    response = client.get(f"/api/orders/{created['id']}")

    assert response.status_code == 200
    assert response.json()["data"] == created


def test_get_missing_order_returns_404_envelope(client: TestClient) -> None:
    response = client.get(f"/api/orders/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json() == {
        "success": False,
        "data": None,
        "error": "Order not found.",
        "meta": None,
    }


def test_get_with_bad_id_returns_422(client: TestClient) -> None:
    assert client.get("/api/orders/not-a-uuid").status_code == 422


def test_list_orders_is_paginated(client: TestClient) -> None:
    for index in range(3):
        create(client, {**COMPLETE_ORDER, "patient_first_name": f"Patient{index}"})

    response = client.get("/api/orders", params={"page": 2, "limit": 2})

    body = response.json()
    assert response.status_code == 200
    assert len(body["data"]) == 1
    assert body["meta"] == {"total": 3, "page": 2, "limit": 2}


def test_list_rejects_limit_over_maximum(client: TestClient) -> None:
    assert client.get("/api/orders", params={"limit": 101}).status_code == 422


def test_update_fills_missing_field_and_becomes_valid(client: TestClient) -> None:
    created = create(client, {**COMPLETE_ORDER, "provider_npi": None})

    response = client.patch(f"/api/orders/{created['id']}", json={"provider_npi": "1234567893"})

    order = response.json()["data"]
    assert response.status_code == 200
    assert order["status"] == "valid"
    assert order["provider_npi"] == "1234567893"
    assert order["patient_first_name"] == "Ada"


def test_update_clearing_a_field_makes_order_incomplete(client: TestClient) -> None:
    created = create(client, COMPLETE_ORDER)

    response = client.patch(f"/api/orders/{created['id']}", json={"patient_last_name": None})

    order = response.json()["data"]
    assert order["status"] == "incomplete"
    assert order["patient_last_name"] is None
    assert order["fields"]["patient_last_name"]["status"] == "missing"


def test_update_missing_order_returns_404(client: TestClient) -> None:
    response = client.patch(f"/api/orders/{uuid.uuid4()}", json={"provider_name": "X"})

    assert response.status_code == 404


def test_delete_order_removes_it(client: TestClient) -> None:
    created = create(client, COMPLETE_ORDER)

    response = client.delete(f"/api/orders/{created['id']}")

    assert response.status_code == 200
    assert response.json()["data"] == {"id": created["id"]}
    assert client.get(f"/api/orders/{created['id']}").status_code == 404


def test_delete_missing_order_returns_404(client: TestClient) -> None:
    assert client.delete(f"/api/orders/{uuid.uuid4()}").status_code == 404


def test_order_created_by_hand_is_confirmed(client: TestClient) -> None:
    order = create(client, COMPLETE_ORDER)

    assert order["review_state"] == "confirmed"
    assert order["reviewed_at"] is not None


def test_confirm_does_not_change_incomplete_status(client: TestClient) -> None:
    created = create(client, {**COMPLETE_ORDER, "provider_npi": None})

    response = client.post(f"/api/orders/{created['id']}/confirm")

    order = response.json()["data"]
    assert response.status_code == 200
    assert order["review_state"] == "confirmed"
    assert order["status"] == "incomplete"


def test_confirm_missing_order_returns_404(client: TestClient) -> None:
    assert client.post(f"/api/orders/{uuid.uuid4()}/confirm").status_code == 404


def test_npi_with_wrong_check_digit_is_kept_and_order_is_incomplete(client: TestClient) -> None:
    order = create(client, {**COMPLETE_ORDER, "provider_npi": "9182734556"})

    assert order["status"] == "incomplete"
    assert order["provider_npi"] == "9182734556"
    assert order["fields"]["provider_npi"]["status"] == "invalid"
    assert "check digit" in order["fields"]["provider_npi"]["reasons"][0]
