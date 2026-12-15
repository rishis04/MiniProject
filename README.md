# AI-Based Blood Donor Finder and Community Support Platform

**CSE Mini Project — Batch B-14**  
**Institution:** Sri Krishna Institute of Technology  
**Team:** Rishi S, Priyanshu Dubey, Shreyas M, Preetham Gowda R D  
**Guide:** Ms. Supriya G Dongare  

---

## Important Safety & Scope Notice

- This platform identifies **potential voluntary contacts only**.
- It does **not** guarantee donor availability, medical eligibility, blood compatibility, or a successful donation.
- It is **not** an emergency medical service or blood-bank inventory system.
- The included Decision Tree Classifier (`/ml-demo`) is an **academic demonstration using synthetic training data** and does not affect donor search results or medical decisions.

---

## Tech Stack

- **Frontend:** HTML5, CSS3, Vanilla JavaScript (Flask Jinja2 templates)
- **Backend:** Python 3, Flask, Flask-Login, Flask-WTF (CSRF), Werkzeug password hashing (`generate_password_hash` / `check_password_hash`)
- **Database:** Supabase PostgreSQL via Flask-SQLAlchemy + Psycopg 3 (`psycopg[binary]`)
- **AI Assistant (HAI):** LangChain, LangGraph (`StateGraph` + `interrupt()` human-approval checkpoints), OpenAI-compatible LLM (`GEMMA_*` / `NVIDIA_*`)
- **ML Demonstration:** pandas, NumPy, scikit-learn (`DecisionTreeClassifier`), joblib

---

## Implemented Features & Routes

- **Authentication (`/register`, `/login`, `/logout`):** Account creation with consent timestamping, unique email validation, Werkzeug password hashing, and Flask-Login session protection.
- **Donor Profile & Opt-In Search (`/donor/profile`, `/donors/search`):** Supports all 8 blood groups, stated availability (`Available` / `Unavailable` / `Unspecified`), explicit `is_searchable` opt-in, and directory filtering by blood group, city, and availability without exposing private emails or addresses.
- **Blood Requests & Shared Feed (`/requests/new`, `/requests`, `/requests/<id>`):** Users can create blood requests, browse all active (`Open` / `In Progress`) requests posted by any user, filter by blood group/city/urgency, offer to be contacted (`POST /requests/<id>/offer`), and close their own requests (`POST /requests/<id>/close`).
- **Contact Requests & Consent-Based Email Reveal (`/donor/responses`, `/responses/<id>/accept`, `/responses/<id>/decline`):** Requesters can send contact requests to opted-in donors (with duplicate prevention). Once a donor accepts a request (or offers to be contacted), the requester's email is revealed to that donor so they can coordinate directly.
- **Dashboard & Community Recognition (`/dashboard`, `/community`):** Tracks open/closed requests, incoming contact requests, and non-monetary participation points/badges (`Volunteer Profile Registered`, `Community Responder`, `Active Helper`).
- **Decision Tree ML Demo (`/ml-demo`):** Combines the logged-in user's recorded response history with synthetic request parameters to display illustrative acceptance/decline percentages, confusion matrix, classification report, and Decision Tree rules.
- **AI-Powered HAI Chatbot (`/ai/chat`, `/ai/approve`, `/ai/cancel`, `/ai/history`):** Floating bottom-right assistant on authenticated pages powered by LangChain & LangGraph. Supports natural-language donor search (`search_donors`), request status/responses (`get_request_status`, `get_open_requests`, `get_donor_responses`), platform guidelines (`get_platform_guidelines`), and human-approved operations (`create_blood_request`, `send_contact_request`, `close_blood_request`) backed by server-enforced pending actions and `ai_audit_logs`. See [full.md](full.md) for the complete architecture.

---

## Local Setup & Run Instructions

### 1. Create and activate virtual environment
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment variables (Supabase PostgreSQL)
Copy `.env.example` to `.env` and fill in your `SECRET_KEY` and Supabase PostgreSQL `DATABASE_URL`:
```bash
cp .env.example .env
```
In `.env`:
```env
SECRET_KEY=your-long-random-secret-key
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE

# AI Assistant (OpenAI-compatible provider: GEMMA_* or NVIDIA_*)
GEMMA_API_KEY=your-api-key
GEMMA_BASE_URL=https://openrouter.ai/api/v1
GEMMA_MODEL=google/gemma-4-26b-a4b
AI_APPROVAL_TTL_MINUTES=15
```
> **Note:** If `DATABASE_URL` is omitted during local testing, `config.py` falls back to a local SQLite database in `instance/local_dev.db`. You can also inspect `schema.sql` for the PostgreSQL table definitions.

### 3. Train the synthetic Decision Tree model
```bash
python -m ml.train_model
python -m ml.evaluate_model
```

### 4. (Optional) Seed fictional demo accounts & donor profiles
```bash
python seed_demo.py
```
This seeds `requester.a@demo.local` and 18 fictional donor profiles (17 opted in across all 8 blood groups and Bengaluru, Mysuru, Mangaluru, and Hubballi, plus 1 opted out). Default demo password: `DemoPass123!`.

### 5. Run the Flask application
```bash
source .venv/bin/activate
python run.py
```
`run.py` defaults to port `5001` (to avoid macOS AirPlay Receiver on port `5000`; override with `PORT=<port>`).  
Open **http://127.0.0.1:5001** in your browser.

### 6. Run automated tests
```bash
python -m pytest -v
```
