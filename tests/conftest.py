import pytest

from app import create_app, db
from config import TestConfig


@pytest.fixture()
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def register_user(client, full_name, email, city, password="password123", consent=True):
    return client.post(
        "/register",
        data={
            "full_name": full_name,
            "email": email,
            "city": city,
            "password": password,
            "confirm_password": password,
            "consent": "y" if consent else "",
        },
        follow_redirects=True,
    )


def login_user(client, email, password="password123"):
    return client.post(
        "/login",
        data={"email": email, "password": password},
        follow_redirects=True,
    )
