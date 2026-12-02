from app.models import DonorProfile, User
from tests.conftest import login_user, register_user


def test_donor_profile_create_and_opt_in_search(app, client):
    # Register Donor B and create an opted-in profile
    register_user(client, "Donor B", "donorb@example.com", "Bengaluru")
    res = client.post(
        "/donor/profile",
        data={
            "blood_group": "O+",
            "city": "Bengaluru",
            "locality": "Indiranagar",
            "availability": "Available",
            "is_searchable": "y",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Donor profile created!" in res.data
    assert b"Opted In (Searchable)" in res.data
    client.post("/logout", follow_redirects=True)

    # Register Donor C who opts OUT of search
    register_user(client, "Donor C", "donorc@example.com", "Bengaluru")
    client.post(
        "/donor/profile",
        data={
            "blood_group": "O+",
            "city": "Bengaluru",
            "locality": "Koramangala",
            "availability": "Available",
            "is_searchable": "",
        },
        follow_redirects=True,
    )
    client.post("/logout", follow_redirects=True)

    # Register Requester A and search
    register_user(client, "Requester A", "reqa@example.com", "Bengaluru")
    res = client.get("/donors/search?blood_group=O%2B&city=Bengaluru")
    assert res.status_code == 200
    assert b"Donor B" in res.data
    assert b"Donor C" not in res.data
    # Ensure private email is never exposed in search results
    assert b"donorb@example.com" not in res.data


def test_all_eight_blood_groups_supported(app, client):
    register_user(client, "Donor Multi", "multi@example.com", "Mysuru")
    for bg in ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"):
        res = client.post(
            "/donor/profile",
            data={
                "blood_group": bg,
                "city": "Mysuru",
                "availability": "Available",
                "is_searchable": "y",
            },
            follow_redirects=True,
        )
        assert res.status_code == 200

    with app.app_context():
        user = User.query.filter_by(email="multi@example.com").first()
        profile = DonorProfile.query.filter_by(user_id=user.id).first()
        assert profile.blood_group == "O-"
