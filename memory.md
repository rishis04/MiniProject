# Project Memory — AI-Based Blood Donor Finder & Community Support Platform

**Last Updated:** 2026-12-01  
**Workspace:** `/Users/rishis/Desktop/MiniProject1`  
**Status:** Phases 1–8 of the working prototype implemented and verified locally.

---

## 1. Project Identity & Safety Boundaries

- **Project:** CSE Mini Project (Batch B-14, Sri Krishna Institute of Technology)
- **Purpose:** Consent-based voluntary blood donor contact directory, request tracking, non-monetary community recognition, and an isolated academic Decision Tree ML demonstration.
- **Safety & Scope Rules Enforced:**
  - Identifies **potential voluntary contacts only**; does not verify medical eligibility, blood compatibility, or guarantee donation.
  - Private contact details (email, exact street address) are never exposed in public donor search results.
  - Non-monetary recognition only (points/badges for platform participation, never conditional on donating).
  - Decision Tree ML demo uses synthetic data only and never alters donor search results or request workflows.

---

## 2. Tech Stack & Environment

- **Backend:** Python 3.13.9, Flask 3.1.0, Flask-SQLAlchemy 3.1.1, Flask-Login 0.6.3, Flask-WTF 1.2.2 (CSRFProtect), Werkzeug password hashing
- **Database Driver:** `psycopg[binary]` 3.2.6 (`postgresql+psycopg://`)
- **ML Stack:** pandas 2.2.3, numpy 2.2.3, scikit-learn 1.6.1, joblib 1.4.2
- **Testing:** pytest 8.3.5
- **Virtual Environment:** `.venv/` created and dependencies installed from `requirements.txt`.

---

## 3. Files Created

### Core Configuration & Entry Points
- `config.py` — `Config` (normalizes `DATABASE_URL` to `postgresql+psycopg://`, falls back to `instance/local_dev.db` if `DATABASE_URL` is unset) and `TestConfig` (in-memory SQLite, CSRF disabled for tests).
- `run.py` — Flask entry point (`create_app()`).
- `requirements.txt` — pinned Python dependencies.
- `.env.example` — placeholder `SECRET_KEY` and `DATABASE_URL` (`postgresql+psycopg://...`).
- `.gitignore` — excludes `.env`, `.venv/`, `__pycache__/`, `instance/`, `*.db`, `.pytest_cache/`.
- `schema.sql` — Supabase PostgreSQL DDL for all 5 tables, foreign keys, unique constraints, and indexes.
- `seed_demo.py` — seeds fictional demo accounts (`requester.a@demo.local`, `donor.b@demo.local`, `donor.c@demo.local` with password `DemoPass123!`).
- `README.md` — local setup, Supabase configuration, ML training, seeding, and test instructions.

### Application Package (`app/`)
- `app/__init__.py` — `create_app()`, initializes `db`, `login_manager`, `csrf`, registers all 6 blueprints, calls `db.create_all()`.
- `app/models.py` — SQLAlchemy models:
  - `User` (`users`)
  - `DonorProfile` (`donor_profiles`, indexed on `blood_group, city, is_searchable`)
  - `BloodRequest` (`blood_requests`, indexed on `status, city`)
  - `RequestResponse` (`request_responses`, unique constraint `uq_request_donor` on `(request_id, donor_user_id)`)
  - `CommunityActivity` (`community_activities`)
- `app/services/donor_service.py` — `upsert_donor_profile()` (awards `"Profile completed"` points once), `search_opted_in_donors()` (filters only `is_searchable=True`).
- `app/services/request_service.py` — `create_blood_request()`, `close_blood_request()` (owner-only, cancels pending responses), `send_contact_request()` (owner-only, prevents duplicates/self/closed/opted-out), `respond_to_contact_request()` (intended-donor-only, updates request to `In Progress` on accept, awards participation points).
- `app/services/ml_service.py` — `load_model()`, `load_metrics()`, `predict_illustrative_response()`.
- `app/routes/main.py` — `GET /`.
- `app/routes/auth.py` — `GET/POST /register`, `GET/POST /login`, `POST /logout`.
- `app/routes/donors.py` — `GET/POST /donor/profile`, `GET /donors/search`.
- `app/routes/requests.py` — `GET/POST /requests/new`, `GET /requests/<id>`, `POST /requests/<id>/close`, `POST /requests/<id>/contact`, `GET /donor/responses`, `POST /responses/<id>/accept`, `POST /responses/<id>/decline`.
- `app/routes/dashboard.py` — `GET /dashboard`, `GET /community`, `compute_badges()`.
- `app/routes/ml_demo.py` — `GET/POST /ml-demo`.

### Frontend Templates & Static Assets
- `app/templates/base.html` — persistent safety notice banner, responsive navbar, flash messages.
- `app/templates/index.html` — landing page with workflow summary and scope/safety statement.
- `app/templates/register.html`, `app/templates/login.html`
- `app/templates/donor_profile.html`, `app/templates/donor_search.html`
- `app/templates/create_request.html`, `app/templates/requester_dashboard.html`, `app/templates/donor_dashboard.html`
- `app/templates/dashboard.html`, `app/templates/community.html`, `app/templates/ml_demo.html`
- `app/static/css/style.css`, `app/static/js/app.js`

### Machine Learning (`ml/`)
- `ml/train_model.py` — generates `ml/data/synthetic_response_data.csv` (324 rows), trains `OneHotEncoder` + `DecisionTreeClassifier(max_depth=4, random_state=42)` on a 75/25 stratified split, saves `ml/saved_model/response_model.joblib` and `ml/saved_model/metrics.json`.
- `ml/evaluate_model.py` — evaluates saved pipeline on the held-out test split.

### Automated Tests (`tests/`)
- `tests/conftest.py`
- `tests/test_auth.py` (5 tests)
- `tests/test_donors.py` (2 tests)
- `tests/test_requests.py` (1 test)
- `tests/test_responses.py` (1 test)
- `tests/test_ml_demo.py` (1 test)

---

## 4. Verification Results (Observed)

- **`python -m ml.train_model` & `python -m ml.evaluate_model`:**
  - Dataset: 324 synthetic rows (`243` train / `81` test).
  - Test Accuracy: `0.9753`, Precision (`Yes`): `0.9524`, Recall (`Yes`): `1.0`.
  - Confusion Matrix (`['No', 'Yes']`): `[[39, 2], [0, 40]]`.
- **`python -m pytest -v`:**
  - **10/10 tests passed** (using `TestConfig` in-memory SQLite).
- **`python seed_demo.py`:**
  - Seeded fictional demo records into `instance/local_dev.db` cleanly.

---

## 5. Pending / Next Steps

- Create `.env` from `.env.example` with the team's Supabase PostgreSQL `DATABASE_URL` (`postgresql+psycopg://...`) and a strong `SECRET_KEY`.
- Run `python run.py` and verify the live UI flow against Supabase PostgreSQL.
