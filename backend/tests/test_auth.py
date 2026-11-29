import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from tests.intake.pdf_factory import text_pdf

PASSWORD = "correct-horse-battery"
ORDER = {"patient_first_name": "Ada", "patient_last_name": "Lovelace"}
PDF = text_pdf([["Prescription - Standard Written Order", "Patient Name: Ada Lovelace here"]])


def register(client: TestClient, email: str, password: str = PASSWORD) -> dict:
    response = client.post("/api/auth/register", json={"email": email, "password": password})
    assert response.status_code == 201, response.text
    return response.json()["data"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class TestAccounts:
    def test_register_returns_token_and_user_without_password(
        self, anon_client: TestClient
    ) -> None:
        data = register(anon_client, "Ada@Example.com")

        assert data["token_type"] == "bearer"
        assert data["access_token"]
        assert data["user"]["email"] == "ada@example.com"
        assert "password" not in str(data).lower()

    def test_register_same_email_twice_is_refused(self, anon_client: TestClient) -> None:
        register(anon_client, "ada@example.com")

        response = anon_client.post(
            "/api/auth/register", json={"email": "ADA@example.com", "password": PASSWORD}
        )

        assert response.status_code == 409
        assert response.json()["success"] is False

    @pytest.mark.parametrize(
        "body",
        [
            {"email": "not-an-email", "password": PASSWORD},
            {"email": "ada@example.com", "password": "short"},
            {"email": "ada@example.com"},
        ],
    )
    def test_register_validates_input(self, anon_client: TestClient, body: dict) -> None:
        assert anon_client.post("/api/auth/register", json=body).status_code == 422

    def test_login_with_right_password_returns_working_token(self, anon_client: TestClient) -> None:
        register(anon_client, "ada@example.com")

        login = anon_client.post(
            "/api/auth/login", json={"email": "ada@example.com", "password": PASSWORD}
        )
        token = login.json()["data"]["access_token"]
        me = anon_client.get("/api/auth/me", headers=bearer(token))

        assert login.status_code == 200
        assert me.json()["data"]["email"] == "ada@example.com"

    @pytest.mark.parametrize(
        ("email", "password"),
        [("ada@example.com", "wrong-password-123"), ("nobody@example.com", PASSWORD)],
    )
    def test_login_failure_gives_the_same_reply_for_any_cause(
        self, anon_client: TestClient, email: str, password: str
    ) -> None:
        register(anon_client, "ada@example.com")

        response = anon_client.post("/api/auth/login", json={"email": email, "password": password})

        assert response.status_code == 401
        assert response.json()["error"] == "Wrong email or password."

    def test_docs_token_endpoint_accepts_form_login(self, anon_client: TestClient) -> None:
        """The API docs 'Authorize' button posts a form and expects a plain token reply."""
        register(anon_client, "ada@example.com")

        response = anon_client.post(
            "/api/auth/token", data={"username": "ada@example.com", "password": PASSWORD}
        )

        assert response.status_code == 200
        assert response.json()["token_type"] == "bearer"
        assert response.json()["access_token"]


class TestTokenIsRequired:
    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("get", "/api/orders"),
            ("post", "/api/orders"),
            ("post", "/api/orders/upload"),
            ("get", f"/api/orders/{uuid.uuid4()}"),
            ("patch", f"/api/orders/{uuid.uuid4()}"),
            ("post", f"/api/orders/{uuid.uuid4()}/confirm"),
            ("delete", f"/api/orders/{uuid.uuid4()}"),
            ("get", "/api/auth/me"),
        ],
    )
    def test_request_without_token_is_refused(
        self, anon_client: TestClient, method: str, path: str
    ) -> None:
        response = anon_client.request(method, path)

        assert response.status_code == 401
        assert response.json()["success"] is False
        assert response.headers["www-authenticate"] == "Bearer"

    def test_health_and_docs_stay_public(self, anon_client: TestClient) -> None:
        assert anon_client.get("/health").status_code == 200
        assert anon_client.get("/docs").status_code == 200

    def test_garbage_token_is_refused(self, anon_client: TestClient) -> None:
        assert anon_client.get("/api/orders", headers=bearer("not.a.token")).status_code == 401

    def test_token_signed_with_another_key_is_refused(self, anon_client: TestClient) -> None:
        user = register(anon_client, "ada@example.com")["user"]
        forged = jwt.encode(
            {"sub": user["id"], "exp": datetime.now(UTC) + timedelta(hours=1)},
            "another-secret-key-that-is-long-enough",
            algorithm="HS256",
        )

        assert anon_client.get("/api/orders", headers=bearer(forged)).status_code == 401

    def test_expired_token_is_refused(self, anon_client: TestClient) -> None:
        user = register(anon_client, "ada@example.com")["user"]
        expired = jwt.encode(
            {"sub": user["id"], "exp": datetime.now(UTC) - timedelta(minutes=1)},
            get_settings().jwt_secret,
            algorithm="HS256",
        )

        assert anon_client.get("/api/orders", headers=bearer(expired)).status_code == 401

    def test_token_of_a_deleted_user_is_refused(self, anon_client: TestClient) -> None:
        token = jwt.encode(
            {"sub": str(uuid.uuid4()), "exp": datetime.now(UTC) + timedelta(hours=1)},
            get_settings().jwt_secret,
            algorithm="HS256",
        )

        assert anon_client.get("/api/orders", headers=bearer(token)).status_code == 401


class TestEachUserSeesOnlyTheirOwnOrders:
    @pytest.fixture
    def two_users(self, anon_client: TestClient) -> tuple[dict, dict, dict]:
        ada = bearer(register(anon_client, "ada@example.com")["access_token"])
        bob = bearer(register(anon_client, "bob@example.com")["access_token"])
        order = anon_client.post("/api/orders", json=ORDER, headers=ada).json()["data"]
        return ada, bob, order

    def test_list_shows_only_own_orders(self, anon_client: TestClient, two_users) -> None:
        ada, bob, order = two_users

        ada_list = anon_client.get("/api/orders", headers=ada).json()
        bob_list = anon_client.get("/api/orders", headers=bob).json()

        assert [item["id"] for item in ada_list["data"]] == [order["id"]]
        assert ada_list["meta"]["total"] == 1
        assert bob_list["data"] == []
        assert bob_list["meta"]["total"] == 0

    def test_other_user_cannot_read_change_confirm_or_delete(
        self, anon_client: TestClient, two_users
    ) -> None:
        ada, bob, order = two_users
        path = f"/api/orders/{order['id']}"

        assert anon_client.get(path, headers=bob).status_code == 404
        assert anon_client.patch(path, json={"provider_name": "X"}, headers=bob).status_code == 404
        assert anon_client.post(f"{path}/confirm", headers=bob).status_code == 404
        assert anon_client.delete(path, headers=bob).status_code == 404

        untouched = anon_client.get(path, headers=ada).json()["data"]
        assert untouched["provider_name"] is None
        assert untouched["patient_first_name"] == "Ada"

    def test_uploaded_order_belongs_to_the_uploader(
        self, anon_client: TestClient, two_users
    ) -> None:
        ada, bob, _ = two_users

        uploaded = anon_client.post(
            "/api/orders/upload", files={"file": ("o.pdf", PDF, "application/pdf")}, headers=bob
        ).json()["data"]

        assert anon_client.get(f"/api/orders/{uploaded['id']}", headers=bob).status_code == 200
        assert anon_client.get(f"/api/orders/{uploaded['id']}", headers=ada).status_code == 404
        assert anon_client.get("/api/orders", headers=ada).json()["meta"]["total"] == 1

    def test_response_never_exposes_the_owner_id(self, anon_client: TestClient, two_users) -> None:
        _, _, order = two_users

        assert "owner_id" not in order


class TestDemoUser:
    def test_demo_returns_a_working_token_without_any_input(self, anon_client: TestClient) -> None:
        response = anon_client.post("/api/auth/demo")

        data = response.json()["data"]
        me = anon_client.get("/api/auth/me", headers=bearer(data["access_token"]))
        assert response.status_code == 201
        assert data["user"]["email"].startswith("demo-")
        assert me.json()["data"]["id"] == data["user"]["id"]

    def test_each_demo_user_is_separate_and_sees_only_their_own_orders(
        self, anon_client: TestClient
    ) -> None:
        first = anon_client.post("/api/auth/demo").json()["data"]
        second = anon_client.post("/api/auth/demo").json()["data"]
        order = anon_client.post(
            "/api/orders", json=ORDER, headers=bearer(first["access_token"])
        ).json()["data"]

        other = bearer(second["access_token"])
        assert first["user"]["id"] != second["user"]["id"]
        assert anon_client.get("/api/orders", headers=other).json()["meta"]["total"] == 0
        assert anon_client.get(f"/api/orders/{order['id']}", headers=other).status_code == 404

    def test_nobody_can_sign_in_to_a_demo_account_with_a_password(
        self, anon_client: TestClient
    ) -> None:
        email = anon_client.post("/api/auth/demo").json()["data"]["user"]["email"]

        for guess in ("", "demo", "password", email):
            response = anon_client.post(
                "/api/auth/token", data={"username": email, "password": guess or "x"}
            )
            assert response.status_code == 401
