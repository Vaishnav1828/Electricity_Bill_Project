"""Google sign-in, checked with tokens signed by a key made here instead of Google's."""
import datetime
import json
import re
import time
from types import SimpleNamespace

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from google.auth import crypt, jwt
from google.auth.transport import requests as google_requests

from billahead import create_app
from test_app import FIRST_BILLS, TODAY, sign_up

CLIENT = "test.apps.googleusercontent.com"


def make_key():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=1)).sign(key, hashes.SHA256()))
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                serialization.NoEncryption())
    return (crypt.RSASigner.from_string(private, "key1"),
            cert.public_bytes(serialization.Encoding.PEM).decode())


SIGNER, CERT = make_key()
OTHER_SIGNER, _ = make_key()


@pytest.fixture
def app(tmp_path, monkeypatch):
    answer = SimpleNamespace(status=200, headers={}, data=json.dumps({"key1": CERT}).encode())
    monkeypatch.setattr(google_requests, "Request", lambda: lambda *a, **k: answer)
    return create_app(tmp_path / "g.db", first_bills=FIRST_BILLS, today=lambda: TODAY, google_client=CLIENT)


def use_google(client, page="/login", signer=SIGNER, **changes):
    nonce = re.search(r'data-nonce="([^"]+)"', client.get(page).text)[1]
    now = int(time.time())
    claims = {"iss": "https://accounts.google.com", "aud": CLIENT, "sub": "42", "email": "asha@gmail.com",
              "iat": now, "exp": now + 600, "nonce": nonce} | changes
    token = jwt.encode(signer, claims).decode()
    return client.post("/google", data={"credential": token}, follow_redirects=True).text


def test_first_person_gets_an_account_and_the_bills(app):
    client = app.test_client()
    assert "Log out" in use_google(client, "/signup")
    assert "Apr 2025" in client.get("/bills").text
    page = client.get("/homes").text
    assert "asha@gmail.com" in page and "Current password" not in page
    client.post("/logout")
    assert "Log out" in use_google(client)


@pytest.mark.parametrize("changes", [
    {"aud": "someone-else"}, {"iss": "https://evil.example"}, {"exp": 1000}, {"nonce": "old"}, {"sub": ""},
    {"signer": OTHER_SIGNER},
])
def test_bad_answers_are_refused(app, changes):
    page = use_google(app.test_client(), **changes)
    assert "sign-in didn&#39;t work" in page and "Log out" not in page


def test_an_answer_works_only_once(app):
    client = app.test_client()
    nonce = re.search(r'data-nonce="([^"]+)"', client.get("/login").text)[1]
    use_google(client, nonce=nonce)
    client.post("/logout")
    assert "sign-in didn&#39;t work" in use_google(client, nonce=nonce)


def test_someone_with_a_username_can_keep_their_bills(app):
    sign_up(app)
    client = app.test_client()
    assert "Have you used Bill Ahead before?" in use_google(client)
    page = client.get("/login?connect=1").text
    assert "to connect" in page
    client.post("/login", data={"username": "asha", "password": "long enough", "connect": "1"})
    assert "Apr 2025" in client.get("/bills").text
    client.post("/logout")
    use_google(client)
    assert "Apr 2025" in client.get("/bills").text


def test_a_new_person_gets_an_empty_account(app):
    sign_up(app)
    client = app.test_client()
    use_google(client)
    client.post("/google/new")
    assert "No bills yet" in client.get("/bills").text


def test_a_plain_log_in_never_connects_someone_elses_google(app):
    sign_up(app)
    client = app.test_client()
    use_google(client)
    client.post("/login", data={"username": "asha", "password": "long enough"})
    assert "Google log-in is on" not in client.get("/homes").text


def test_connecting_from_the_account_page(app):
    asha, ravi = sign_up(app), sign_up(app, "ravi")
    assert "is connected" in use_google(asha, "/homes")
    assert "already belongs to another account" in use_google(ravi, "/homes")


def test_google_accounts_have_no_password_to_guess(app):
    use_google(app.test_client())
    for password in ("!", ""):
        reply = app.test_client().post("/login", data={"username": "google:42", "password": password})
        assert reply.status_code == 200


def test_button_is_hidden_without_a_client_id(tmp_path):
    client = create_app(tmp_path / "x.db", google_client="").test_client()
    assert "accounts.google.com" not in client.get("/signup").text
    assert client.post("/google").status_code == 404


def test_the_page_moves_to_localhost(app):
    reply = app.test_client().get("/login", base_url="http://127.0.0.1:5050")
    assert reply.headers["Location"] == "http://localhost:5050/login"
