from app.models import BloodRequest
from tests.conftest import login_user, register_user


def test_create_view_and_close_request_ownership(app, client):
    register_user(client, "Requester A", "reqa@example.com", "Bengaluru")
    res = client.post(
        "/requests/new",
        data={
            "patient_alias": "Patient Alias",
            "required_blood_group": "A+",
            "city": "Bengaluru",
            "hospital_name": "City General",
            "units_requested": "2",
            "urgency": "Urgent",
            "description": "Need contact for A+ donor",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Blood Request #1" in res.data
    assert b"Urgent" in res.data

    client.post("/logout", follow_redirects=True)

    # Another user cannot view or close Requester A's request
    register_user(client, "Other User", "other@example.com", "Bengaluru")
    assert client.get("/requests/1").status_code == 403
    assert client.post("/requests/1/close").status_code == 403
    client.post("/logout", follow_redirects=True)

    # Requester A can close their own request
    login_user(client, "reqa@example.com")
    res = client.post("/requests/1/close", follow_redirects=True)
    assert res.status_code == 200
    assert b"Closed" in res.data

    with app.app_context():
        req = BloodRequest.query.get(1)
        assert req.status == "Closed"
        assert req.closed_at is not None
