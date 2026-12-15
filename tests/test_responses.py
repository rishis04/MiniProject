from app.models import BloodRequest, CommunityActivity, RequestResponse, User
from tests.conftest import login_user, register_user


def test_end_to_end_contact_request_and_donor_response(app, client):
    # 1. Donor B registers and opts in
    register_user(client, "Donor B", "donorb@example.com", "Bengaluru")
    client.post(
        "/donor/profile",
        data={
            "blood_group": "B+",
            "city": "Bengaluru",
            "availability": "Available",
            "is_searchable": "y",
        },
        follow_redirects=True,
    )
    client.post("/logout", follow_redirects=True)

    # 2. Requester A registers and creates a request
    register_user(client, "Requester A", "reqa@example.com", "Bengaluru")
    client.post(
        "/requests/new",
        data={
            "patient_alias": "Requester A",
            "required_blood_group": "B+",
            "city": "Bengaluru",
            "urgency": "Normal",
        },
        follow_redirects=True,
    )

    with app.app_context():
        donor_b = User.query.filter_by(email="donorb@example.com").first()
        donor_b_id = donor_b.id

    # 3. Requester A sends contact request to Donor B
    res = client.post(
        "/requests/1/contact",
        data={"donor_user_id": donor_b_id},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Contact request sent to donor." in res.data

    # 4. Duplicate contact request is prevented
    res_dup = client.post(
        "/requests/1/contact",
        data={"donor_user_id": donor_b_id},
        follow_redirects=True,
    )
    assert b"already been sent" in res_dup.data

    # 5. Requester A cannot accept their own contact request on Donor B's behalf
    assert client.post("/responses/1/accept").status_code == 403
    client.post("/logout", follow_redirects=True)

    # 6. Donor B logs in, sees incoming request, and accepts it
    login_user(client, "donorb@example.com")
    res_inc = client.get("/donor/responses")
    assert res_inc.status_code == 200
    assert b"Requester A" in res_inc.data
    assert b"reqa@example.com" not in res_inc.data

    res_acc = client.post("/responses/1/accept", follow_redirects=True)
    assert res_acc.status_code == 200
    assert b"Accepted" in res_acc.data
    assert b"reqa@example.com" in res_acc.data

    # Verify community points & badges
    res_comm = client.get("/community")
    assert res_comm.status_code == 200
    assert b"Volunteer Profile Registered" in res_comm.data
    assert b"Community Responder" in res_comm.data

    with app.app_context():
        resp = RequestResponse.query.get(1)
        assert resp.status == "Accepted"
        assert resp.responded_at is not None
        req = BloodRequest.query.get(1)
        assert req.status == "In Progress"
        acts = CommunityActivity.query.filter_by(user_id=donor_b_id).all()
        assert len(acts) == 2  # Profile completed + Responded to request
