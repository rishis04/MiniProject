from datetime import timedelta
from unittest.mock import patch

from langchain_core.messages import AIMessage as LCAIMessage

from app import db
from app.ai.llm import AIProviderUnavailableError
from app.ai.models import AIAuditLog, AIConversation, AIPendingAction
from app.models import BloodRequest, DonorProfile, RequestResponse, User, utcnow
from app.services.donor_service import upsert_donor_profile
from app.services.request_service import create_blood_request, send_contact_request
from tests.conftest import login_user, register_user


def _seed_donor(client, name, email, city, blood_group="O+", availability="Available", is_searchable=True):
    register_user(client, name, email, city)
    user = User.query.filter_by(email=email).first()
    upsert_donor_profile(
        user=user,
        blood_group=blood_group,
        city=city,
        locality="Central",
        availability=availability,
        is_searchable=is_searchable,
    )
    client.post("/logout")
    return user


def test_chatbot_ui_only_on_authenticated_pages(client):
    res_public = client.get("/")
    assert res_public.status_code == 200
    assert b"ai-chatbot-root" not in res_public.data

    register_user(client, "UI User", "ui@example.com", "Hassan")
    res_dash = client.get("/dashboard")
    assert res_dash.status_code == 200
    assert b"ai-chatbot-root" in res_dash.data
    assert b"Blood Donation AI Assistant" in res_dash.data


def test_unauthenticated_ai_endpoints_redirect(client):
    assert client.get("/ai/history").status_code == 302
    assert client.post("/ai/chat", json={"message": "hi"}).status_code == 302
    assert client.post("/ai/approve", json={"action_id": "abc"}).status_code == 302
    assert client.post("/ai/cancel", json={"action_id": "abc"}).status_code == 302


def test_general_platform_question_uses_guidelines_tool(client):
    register_user(client, "Ask User", "ask@example.com", "Hassan")

    calls = iter(
        [
            LCAIMessage(
                content="",
                tool_calls=[{"name": "get_platform_guidelines", "args": {"topic": "points"}, "id": "tc1"}],
            ),
            LCAIMessage(
                content="You earn +10 points for completing your donor profile, +15 for accepting/offering, and +5 for declining."
            ),
        ]
    )

    with patch("app.ai.agent.invoke_with_tools", side_effect=lambda msgs, tools: next(calls)):
        res = client.post("/ai/chat", json={"message": "How do community points work?"})

    assert res.status_code == 200
    data = res.get_json()
    assert "+10 points" in data["reply"]
    assert data["pending_action"] is None


def test_search_donors_opted_in_only_and_no_private_email(client):
    _seed_donor(client, "Opted In Donor", "optedin@example.com", "Hassan", "O+", is_searchable=True)
    _seed_donor(client, "Hidden Donor", "hidden@example.com", "Hassan", "O+", is_searchable=False)
    register_user(client, "Requester", "req@example.com", "Hassan")

    seen_tool_outputs = []

    def fake_invoke(msgs, tools):
        if len(seen_tool_outputs) == 0 and not any(m.type == "tool" for m in msgs):
            return LCAIMessage(
                content="",
                tool_calls=[
                    {"name": "search_donors", "args": {"blood_group": "O+", "city": "Hassan"}, "id": "tc_search"}
                ],
            )
        for m in msgs:
            if m.type == "tool":
                seen_tool_outputs.append(m.content)
        return LCAIMessage(content="I found 1 opted-in O+ donor in Hassan: Opted In Donor.")

    with patch("app.ai.agent.invoke_with_tools", side_effect=fake_invoke):
        res = client.post("/ai/chat", json={"message": "Find O+ donors in Hassan"})

    assert res.status_code == 200
    assert seen_tool_outputs
    assert "Opted In Donor" in seen_tool_outputs[0]
    assert "Hidden Donor" not in seen_tool_outputs[0]
    assert "optedin@example.com" not in seen_tool_outputs[0]


def test_search_donors_none_found(client):
    register_user(client, "Solo User", "solo@example.com", "Hassan")

    calls = iter(
        [
            LCAIMessage(
                content="",
                tool_calls=[{"name": "search_donors", "args": {"blood_group": "AB-", "city": "Hassan"}, "id": "tc1"}],
            ),
            LCAIMessage(content="No opted-in AB- donors were found in Hassan."),
        ]
    )

    with patch("app.ai.agent.invoke_with_tools", side_effect=lambda msgs, tools: next(calls)):
        res = client.post("/ai/chat", json={"message": "Find AB- donors in Hassan"})

    assert res.status_code == 200
    assert "No opted-in AB- donors" in res.get_json()["reply"]


def test_send_contact_request_hai_approval_and_cancel_and_replay_protection(client):
    donor1 = _seed_donor(client, "Donor One", "d1@example.com", "Hassan", "O+")
    donor2 = _seed_donor(client, "Donor Two", "d2@example.com", "Hassan", "O+")

    register_user(client, "Req Owner", "owner@example.com", "Hassan")
    owner = User.query.filter_by(email="owner@example.com").first()
    blood_req = create_blood_request(owner, "Patient A", "O+", "Hassan", urgency="Urgent", units_requested=2)

    # Step 1: Prepare contact requests -> must pause for approval, NOT create RequestResponse
    with patch(
        "app.ai.agent.invoke_with_tools",
        return_value=LCAIMessage(
            content="",
            tool_calls=[
                {
                    "name": "send_contact_request",
                    "args": {"request_id": blood_req.id, "donor_user_ids": [donor1.id, donor2.id]},
                    "id": "tc_send",
                }
            ],
        ),
    ):
        res = client.post("/ai/chat", json={"message": "Send contact requests to them"})

    assert res.status_code == 200
    data = res.get_json()
    assert data["pending_action"] is not None
    action_id = data["pending_action"]["action_id"]
    conv_id = data["conversation_id"]
    assert RequestResponse.query.count() == 0

    # Ambiguous text "okay" must NOT approve or execute
    res_ambig = client.post("/ai/chat", json={"message": "okay", "conversation_id": conv_id})
    assert res_ambig.status_code == 200
    assert RequestResponse.query.count() == 0
    assert "Approve or Cancel" in res_ambig.get_json()["reply"]

    # Step 2: Explicit Approve executes and creates records
    res_approve = client.post("/ai/approve", json={"action_id": action_id, "conversation_id": conv_id})
    assert res_approve.status_code == 200
    approve_data = res_approve.get_json()
    assert approve_data["status"] == "executed"
    assert approve_data["result"]["successfully_submitted"] == 2
    assert RequestResponse.query.count() == 2

    # Step 3: Replay of same action_id must be rejected
    res_replay = client.post("/ai/approve", json={"action_id": action_id, "conversation_id": conv_id})
    assert res_replay.status_code == 400

    # Step 4: Test Cancel flow
    client.post("/logout")
    donor3 = _seed_donor(client, "Donor Three", "d3@example.com", "Hassan", "O+")
    login_user(client, "owner@example.com")
    with patch(
        "app.ai.agent.invoke_with_tools",
        return_value=LCAIMessage(
            content="",
            tool_calls=[
                {
                    "name": "send_contact_request",
                    "args": {"request_id": blood_req.id, "donor_user_ids": [donor3.id]},
                    "id": "tc_send2",
                }
            ],
        ),
    ):
        res2 = client.post("/ai/chat", json={"message": "Send to donor 3", "conversation_id": conv_id})

    action_id2 = res2.get_json()["pending_action"]["action_id"]
    res_cancel = client.post("/ai/cancel", json={"action_id": action_id2, "conversation_id": conv_id})
    assert res_cancel.status_code == 200
    assert res_cancel.get_json()["status"] == "cancelled"
    assert RequestResponse.query.count() == 2  # still 2


def test_ownership_and_cross_user_isolation(client):
    register_user(client, "User A", "a@example.com", "Hassan")
    user_a = User.query.filter_by(email="a@example.com").first()
    req_a = create_blood_request(user_a, "Patient A", "A+", "Hassan")

    # User A creates a conversation and pending close action
    with patch(
        "app.ai.agent.invoke_with_tools",
        return_value=LCAIMessage(
            content="",
            tool_calls=[{"name": "close_blood_request", "args": {"request_id": req_a.id}, "id": "tc_close"}],
        ),
    ):
        res_a = client.post("/ai/chat", json={"message": f"Close request {req_a.id}"})
    conv_a_id = res_a.get_json()["conversation_id"]
    action_a_id = res_a.get_json()["pending_action"]["action_id"]
    client.post("/logout")

    # User B logs in and tries to access User A's conversation, pending action, and request
    register_user(client, "User B", "b@example.com", "Hassan")

    assert client.get(f"/ai/history?conversation_id={conv_a_id}").status_code == 403
    assert client.post("/ai/approve", json={"action_id": action_a_id}).status_code == 403

    tool_outputs = []

    def fake_close_attempt(msgs, tools):
        if not any(m.type == "tool" for m in msgs):
            return LCAIMessage(
                content="",
                tool_calls=[{"name": "close_blood_request", "args": {"request_id": req_a.id}, "id": "tc_bad"}],
            )
        for m in msgs:
            if m.type == "tool":
                tool_outputs.append(m.content)
        return LCAIMessage(content="You do not have permission to close another user's request.")

    with patch("app.ai.agent.invoke_with_tools", side_effect=fake_close_attempt):
        res_b = client.post("/ai/chat", json={"message": f"Close request {req_a.id}"})
    assert res_b.status_code == 200
    assert "Permission denied" in tool_outputs[0]
    assert db.session.get(BloodRequest, req_a.id).status == "Open"


def test_close_own_request_cancels_pending_and_create_request_flow(client):
    donor = _seed_donor(client, "Donor X", "dx@example.com", "Mysuru", "B+")
    register_user(client, "Owner X", "ox@example.com", "Mysuru")
    owner = User.query.filter_by(email="ox@example.com").first()

    # Create request via AI approval
    with patch(
        "app.ai.agent.invoke_with_tools",
        return_value=LCAIMessage(
            content="",
            tool_calls=[
                {
                    "name": "create_blood_request",
                    "args": {
                        "patient_alias": "Patient X",
                        "required_blood_group": "B+",
                        "city": "Mysuru",
                        "urgency": "Urgent",
                        "units_requested": 1,
                    },
                    "id": "tc_create",
                }
            ],
        ),
    ):
        res = client.post("/ai/chat", json={"message": "Create urgent B+ request in Mysuru"})

    action_id = res.get_json()["pending_action"]["action_id"]
    conv_id = res.get_json()["conversation_id"]
    res_app = client.post("/ai/approve", json={"action_id": action_id, "conversation_id": conv_id})
    assert res_app.status_code == 200
    req_id = res_app.get_json()["result"]["request_id"]

    # Send a contact request to donor, then close via AI approval
    blood_req = db.session.get(BloodRequest, req_id)
    send_contact_request(blood_req, donor.id, owner)

    with patch(
        "app.ai.agent.invoke_with_tools",
        return_value=LCAIMessage(
            content="",
            tool_calls=[{"name": "close_blood_request", "args": {"request_id": req_id}, "id": "tc_close"}],
        ),
    ):
        res_close = client.post("/ai/chat", json={"message": f"Close request {req_id}", "conversation_id": conv_id})

    close_action_id = res_close.get_json()["pending_action"]["action_id"]
    res_close_app = client.post("/ai/approve", json={"action_id": close_action_id, "conversation_id": conv_id})
    assert res_close_app.status_code == 200
    assert res_close_app.get_json()["result"]["status"] == "Closed"
    assert res_close_app.get_json()["result"]["cancelled_pending_responses"] == 1


def test_incomplete_info_and_mind_change_supersedes_pending(client):
    register_user(client, "Indecisive", "indecisive@example.com", "Hassan")

    # Incomplete info -> asks follow-up
    with patch(
        "app.ai.agent.invoke_with_tools",
        return_value=LCAIMessage(content="Which blood group and city do you need the blood request for?"),
    ):
        res = client.post("/ai/chat", json={"message": "I need blood"})
    assert res.status_code == 200
    assert res.get_json()["pending_action"] is None
    conv_id = res.get_json()["conversation_id"]

    # Prepare first request
    with patch(
        "app.ai.agent.invoke_with_tools",
        return_value=LCAIMessage(
            content="",
            tool_calls=[
                {
                    "name": "create_blood_request",
                    "args": {"patient_alias": "P1", "required_blood_group": "O+", "city": "Hassan"},
                    "id": "tc1",
                }
            ],
        ),
    ):
        r1 = client.post("/ai/chat", json={"message": "O+ in Hassan", "conversation_id": conv_id})
    old_action_id = r1.get_json()["pending_action"]["action_id"]

    # User changes mind -> prepares new request, superseding old_action_id
    with patch(
        "app.ai.agent.invoke_with_tools",
        return_value=LCAIMessage(
            content="",
            tool_calls=[
                {
                    "name": "create_blood_request",
                    "args": {"patient_alias": "P1", "required_blood_group": "A+", "city": "Bengaluru"},
                    "id": "tc2",
                }
            ],
        ),
    ):
        r2 = client.post("/ai/chat", json={"message": "Actually A+ in Bengaluru", "conversation_id": conv_id})
    new_action_id = r2.get_json()["pending_action"]["action_id"]
    assert new_action_id != old_action_id

    # Old action cannot be approved
    assert client.post("/ai/approve", json={"action_id": old_action_id}).status_code == 400
    # New action succeeds
    assert client.post("/ai/approve", json={"action_id": new_action_id}).status_code == 200


def test_provider_unavailable_invalid_tool_args_and_expired_action(client):
    register_user(client, "Edge User", "edge@example.com", "Hassan")

    # 13. Provider unavailable
    with patch("app.ai.agent.invoke_with_tools", side_effect=AIProviderUnavailableError("API down")):
        res_unavail = client.post("/ai/chat", json={"message": "Hello"})
    assert res_unavail.status_code == 200
    assert res_unavail.get_json()["provider_error"] is True
    assert "unavailable" in res_unavail.get_json()["reply"].lower()

    # 14. Invalid tool arguments caught gracefully
    calls = iter(
        [
            LCAIMessage(
                content="",
                tool_calls=[{"name": "search_donors", "args": {"blood_group": "INVALID_BG"}, "id": "tc_inv"}],
            ),
            LCAIMessage(content="Please provide a valid blood group like O+ or A-."),
        ]
    )
    with patch("app.ai.agent.invoke_with_tools", side_effect=lambda msgs, tools: next(calls)):
        res_inv = client.post("/ai/chat", json={"message": "Find INVALID_BG donors"})
    assert res_inv.status_code == 200
    assert "valid blood group" in res_inv.get_json()["reply"].lower()

    # 15. Expired pending action rejected
    with patch(
        "app.ai.agent.invoke_with_tools",
        return_value=LCAIMessage(
            content="",
            tool_calls=[
                {
                    "name": "create_blood_request",
                    "args": {"patient_alias": "P", "required_blood_group": "O+", "city": "Hassan"},
                    "id": "tc_exp",
                }
            ],
        ),
    ):
        res_exp = client.post("/ai/chat", json={"message": "Create O+ request in Hassan"})
    exp_id = res_exp.get_json()["pending_action"]["action_id"]

    pending_row = db.session.get(AIPendingAction, exp_id)
    pending_row.expires_at = utcnow() - timedelta(minutes=1)
    db.session.commit()

    res_approve_exp = client.post("/ai/approve", json={"action_id": exp_id})
    assert res_approve_exp.status_code == 400
    assert "expired" in res_approve_exp.get_json()["error"].lower()
    assert AIAuditLog.query.count() > 0


def test_status_open_requests_donor_responses_and_duplicate_contact_prevention(client):
    donor = _seed_donor(client, "Donor Status", "ds@example.com", "Hassan", "O+")
    register_user(client, "Status Owner", "so@example.com", "Hassan")
    owner = User.query.filter_by(email="so@example.com").first()
    req = create_blood_request(owner, "Patient S", "O+", "Hassan", urgency="Urgent")
    send_contact_request(req, donor.id, owner)

    # Check get_request_status, get_open_requests, get_donor_responses, and duplicate send_contact_request
    tool_outputs = []

    def fake_multi(msgs, tools):
        tool_msgs = [m for m in msgs if m.type == "tool"]
        if not tool_msgs:
            return LCAIMessage(
                content="",
                tool_calls=[
                    {"name": "get_request_status", "args": {"request_id": req.id}, "id": "t1"},
                    {"name": "get_open_requests", "args": {"blood_group": "O+", "city": "Hassan"}, "id": "t2"},
                    {"name": "get_donor_responses", "args": {"request_id": req.id}, "id": "t3"},
                    {
                        "name": "send_contact_request",
                        "args": {"request_id": req.id, "donor_user_ids": [donor.id]},
                        "id": "t4",
                    },
                ],
            )
        for m in tool_msgs:
            tool_outputs.append(m.content)
        return LCAIMessage(content="Checked status, open requests, responses, and duplicate protection.")

    with patch("app.ai.agent.invoke_with_tools", side_effect=fake_multi):
        res = client.post("/ai/chat", json={"message": "Check status and responses"})

    assert res.status_code == 200
    data = res.get_json()
    assert data["pending_action"] is None  # duplicate contact request was rejected, no pending action created
    assert '"pending_responses": 1' in tool_outputs[0]
    assert '"open_requests"' in tool_outputs[1]
    assert '"pending_count": 1' in tool_outputs[2]
    assert "ds@example.com" not in tool_outputs[2]  # pending donor email must not be exposed
    assert "No eligible opted-in donors" in tool_outputs[3]

    # Verify history endpoint returns persisted messages
    hist = client.get(f"/ai/history?conversation_id={data['conversation_id']}")
    assert hist.status_code == 200
    hist_data = hist.get_json()
    assert len(hist_data["messages"]) == 2
