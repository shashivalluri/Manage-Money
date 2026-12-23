import io
import os
from datetime import date, timedelta

# Configure isolated test database BEFORE importing app
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_manage_money.db"
os.environ["SECRET_KEY"] = "test-secret-key-at-least-32-characters-long"
os.environ["GEMINI_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from app.db.seed import seed_default_categories
from app.db.session import Base, SessionLocal, engine
from app.main import app


@pytest.fixture(scope="module")
def client():
    if os.path.exists("test_manage_money.db"):
        os.remove("test_manage_money.db")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    seed_default_categories(db)
    db.close()
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    if os.path.exists("test_manage_money.db"):
        try:
            os.remove("test_manage_money.db")
        except OSError:
            pass


def _auth_header(client: TestClient, email: str, password: str = "StrongPass123!"):
    r = client.post("/api/auth/register", json={"email": email, "full_name": "Test User", "password": password, "currency": "USD"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json()


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["app"] == "MANAGE MONEY"


def test_full_finance_workflow_and_isolation(client):
    headers_a, auth_a = _auth_header(client, "alice@example.com")
    headers_b, _ = _auth_header(client, "bob@example.com")

    # Fetch default categories
    inc_cats = client.get("/api/categories?type=income", headers=headers_a).json()
    exp_cats = client.get("/api/categories?type=expense", headers=headers_a).json()
    salary_id = next(c["id"] for c in inc_cats if c["name"] == "Salary")
    dining_id = next(c["id"] for c in exp_cats if c["name"] == "Food & Dining")
    groceries_id = next(c["id"] for c in exp_cats if c["name"] == "Groceries")

    today = date.today()
    month_str = today.strftime("%Y-%m")

    # 1. Income CRUD
    r_inc = client.post("/api/income", headers=headers_a, json={
        "category_id": salary_id,
        "source": "Primary Employer",
        "amount": 5000.00,
        "transaction_date": today.isoformat(),
    })
    assert r_inc.status_code == 201
    inc_id = r_inc.json()["id"]

    # User B must NOT be able to edit or delete User A's income
    assert client.put(f"/api/income/{inc_id}", headers=headers_b, json={"amount": 1}).status_code == 404
    assert client.delete(f"/api/income/{inc_id}", headers=headers_b).status_code == 404

    # 2. Budget creation (monthly $500 on Food & Dining)
    r_bud = client.post("/api/budgets", headers=headers_a, json={
        "category_id": dining_id,
        "name": "Dining Limit",
        "amount": 500.00,
        "period": "monthly",
        "month": month_str,
    })
    assert r_bud.status_code == 201

    # 3. Auto-categorization & expense creation triggering 80% budget alert (not duplicated!)
    r_pred = client.post("/api/expenses/predict-category", headers=headers_a, json={"merchant": "Starbucks Coffee"})
    assert r_pred.status_code == 200
    assert r_pred.json()["category_name"] == "Food & Dining"

    r_exp1 = client.post("/api/expenses", headers=headers_a, json={
        "merchant": "Starbucks Coffee",
        "amount": 420.00,
        "transaction_date": today.isoformat(),
    })
    assert r_exp1.status_code == 201
    assert r_exp1.json()["category_id"] == dining_id

    # Re-evaluate alerts repeatedly — must NOT create duplicate notifications!
    client.post("/api/notifications/check", headers=headers_a)
    client.post("/api/notifications/check", headers=headers_a)
    notifs = client.get("/api/notifications", headers=headers_a).json()
    budget_warnings = [n for n in notifs["items"] if n["type"] == "budget_warning"]
    assert len(budget_warnings) == 1

    # 4. User corrects category -> learns custom rule for future
    r_upd = client.put(f"/api/expenses/{r_exp1.json()['id']}", headers=headers_a, json={"category_id": groceries_id})
    assert r_upd.status_code == 200
    r_pred2 = client.post("/api/expenses/predict-category", headers=headers_a, json={"merchant": "Starbucks Coffee"})
    assert r_pred2.json()["category_id"] == groceries_id
    assert r_pred2.json()["method"] == "user_rule"

    # Re-add a dining expense to check budget & dashboard math
    client.post("/api/expenses", headers=headers_a, json={
        "category_id": dining_id,
        "merchant": "City Bistro",
        "amount": 180.00,
        "transaction_date": today.isoformat(),
    })

    # 5. Savings goal — must NOT be double-counted as an expense!
    r_goal = client.post("/api/savings", headers=headers_a, json={
        "name": "Emergency Fund",
        "category": "emergency",
        "target_amount": 10000.00,
        "current_amount": 1000.00,
        "monthly_contribution": 500.00,
    })
    assert r_goal.status_code == 201
    goal_id = r_goal.json()["id"]
    r_contrib = client.post(f"/api/savings/{goal_id}/contributions", headers=headers_a, json={
        "amount": 500.00,
        "contribution_date": today.isoformat(),
    })
    assert r_contrib.status_code == 200
    assert r_contrib.json()["current_amount"] == 1500.0

    # Verify Dashboard invariants (Decimal accurate, zero double-counting)
    dash = client.get("/api/dashboard/summary?period=month", headers=headers_a).json()
    assert dash["total_income"] == 5000.0
    assert dash["total_expenses"] == 600.0  # 420 + 180, NOT +1500 savings!
    assert dash["net_savings"] == 4400.0
    assert dash["allocated_in_goals"] == 1500.0
    assert dash["available_balance"] == 2900.0  # 4400 - 1500

    # User B's dashboard must be completely isolated ($0)
    dash_b = client.get("/api/dashboard/summary?period=month", headers=headers_b).json()
    assert dash_b["total_income"] == 0.0
    assert dash_b["total_expenses"] == 0.0

    # 6. Subscription & Loan
    r_sub = client.post("/api/subscriptions", headers=headers_a, json={
        "name": "Cloud Storage",
        "amount": 120.00,
        "billing_cycle": "annual",
        "next_payment_date": (today + timedelta(days=2)).isoformat(),
    })
    assert r_sub.status_code == 201
    assert r_sub.json()["monthly_equivalent"] == 10.0

    r_loan = client.post("/api/loans", headers=headers_a, json={
        "name": "Auto Loan",
        "lender": "Demo Bank",
        "loan_type": "auto",
        "principal_amount": 10000.00,
        "interest_rate": 0.0,
        "tenure_months": 10,
        "start_date": today.isoformat(),
    })
    assert r_loan.status_code == 201
    assert r_loan.json()["emi_amount"] == 1000.0
    r_repay = client.post(f"/api/loans/{r_loan.json()['id']}/repayments", headers=headers_a, json={
        "amount": 1000.00,
        "payment_date": today.isoformat(),
    })
    assert r_repay.status_code == 200
    assert r_repay.json()["outstanding_balance"] == 9000.0

    # 7. AI Assistant deterministic grounded reply
    r_ai = client.post("/api/assistant/chat", headers=headers_a, json={"message": "How much did I spend this month?"})
    assert r_ai.status_code == 200
    reply = r_ai.json()["assistant_message"]["content"]
    assert "600.00" in reply  # Must reflect exact DB expense total!

    # 8. Health Score
    hs = client.get("/api/analytics/health-score", headers=headers_a).json()
    assert hs["has_sufficient_data"] is True
    assert 0 <= hs["overall_score"] <= 100
    assert len(hs["components"]) == 5

    # 9. ML Analytics (add prior months so forecasting activates)
    for m_back in (1, 2, 3):
        past = today - timedelta(days=32 * m_back)
        client.post("/api/expenses", headers=headers_a, json={
            "category_id": groceries_id,
            "merchant": "Supermarket",
            "amount": 300.0 + m_back * 25.0,
            "transaction_date": past.isoformat(),
        })
    ml = client.get("/api/analytics/ml", headers=headers_a).json()
    assert ml["expense_prediction"]["has_sufficient_data"] is True
    assert ml["expense_prediction"]["next_month_estimate"] is not None

    # 10. Receipt Scanner (PDF extraction + duplicate check + manual confirm)
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf)
    pdf.drawString(72, 720, "Whole Foods Market")
    pdf.drawString(72, 700, f"Date: {today.isoformat()}")
    pdf.drawString(72, 680, "Grand Total: $84.50")
    pdf.save()
    pdf_bytes = buf.getvalue()

    r_rec1 = client.post(
        "/api/receipts/upload",
        headers=headers_a,
        files={"file": ("grocery.pdf", pdf_bytes, "application/pdf")},
    )
    assert r_rec1.status_code == 201
    rec_data = r_rec1.json()
    assert rec_data["extracted_amount"] == 84.5
    assert rec_data["status"] == "pending_review"

    # Duplicate upload detection
    r_rec_dup = client.post(
        "/api/receipts/upload",
        headers=headers_a,
        files={"file": ("grocery.pdf", pdf_bytes, "application/pdf")},
    )
    assert r_rec_dup.json()["status"] == "duplicate"

    # Confirm receipt converts it into an expense
    r_conf = client.post(f"/api/receipts/{rec_data['id']}/confirm", headers=headers_a, json={
        "merchant": "Whole Foods Market",
        "amount": 84.50,
        "transaction_date": today.isoformat(),
        "category_id": groceries_id,
    })
    assert r_conf.status_code == 200

    # 11. Report Generation (PDF, XLSX, CSV)
    for fmt in ("pdf", "xlsx", "csv"):
        r_rep = client.post("/api/reports/generate", headers=headers_a, json={
            "report_type": "monthly",
            "format": fmt,
            "date_from": (today - timedelta(days=30)).isoformat(),
            "date_to": today.isoformat(),
        })
        assert r_rep.status_code == 201
        rep_id = r_rep.json()["id"]
        dl = client.get(f"/api/reports/{rep_id}/download", headers=headers_a)
        assert dl.status_code == 200
        assert len(dl.content) > 100
        # User B cannot download User A's report
        assert client.get(f"/api/reports/{rep_id}/download", headers=headers_b).status_code == 404

    # 12. Auth token refresh & logout
    r_ref = client.post("/api/auth/refresh", json={"refresh_token": auth_a["refresh_token"]})
    assert r_ref.status_code == 200
    assert client.post("/api/auth/logout", json={"refresh_token": r_ref.json()["refresh_token"]}).status_code == 200
