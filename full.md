# Full Working Guide & End-to-End Architecture

**Project:** AI-Based Blood Donor Finder and Community Support Platform  
**Institution:** Sri Krishna Institute of Technology (CSE Mini Project — Batch B-14)  
**Team:** Rishi S, Priyanshu Dubey, Shreyas M, Preetham Gowda R D  
**Guide:** Ms. Supriya G Dongare  

---

## 1. System Overview & Safety Boundaries

This application is a **consent-based voluntary blood donor contact directory** built with **Python Flask**, **Flask-SQLAlchemy**, **Flask-Login**, **Supabase PostgreSQL** (via `psycopg 3`), **scikit-learn**, **LangChain**, and **LangGraph**.

### Core Safety & Privacy Principles
- **Potential Contacts Only:** The platform connects requesters with opted-in voluntary donors. It does **not** verify medical eligibility, blood compatibility, or guarantee a donation.
- **Consent-First Privacy:**
  - Donor profiles only appear in search results if the user explicitly enables `is_searchable` (opt-in).
  - Private emails and street addresses are never shown in public donor search results.
  - A requester's email address is revealed to a donor **only after** the donor accepts a contact request (or offers to be contacted on an open request).
- **Non-Monetary Recognition:** Community points and badges reward platform participation (completing a profile, responding to requests) and are never conditional on donating blood.
- **Isolated Academic ML Demo:** The Decision Tree model on `/ml-demo` uses synthetic training data for academic demonstration only and never filters, ranks, or alters real donor search or request workflows.

---

## 2. High-Level System Architecture

```mermaid
flowchart TD
    U["Users (Requester / Donor)"] --> UI["HTML5 + CSS3 + JS (Jinja2 Templates)"]
    UI --> FLASK["Python Flask Application (app/__init__.py)"]

    subgraph Flask_Modules["Flask Blueprints & Services"]
        AUTH["auth.py (Register, Login, Logout)"]
        DONORS["donors.py + donor_service.py"]
        REQS["requests.py + request_service.py"]
        DASH["dashboard.py (Dashboard & Community)"]
        ML["ml_demo.py + ml_service.py"]
        AI["ai_chat.py + app/ai/* (LangChain + LangGraph HAI)"]
    end

    FLASK --> AUTH
    FLASK --> DONORS
    FLASK --> REQS
    FLASK --> DASH
    FLASK --> ML
    FLASK --> AI

    AUTH --> DB[("Supabase PostgreSQL / SQLite Fallback")]
    DONORS --> DB
    REQS --> DB
    DASH --> DB
    ML --> DB
    AI --> DB
    AI --> LLM["OpenAI-Compatible LLM Provider"]
    ML --> JOBLIB["Saved Pipeline (response_model.joblib)"]
```

---

## 3. Database Schema & Relationships

Defined in [app/models.py](file:///Users/rishis/Desktop/MiniProject2(ai)/app/models.py), [app/ai/models.py](file:///Users/rishis/Desktop/MiniProject2(ai)/app/ai/models.py), and [schema.sql](file:///Users/rishis/Desktop/MiniProject2(ai)/schema.sql):

```mermaid
erDiagram
    USERS ||--o| DONOR_PROFILES : "has optional"
    USERS ||--o{ BLOOD_REQUESTS : "creates"
    USERS ||--o{ REQUEST_RESPONSES : "receives / offers"
    USERS ||--o{ COMMUNITY_ACTIVITIES : "earns"
    USERS ||--o{ AI_CONVERSATIONS : "owns"
    USERS ||--o{ AI_PENDING_ACTIONS : "approves"
    USERS ||--o{ AI_AUDIT_LOGS : "triggers"
    BLOOD_REQUESTS ||--o{ REQUEST_RESPONSES : "tracks"
    AI_CONVERSATIONS ||--o{ AI_MESSAGES : "contains"
    AI_CONVERSATIONS ||--o{ AI_PENDING_ACTIONS : "scopes"

    USERS {
        bigint id PK
        varchar full_name
        varchar email UK
        varchar password_hash
        varchar city
        varchar role
        timestamptz consent_at
        timestamptz created_at
    }

    DONOR_PROFILES {
        bigint id PK
        bigint user_id FK
        varchar blood_group
        varchar city
        varchar locality
        varchar availability
        boolean is_searchable
        timestamptz updated_at
    }

    BLOOD_REQUESTS {
        bigint id PK
        bigint requester_id FK
        varchar patient_alias
        varchar required_blood_group
        varchar city
        varchar hospital_name
        int units_requested
        varchar urgency
        text description
        varchar status
        timestamptz created_at
        timestamptz closed_at
    }

    REQUEST_RESPONSES {
        bigint id PK
        bigint request_id FK
        bigint donor_user_id FK
        varchar status
        varchar response_note
        timestamptz created_at
        timestamptz responded_at
    }

    COMMUNITY_ACTIVITIES {
        bigint id PK
        bigint user_id FK
        varchar activity_type
        varchar description
        int points
        timestamptz created_at
    }

    AI_CONVERSATIONS {
        varchar id PK
        bigint user_id FK
        varchar title
        timestamptz created_at
        timestamptz updated_at
    }

    AI_MESSAGES {
        bigint id PK
        varchar conversation_id FK
        varchar role
        text content
        text metadata_json
        timestamptz created_at
    }

    AI_PENDING_ACTIONS {
        varchar id PK
        varchar conversation_id FK
        bigint user_id FK
        varchar action_type
        text params_json
        text summary_json
        varchar status
        timestamptz created_at
        timestamptz expires_at
        timestamptz resolved_at
        text result_json
    }

    AI_AUDIT_LOGS {
        bigint id PK
        bigint user_id FK
        varchar conversation_id
        varchar action_id
        varchar event_type
        varchar action_type
        text details_json
        timestamptz created_at
    }
```

Key constraints & indexes:
- `users.email` is `UNIQUE` and indexed.
- `donor_profiles.user_id` is `UNIQUE` (at most one donor profile per user) and indexed on `(blood_group, city, is_searchable)`.
- `request_responses` has a composite unique constraint `uq_request_donor` on `(request_id, donor_user_id)` to prevent duplicate contact requests.

---

## 4. End-to-End Application Flowchart

```mermaid
flowchart TD
    Start(["User Visits App"]) --> Reg["Register (/register) or Login (/login)"]
    Reg --> Dash["User Dashboard (/dashboard)"]

    Dash --> DonorPath["Donor Setup"]
    Dash --> ReqPath["Requester Flow"]
    Dash --> BrowsePath["Community Feed (/requests)"]
    Dash --> MLPath["Academic ML Demo (/ml-demo)"]

    DonorPath --> Profile["Create/Edit Donor Profile (/donor/profile)"]
    Profile --> OptIn{"Opt-in is_searchable?"}
    OptIn -- Yes --> Searchable["Visible in /donors/search"]
    OptIn -- No --> Hidden["Hidden from directory search"]

    ReqPath --> CreateReq["Create Blood Request (/requests/new)"]
    CreateReq --> OpenReq["Status: Open"]
    OpenReq --> SearchDonors["Search Opted-In Donors (/donors/search)"]
    SearchDonors --> SendContact["Send Contact Request (POST /requests/id/contact)"]
    SendContact --> Pending["RequestResponse: Pending"]

    BrowsePath --> ViewOpen["View Open / In-Progress Requests"]
    ViewOpen --> Offer["Donor Clicks Offer to Contact (POST /requests/id/offer)"]
    Offer --> Accepted

    Pending --> DonorInbox["Donor Views Incoming (/donor/responses)"]
    DonorInbox --> Decision{"Donor Decision"}
    Decision -- Accept --> Accepted["Status: Accepted + Req: In Progress"]
    Decision -- Decline --> Declined["Status: Declined"]

    Accepted --> EmailReveal["Requester Email Revealed to Donor"]
    EmailReveal --> CloseReq["Requester Closes Request (POST /requests/id/close)"]
    CloseReq --> Closed["Status: Closed (Pending cancelled)"]
```

---

## 5. Contact & Privacy Sequence Diagram

```mermaid
sequenceDiagram
    actor Requester
    participant Flask as Flask App
    participant DB as Database
    actor Donor

    Donor->>Flask: POST /donor/profile (is_searchable=True)
    Flask->>DB: Save DonorProfile + award 10 pts
    Requester->>Flask: POST /requests/new
    Flask->>DB: Save BloodRequest (status=Open)
    Requester->>Flask: GET /donors/search?blood_group=O+&city=Bengaluru
    Flask->>DB: Query DonorProfile where is_searchable=True
    DB-->>Flask: Matching profiles (name, group, city, availability only)
    Flask-->>Requester: Display directory (emails hidden)
    Requester->>Flask: POST /requests/<id>/contact (donor_user_id)
    Flask->>DB: Insert RequestResponse (status=Pending)
    Donor->>Flask: GET /donor/responses
    Flask-->>Donor: Show Pending request (requester email hidden)
    Donor->>Flask: POST /responses/<id>/accept
    Flask->>DB: Update status=Accepted, BloodRequest=In Progress, +15 pts
    Flask-->>Donor: Show Accepted + Requester Contact Email (mailto:)
    Requester->>Flask: POST /requests/<id>/close
    Flask->>DB: Update status=Closed, cancel remaining Pending responses
```

---

## 6. Module-by-Module Working Detail

### 6.1 Authentication (`app/routes/auth.py`, `app/models.py`)
1. **Registration (`GET/POST /register`):**
   - Validates `full_name`, `email`, `city`, `password` (min 8 chars), `confirm_password`, and required `consent` checkbox via `RegisterForm` (Flask-WTF).
   - Normalizes email to lowercase and checks uniqueness.
   - Hashes password with `werkzeug.security.generate_password_hash()` inside `User.set_password()`.
   - Records `consent_at` UTC timestamp, commits the user, and logs them in with `login_user()`.
2. **Login (`GET/POST /login`):**
   - Verifies password against `password_hash` via `User.check_password()` (`check_password_hash()`).
   - Returns HTTP `401` with a flash error on invalid credentials.
   - Validates `next` redirect URLs with `_is_safe_redirect()` to prevent open redirects.
3. **Logout (`POST /logout`):**
   - Protected by `@login_required` and CSRF token; clears session with `logout_user()`.

### 6.2 Donor Profile & Opt-In Search (`app/routes/donors.py`, `app/services/donor_service.py`)
1. **Profile Management (`GET/POST /donor/profile`):**
   - `upsert_donor_profile()` creates or updates `DonorProfile` (blood group among 8 standard groups, city, optional broad locality, availability, and `is_searchable` consent flag).
   - Awards `+10` community points (`"Profile completed"`) the first time a user creates a donor profile.
2. **Directory Search (`GET /donors/search`):**
   - `search_opted_in_donors()` filters `DonorProfile` joined with `User` where `is_searchable == True` and `user_id != current_user.id`.
   - Supports filtering by `blood_group`, case-insensitive `city` substring (`ilike`), and `availability`.
   - Never renders donor email addresses or street addresses in search results.

### 6.3 Blood Requests & Shared Community Feed (`app/routes/requests.py`, `app/services/request_service.py`)
1. **Create Request (`GET/POST /requests/new`):**
   - Validates `patient_alias`, `required_blood_group`, `city`, optional `hospital_name`, optional `units_requested` (1–20), `urgency` (`Normal`/`Urgent`), and optional `description`.
   - Saves `BloodRequest` with `status="Open"`.
2. **Browse All Open Requests (`GET /requests`):**
   - Lists all non-closed (`Open` and `In Progress`) requests across all users, filterable by `blood_group`, `city`, and `urgency`.
   - Non-owners see an **Offer to Contact** button (or their existing response badge + requester email if already `Accepted`).
3. **Request Detail (`GET /requests/<id>`):**
   - Any logged-in user can view `Open` / `In Progress` requests; `Closed` requests are restricted (`403`) to the owner and participating donors.
   - Only the owner (`is_owner`) sees the full table of all contacted donors and their responses.
   - Non-owners who have `Accepted` see a **Requester Contact Email** box (`mailto:`).
4. **Close Request (`POST /requests/<id>/close`):**
   - `close_blood_request()` verifies `blood_request.requester_id == acting_user.id` (returns `403` otherwise), sets `status="Closed"` and `closed_at`, and cancels any still-`Pending` `RequestResponse` rows.

### 6.4 Contact Requests, Donor Responses & Email Reveal
1. **Requester Sends Contact Request (`POST /requests/<id>/contact`):**
   - `send_contact_request()` verifies request ownership, rejects closed requests, rejects self-requests, verifies the target donor is opted in (`is_searchable=True`), and relies on `uq_request_donor` + pre-check to block duplicates.
   - Creates `RequestResponse(status="Pending")`.
2. **Donor Inbox (`GET /donor/responses`):**
   - Shows incoming contact requests for `current_user.id`.
   - Requester email is hidden (`"Visible after accepting"`) while `Pending`.
3. **Accept / Decline (`POST /responses/<id>/accept`, `/decline`):**
   - `respond_to_contact_request()` verifies `response_record.donor_user_id == acting_user.id` (`403` otherwise).
   - Sets `status` to `"Accepted"` or `"Declined"` and records `responded_at`.
   - If accepted and the request was `"Open"`, updates `BloodRequest.status` to `"In Progress"`.
   - Awards `+15` community points for Accept (`+5` for Decline).
   - Once `Accepted`, the requester's email becomes visible on `/donor/responses`, `/requests`, and `/requests/<id>`.
4. **Voluntary Offer (`POST /requests/<id>/offer`):**
   - `offer_to_be_contacted()` allows any non-owner to directly offer contact on an `Open` / `In Progress` request, creating an `Accepted` `RequestResponse` (or accepting an existing `Pending` one) and revealing the requester's email.

### 6.5 Dashboard & Community Recognition (`app/routes/dashboard.py`)
- `/dashboard` aggregates the user's open/closed requests (with `Accepted / Pending / Declined` counts), pending incoming request count, donor profile status, total community points, and earned badges.
- `/community` lists earned badges (`Volunteer Profile Registered`, `Community Responder`, `Active Helper` at 30+ points) and the timestamped `CommunityActivity` ledger.

### 6.6 Academic ML Demonstration (`ml/train_model.py`, `app/services/ml_service.py`, `app/routes/ml_demo.py`)
1. **Training Pipeline (`ml/train_model.py`):**
   - Generates `ml/data/synthetic_response_data.csv` with numeric history features (`previous_accepted_count`, `previous_declined_count`) and categorical request features (`request_urgency`, `distance_band`, `stated_availability`, `request_time_band`), targeting `may_respond` (`Yes` / `No`).
   - Preprocesses numeric and one-hot-encoded categorical features via `ColumnTransformer`, trains a `DecisionTreeClassifier`, evaluates on a held-out test split, and saves `ml/saved_model/response_model.joblib` and `ml/saved_model/metrics.json`.
2. **Runtime Prediction (`/ml-demo`):**
   - Reads the logged-in user's actual `Accepted` and `Declined` counts from `request_responses`.
   - Combines them with the 4 form inputs (`request_urgency`, `distance_band`, `stated_availability`, `request_time_band`).
   - Calls `predict_illustrative_response()` (`pipeline.predict_proba(...)`) to display illustrative acceptance/decline percentages, a visual percentage bar, and the test-set evaluation metrics.

### 6.7 AI-Powered HAI (Human-Agent Interaction) Chatbot (`app/ai/`, `app/routes/ai_chat.py`)
1. **Floating UI (`app/templates/components/ai_chatbot.html`, `ai_chatbot.css`, `ai_chatbot.js`):**
   - Rendered only on authenticated pages via `base.html` as a fixed bottom-right floating action button that expands into the chat window ("Blood Donation AI Assistant").
   - Displays provider readiness status, welcome message, suggested prompt chips, conversation history, typing indicator, interactive approval cards (`[Approve]` / `[Cancel]`), and execution result cards.
2. **LLM Integration (`app/ai/llm.py`, `config.py`):**
   - Connects via `ChatOpenAI` using `GEMMA_API_KEY` / `GEMMA_BASE_URL` / `GEMMA_MODEL` (with fallback to `NVIDIA_API_KEY` / `NVIDIA_BASE_URL` / `NVIDIA_MODEL`).
   - Supports native `bind_tools()` and automatically falls back to structured JSON tool-calling prompts when a provider/model rejects native `tools` (e.g., `404` or unsupported-tool errors).
3. **Controlled Backend Tools (`app/ai/tools.py`):**
   - Bound to Flask-Login's `current_user` (never trusting LLM-supplied user IDs):
     - **Read-only tools (no approval required):** `search_donors` (reuses `search_opted_in_donors()`, excludes current user, hides emails), `get_request_status`, `get_open_requests`, `get_donor_responses`, `get_platform_guidelines`.
     - **Consequential tools (explicit human approval required):** `create_blood_request`, `send_contact_request`, `close_blood_request`.
4. **LangGraph Workflow & Server-Enforced HAI Approval (`app/ai/agent.py`, `app/ai/approval.py`):**
   - Uses LangGraph `StateGraph` with `MemorySaver` and `interrupt()` at the `approval_gate` node.
   - Consequential tools validate inputs and ownership, then create an `AIPendingAction` record with a UUID, validated parameters, and TTL (`AI_APPROVAL_TTL_MINUTES`, default 15 min) instead of writing directly to application tables.
   - Ambiguous text replies (such as `"okay"`, `"maybe"`, or `"looks good"`) are never treated as approval.
   - Only `POST /ai/approve` (triggered by clicking the Approve button) validates ownership, conversation binding, pending status, expiration, and a one-time execution lock before calling `create_blood_request()`, `send_contact_request()`, or `close_blood_request()`.
   - `POST /ai/cancel` cancels the pending action without side effects. All tool calls, approval requests, decisions, executions, and security denials are recorded in `ai_audit_logs`.
5. **Conversation Memory & Endpoints (`app/ai/memory.py`, `app/routes/ai_chat.py`):**
   - `AIConversation` and `AIMessage` persist multi-turn history per authenticated user in Supabase PostgreSQL.
   - Endpoints: `POST /ai/chat`, `POST /ai/approve`, `POST /ai/cancel`, `GET /ai/history`, and `POST /ai/conversations/new`.

---

## 7. Security & Access Control Summary

- **CSRF Protection:** `CSRFProtect` enabled globally on all `POST` forms (`{{ csrf_token() }}` / `{{ form.hidden_tag() }}`).
- **Session Cookies:** `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`.
- **Password Storage:** Salted hashes via Werkzeug; plain-text passwords are never stored.
- **Server-Side Ownership Checks:**
  - Only `blood_req.requester_id` can close a request or send contact requests from it (`403` otherwise).
  - Only `resp.donor_user_id` can accept or decline an incoming contact request (`403` otherwise).
- **Environment Secrets:** `SECRET_KEY`, `DATABASE_URL`, and LLM API keys (`GEMMA_API_KEY` / `NVIDIA_API_KEY`) live in `.env` (excluded via `.gitignore`) and are never exposed to frontend JavaScript.
- **AI HAI Safeguards:** Every AI endpoint requires `@login_required` and CSRF (`X-CSRFToken`), enforces per-user conversation/action ownership, prevents approval replay via one-time execution locks, and logs all AI actions in `ai_audit_logs`.

---

## 8. Route & File Quick Reference

| Area | Files | Key Routes |
| :--- | :--- | :--- |
| App & Config | `run.py`, `config.py`, `app/__init__.py` | `GET /` |
| Auth | `app/routes/auth.py`, `register.html`, `login.html` | `GET/POST /register`, `GET/POST /login`, `POST /logout` |
| Donors | `app/routes/donors.py`, `app/services/donor_service.py` | `GET/POST /donor/profile`, `GET /donors/search` |
| Requests | `app/routes/requests.py`, `app/services/request_service.py` | `GET /requests`, `GET/POST /requests/new`, `GET /requests/<id>`, `POST /requests/<id>/offer`, `POST /requests/<id>/contact`, `POST /requests/<id>/close` |
| Responses | `app/routes/requests.py`, `donor_dashboard.html` | `GET /donor/responses`, `POST /responses/<id>/accept`, `POST /responses/<id>/decline` |
| Dashboard | `app/routes/dashboard.py`, `dashboard.html`, `community.html` | `GET /dashboard`, `GET /community` |
| ML Demo | `app/routes/ml_demo.py`, `app/services/ml_service.py`, `ml/train_model.py` | `GET/POST /ml-demo` |
| AI Chatbot | `app/routes/ai_chat.py`, `app/ai/*`, `ai_chatbot.html/.css/.js` | `POST /ai/chat`, `POST /ai/approve`, `POST /ai/cancel`, `GET /ai/history`, `POST /ai/conversations/new` |
| Tests & Seed | `tests/test_*.py`, `seed_demo.py`, `schema.sql` | `python -m pytest -v`, `python seed_demo.py` |
