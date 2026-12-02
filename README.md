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
- The included Decision Tree Classifier (`/ml-demo`) is an **academic demonstration using synthetic data** and does not affect donor search results or medical decisions.

---

## Tech Stack

- **Frontend:** HTML5, CSS3, Vanilla JavaScript (Flask Jinja2 templates)
- **Backend:** Python 3, Flask, Flask-Login, Flask-WTF (CSRF), Werkzeug password hashing
- **Database:** Supabase PostgreSQL via Flask-SQLAlchemy + Psycopg 3 (`psycopg[binary]`)
- **ML Demonstration:** pandas, NumPy, scikit-learn (`DecisionTreeClassifier`), joblib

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
```
> **Note:** If `DATABASE_URL` is omitted during local testing, `config.py` falls back to a local SQLite database in `instance/local_dev.db`. You can also inspect `schema.sql` for the PostgreSQL table definitions.

### 3. Train the synthetic Decision Tree model
```bash
python -m ml.train_model
python -m ml.evaluate_model
```

### 4. (Optional) Seed fictional demo accounts
```bash
python seed_demo.py
```
Fictional demo credentials:
- **Requester A:** `requester.a@demo.local` / `DemoPass123!`
- **Donor B:** `donor.b@demo.local` / `DemoPass123!`

### 5. Run the Flask application
```bash
python run.py
```
Open `http://127.0.0.1:5000` in your browser.

### 6. Run automated tests
```bash
python -m pytest -v
```
