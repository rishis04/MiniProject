from app.models import User
from tests.conftest import login_user, register_user


def test_home_page_loads(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"BloodConnect" in res.data
    assert b"potential voluntary contacts only" in res.data


def test_registration_and_password_hashing(app, client):
    res = register_user(client, "Donor B", "donor@example.com", "Bengaluru")
    assert res.status_code == 200
    assert b"Welcome, Donor B" in res.data

    with app.app_context():
        user = User.query.filter_by(email="donor@example.com").first()
        assert user is not None
        assert user.password_hash != "password123"
        assert user.check_password("password123")
        assert user.consent_at is not None


def test_duplicate_email_rejected(client):
    register_user(client, "User One", "dup@example.com", "Bengaluru")
    client.post("/logout", follow_redirects=True)

    res = register_user(client, "User Two", "dup@example.com", "Mysuru")
    assert res.status_code == 400
    assert b"already exists" in res.data


def test_invalid_login_rejected(client):
    register_user(client, "User One", "user1@example.com", "Bengaluru")
    client.post("/logout", follow_redirects=True)

    res = login_user(client, "user1@example.com", password="wrongpassword")
    assert res.status_code == 401
    assert b"Invalid email or password" in res.data


def test_private_route_redirects_unauthenticated(client):
    res = client.get("/dashboard", follow_redirects=False)
    assert res.status_code == 302
    assert "/login" in res.headers["Location"]
