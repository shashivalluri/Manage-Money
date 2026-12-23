from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from sqlalchemy.orm import Session

from app.core.exceptions import safe_percent, to_decimal
from app.models.models import (
    Category,
    CategoryRule,
    ExpenseTransaction,
    IncomeTransaction,
    SavingsGoal,
)

# Baseline keyword rules used only when a user has no custom rule or trained history match
DEFAULT_KEYWORD_MAP: Dict[str, List[str]] = {
    "Food & Dining": ["restaurant", "cafe", "coffee", "starbucks", "mcdonald", "kfc", "pizza", "burger", "swiggy", "zomato", "ubereats", "doordash", "dining", "bistro", "bakery", "diner"],
    "Groceries": ["grocery", "supermarket", "walmart", "target", "costco", "whole foods", "trader joe", "aldi", "kroger", "bigbasket", "blinkit", "instacart", "market", "mart"],
    "Transportation": ["uber", "lyft", "ola", "taxi", "metro", "bus", "train", "fuel", "gas", "shell", "exxon", "parking", "toll", "transit", "petrol", "diesel"],
    "Housing & Rent": ["rent", "landlord", "apartment", "mortgage", "property", "hoa", "lease"],
    "Utilities & Bills": ["electric", "electricity", "water", "internet", "wifi", "comcast", "verizon", "at&t", "phone", "mobile", "utility", "gas bill", "broadband"],
    "Healthcare": ["pharmacy", "cvs", "walgreens", "hospital", "clinic", "doctor", "dental", "medical", "medicine", "health", "apollo", "lab"],
    "Entertainment": ["netflix", "spotify", "hulu", "disney", "cinema", "movie", "theater", "concert", "game", "steam", "playstation", "xbox", "youtube"],
    "Shopping": ["amazon", "flipkart", "ebay", "bestbuy", "ikea", "zara", "nike", "adidas", "apple", "store", "mall", "shop", "clothing"],
    "Education": ["tuition", "coursera", "udemy", "school", "college", "university", "book", "course", "exam", "education"],
    "Travel": ["flight", "airline", "hotel", "airbnb", "booking", "expedia", "delta", "united", "marriott", "resort", "trip"],
    "Subscriptions": ["subscription", "membership", "icloud", "adobe", "notion", "openai", "chatgpt", "github", "microsoft 365", "prime"],
    "Personal Care": ["salon", "barber", "spa", "gym", "fitness", "wellness", "cosmetic", "sephora"],
    "Insurance": ["insurance", "policy", "geico", "allstate", "progressive", "premium"],
}


def predict_expense_category(
    db: Session,
    user_id: int,
    merchant: str,
    description: str = "",
) -> Tuple[Optional[int], str, float]:
    """
    Hybrid categorization:
    1. User-defined rules (highest priority, learned from corrections)
    2. Scikit-learn TF-IDF + MultinomialNB trained on user's past categorized expenses (>= 6 items, >= 2 categories)
    3. Curated keyword dictionary fallback
    4. Default 'Other Expense' category
    Returns (category_id, method, confidence).
    """
    text = f"{merchant or ''} {description or ''}".strip().lower()
    if not text:
        fallback = db.query(Category).filter(Category.user_id.is_(None), Category.name == "Other Expense").first()
        return (fallback.id if fallback else None), "fallback", 0.0

    # 1. User-defined rules (longest keyword match wins)
    rules = (
        db.query(CategoryRule)
        .filter(CategoryRule.user_id == user_id)
        .order_by(CategoryRule.match_count.desc())
        .all()
    )
    matched_rule = None
    for r in rules:
        if r.keyword.lower() in text:
            if matched_rule is None or len(r.keyword) > len(matched_rule.keyword):
                matched_rule = r
    if matched_rule:
        return matched_rule.category_id, "user_rule", 0.95

    # 2. ML model trained on user's past expenses
    hist = (
        db.query(ExpenseTransaction.merchant, ExpenseTransaction.description, ExpenseTransaction.category_id)
        .filter(ExpenseTransaction.user_id == user_id)
        .all()
    )
    unique_cats = {h.category_id for h in hist}
    if len(hist) >= 6 and len(unique_cats) >= 2:
        X = [f"{h.merchant or ''} {h.description or ''}".lower() for h in hist]
        y = [h.category_id for h in hist]
        try:
            pipe = Pipeline([
                ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1)),
                ("clf", MultinomialNB(alpha=0.5)),
            ])
            pipe.fit(X, y)
            probs = pipe.predict_proba([text])[0]
            best_idx = int(np.argmax(probs))
            confidence = float(probs[best_idx])
            if confidence >= 0.45:
                return int(pipe.classes_[best_idx]), "ml_model", round(confidence, 3)
        except Exception:
            pass

    # 3. Keyword dictionary matched against user's available expense categories
    categories = (
        db.query(Category)
        .filter(
            Category.type == "expense",
            (Category.user_id == user_id) | (Category.user_id.is_(None)),
        )
        .all()
    )
    cat_by_name = {c.name.lower(): c.id for c in categories}
    for cat_name, keywords in DEFAULT_KEYWORD_MAP.items():
        if any(kw in text for kw in keywords):
            cid = cat_by_name.get(cat_name.lower())
            if cid:
                return cid, "keyword_rule", 0.72

    other_id = cat_by_name.get("other expense")
    if other_id:
        return other_id, "fallback", 0.1
    return (categories[0].id if categories else None), "fallback", 0.05


def learn_from_correction(db: Session, user_id: int, merchant: str, new_category_id: int) -> None:
    """Persist user category correction as a lightweight rule to improve future predictions."""
    keyword = (merchant or "").strip().lower()
    if len(keyword) < 2:
        return
    # Use concise normalized merchant name (max 60 chars)
    keyword = keyword[:60]
    existing = (
        db.query(CategoryRule)
        .filter(CategoryRule.user_id == user_id, CategoryRule.keyword == keyword)
        .first()
    )
    if existing:
        existing.category_id = new_category_id
        existing.match_count += 1
    else:
        db.add(
            CategoryRule(
                user_id=user_id,
                keyword=keyword,
                category_id=new_category_id,
                match_count=1,
            )
        )
    db.commit()


def check_transaction_anomaly(
    db: Session,
    user_id: int,
    amount: Decimal,
    category_id: int,
    exclude_expense_id: Optional[int] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Detect whether a single expense is unusual relative to user history in the same category
    (or overall if insufficient category history). Uses IQR / robust z-score explanation.
    """
    amt = float(to_decimal(amount))
    q = db.query(ExpenseTransaction.amount).filter(
        ExpenseTransaction.user_id == user_id,
        ExpenseTransaction.category_id == category_id,
    )
    if exclude_expense_id:
        q = q.filter(ExpenseTransaction.id != exclude_expense_id)
    cat_amounts = [float(r[0]) for r in q.all()]

    scope = "this category"
    if len(cat_amounts) < 5:
        q_all = db.query(ExpenseTransaction.amount).filter(ExpenseTransaction.user_id == user_id)
        if exclude_expense_id:
            q_all = q_all.filter(ExpenseTransaction.id != exclude_expense_id)
        cat_amounts = [float(r[0]) for r in q_all.all()]
        scope = "your overall spending"

    if len(cat_amounts) < 5:
        return False, None

    arr = np.array(cat_amounts, dtype=float)
    median = float(np.median(arr))
    q1, q3 = np.percentile(arr, [25, 75])
    iqr = q3 - q1
    mean = float(np.mean(arr))
    std = float(np.std(arr))

    upper_iqr = q3 + 2.5 * iqr if iqr > 0 else median * 3.0
    if amt > max(upper_iqr, median * 2.5) and (std == 0 or amt > mean + 2.0 * std):
        ratio = amt / median if median > 0 else 0
        return (
            True,
            f"Amount ({amt:,.2f}) is {ratio:.1f}x higher than your median in {scope} ({median:,.2f}).",
        )
    return False, None


def get_ml_analytics(db: Session, user_id: int) -> dict:
    """Complete ML & predictive analytics summary backed by actual DB transactions."""
    today = date.today()
    expenses = (
        db.query(ExpenseTransaction)
        .filter(ExpenseTransaction.user_id == user_id)
        .order_by(ExpenseTransaction.transaction_date.asc())
        .all()
    )
    incomes = (
        db.query(IncomeTransaction)
        .filter(IncomeTransaction.user_id == user_id)
        .order_by(IncomeTransaction.transaction_date.asc())
        .all()
    )

    # Monthly aggregation via Pandas
    exp_records = [
        {
            "date": e.transaction_date,
            "month": e.transaction_date.strftime("%Y-%m"),
            "amount": float(to_decimal(e.amount)),
            "category": e.category.name if e.category else "Other",
            "merchant": e.merchant,
            "id": e.id,
        }
        for e in expenses
    ]
    inc_records = [
        {
            "date": i.transaction_date,
            "month": i.transaction_date.strftime("%Y-%m"),
            "amount": float(to_decimal(i.amount)),
        }
        for i in incomes
    ]

    # ---------- A. Expense Prediction ----------
    monthly_exp_map: Dict[str, float] = defaultdict(float)
    for r in exp_records:
        monthly_exp_map[r["month"]] += r["amount"]
    monthly_inc_map: Dict[str, float] = defaultdict(float)
    for r in inc_records:
        monthly_inc_map[r["month"]] += r["amount"]

    all_months = sorted(set(list(monthly_exp_map.keys()) + list(monthly_inc_map.keys())))
    exp_months = sorted(monthly_exp_map.keys())

    prediction_result = {
        "has_sufficient_data": False,
        "model_used": "none",
        "historical_months": len(exp_months),
        "message": "Record expenses across at least 3 distinct months to generate reliable ML expense forecasts.",
        "series": [],
        "next_month_estimate": None,
        "confidence_band": None,
    }

    if len(exp_months) >= 3:
        df_m = pd.DataFrame({
            "month": exp_months,
            "actual": [monthly_exp_map[m] for m in exp_months],
        })
        df_m["t"] = np.arange(len(df_m), dtype=float)
        X = df_m[["t"]].values
        y = df_m["actual"].values

        model = Ridge(alpha=1.0)
        model.fit(X, y)
        preds = np.maximum(0.0, model.predict(X))
        residuals = y - preds
        std_err = float(np.std(residuals)) if len(residuals) > 1 else float(np.std(y) * 0.15)

        series = []
        for idx, row in df_m.iterrows():
            series.append({
                "month": row["month"],
                "actual": round(float(row["actual"]), 2),
                "predicted": round(float(preds[idx]), 2),
                "is_forecast": False,
            })

        # Forecast next 3 months
        last_y, last_m = int(exp_months[-1][:4]), int(exp_months[-1][5:7])
        forecast_points = []
        for step in range(1, 4):
            ny = last_y + (last_m - 1 + step) // 12
            nm = (last_m - 1 + step) % 12 + 1
            f_month = f"{ny:04d}-{nm:02d}"
            t_val = float(len(df_m) - 1 + step)
            est = float(max(0.0, model.predict([[t_val]])[0]))
            low = float(max(0.0, est - 1.28 * std_err))
            high = float(est + 1.28 * std_err)
            pt = {
                "month": f_month,
                "actual": None,
                "predicted": round(est, 2),
                "lower_bound": round(low, 2),
                "upper_bound": round(high, 2),
                "is_forecast": True,
            }
            series.append(pt)
            forecast_points.append(pt)

        slope = float(model.coef_[0])
        trend = "increasing" if slope > 20 else ("decreasing" if slope < -20 else "stable")
        prediction_result = {
            "has_sufficient_data": True,
            "model_used": "Ridge Linear Trend Regression (scikit-learn)",
            "historical_months": len(exp_months),
            "trend": trend,
            "monthly_slope": round(slope, 2),
            "message": f"Forecast computed from {len(exp_months)} months of actual expense history. Shaded values are estimates, not guarantees.",
            "series": series,
            "next_month_estimate": forecast_points[0]["predicted"],
            "confidence_band": {
                "low": forecast_points[0]["lower_bound"],
                "high": forecast_points[0]["upper_bound"],
                "note": "Approximate 80% prediction interval based on historical residual standard deviation.",
            },
        }

    # ---------- B. Spending Pattern Analysis ----------
    high_spending_categories = []
    changing_habits = []
    recurring_patterns = []

    if exp_records:
        df_e = pd.DataFrame(exp_records)
        cat_sum = df_e.groupby("category")["amount"].agg(["sum", "count", "mean"]).sort_values("sum", ascending=False)
        total_amt = float(df_e["amount"].sum())
        for cat_name, row in cat_sum.head(6).iterrows():
            high_spending_categories.append({
                "category": str(cat_name),
                "total": round(float(row["sum"]), 2),
                "count": int(row["count"]),
                "average": round(float(row["mean"]), 2),
                "share_percent": round((float(row["sum"]) / total_amt * 100.0) if total_amt > 0 else 0.0, 2),
            })

        # Compare last 30 days vs prior 30 days
        d30 = today - timedelta(days=30)
        d60 = today - timedelta(days=60)
        recent = df_e[df_e["date"] >= d30].groupby("category")["amount"].sum()
        prior = df_e[(df_e["date"] >= d60) & (df_e["date"] < d30)].groupby("category")["amount"].sum()
        for cat_name in set(recent.index).union(set(prior.index)):
            r_val = float(recent.get(cat_name, 0.0))
            p_val = float(prior.get(cat_name, 0.0))
            if p_val > 0:
                chg = ((r_val - p_val) / p_val) * 100.0
                if abs(chg) >= 15.0:
                    changing_habits.append({
                        "category": str(cat_name),
                        "last_30_days": round(r_val, 2),
                        "prior_30_days": round(p_val, 2),
                        "change_percent": round(chg, 1),
                        "direction": "up" if chg > 0 else "down",
                    })
        changing_habits.sort(key=lambda x: abs(x["change_percent"]), reverse=True)

        # Detect recurring merchants (>= 2 transactions with consistent amounts)
        merch_groups = df_e.groupby(df_e["merchant"].str.lower().str.strip())
        for merch, grp in merch_groups:
            if len(grp) >= 2:
                amts = grp["amount"].values
                mean_a = float(np.mean(amts))
                cv = float(np.std(amts) / mean_a) if mean_a > 0 else 1.0
                if cv <= 0.15:
                    recurring_patterns.append({
                        "merchant": str(grp["merchant"].iloc[0]),
                        "occurrences": int(len(grp)),
                        "average_amount": round(mean_a, 2),
                        "last_date": str(grp["date"].max()),
                        "category": str(grp["category"].iloc[-1]),
                    })
        recurring_patterns.sort(key=lambda x: x["average_amount"], reverse=True)

    # ---------- C. Anomaly Detection (IsolationForest + Explanation) ----------
    anomalies = []
    if len(exp_records) >= 10:
        df_a = pd.DataFrame(exp_records)
        amounts = df_a[["amount"]].values
        try:
            iso = IsolationForest(contamination=min(0.1, 3 / len(df_a)), random_state=42)
            preds = iso.fit_predict(amounts)
            df_a["iso_flag"] = preds == -1
            global_median = float(df_a["amount"].median())
            cat_medians = df_a.groupby("category")["amount"].median().to_dict()

            flagged_df = df_a[df_a["iso_flag"]].sort_values("amount", ascending=False).head(10)
            for _, row in flagged_df.iterrows():
                c_med = float(cat_medians.get(row["category"], global_median))
                ref = c_med if c_med > 0 else global_median
                ratio = row["amount"] / ref if ref > 0 else 0
                reason = (
                    f"IsolationForest flagged this {row['amount']:,.2f} transaction as an outlier "
                    f"({ratio:.1f}x the median {row['category']} spend of {ref:,.2f})."
                )
                anomalies.append({
                    "id": int(row["id"]),
                    "merchant": str(row["merchant"]),
                    "category": str(row["category"]),
                    "amount": round(float(row["amount"]), 2),
                    "date": str(row["date"]),
                    "reason": reason,
                })
        except Exception:
            pass
    else:
        for e in expenses:
            if e.is_anomaly:
                anomalies.append({
                    "id": e.id,
                    "merchant": e.merchant,
                    "category": e.category.name if e.category else "Other",
                    "amount": float(to_decimal(e.amount)),
                    "date": e.transaction_date.isoformat(),
                    "reason": e.anomaly_reason or "Flagged as unusual relative to history.",
                })

    # ---------- D. Savings Prediction ----------
    goals = db.query(SavingsGoal).filter(SavingsGoal.user_id == user_id, SavingsGoal.status == "active").all()
    avg_monthly_savings = None
    uncertainty_note = "Insufficient multi-month data to calculate savings variance."
    savings_goal_projections = []

    if len(all_months) >= 2:
        net_series = [monthly_inc_map.get(m, 0.0) - monthly_exp_map.get(m, 0.0) for m in all_months]
        avg_monthly_savings = round(float(np.mean(net_series)), 2)
        std_sav = float(np.std(net_series))
        uncertainty_note = (
            f"Based on {len(all_months)} month(s) of recorded cashflow. Monthly net savings fluctuates by approx. ±{std_sav:,.2f} (1 std dev)."
        )
    elif len(all_months) == 1:
        m0 = all_months[0]
        avg_monthly_savings = round(float(monthly_inc_map.get(m0, 0.0) - monthly_exp_map.get(m0, 0.0)), 2)
        uncertainty_note = "Only 1 month of data available; projection uncertainty is high."

    for g in goals:
        rem = to_decimal(g.target_amount) - to_decimal(g.current_amount)
        contrib = to_decimal(g.monthly_contribution)
        est_date = None
        basis = "goal_monthly_contribution"
        if rem <= Decimal("0.00"):
            est_date = today.isoformat()
        elif contrib > Decimal("0.00"):
            months = int((rem / contrib).to_integral_value(rounding="ROUND_CEILING"))
            est_date = (today + timedelta(days=min(months, 360) * 30)).isoformat()
        elif avg_monthly_savings and avg_monthly_savings > 0:
            basis = "historical_avg_savings"
            months = int(np.ceil(float(rem) / avg_monthly_savings))
            est_date = (today + timedelta(days=min(months, 360) * 30)).isoformat()
        savings_goal_projections.append({
            "goal_id": g.id,
            "name": g.name,
            "remaining": float(max(Decimal("0.00"), rem)),
            "monthly_contribution": float(contrib),
            "estimated_completion_date": est_date,
            "basis": basis,
        })

    return {
        "expense_prediction": prediction_result,
        "spending_patterns": {
            "high_spending_categories": high_spending_categories,
            "changing_habits": changing_habits[:6],
            "recurring_patterns": recurring_patterns[:8],
        },
        "anomaly_detection": {
            "method": "IsolationForest + IQR/Median Ratio" if len(exp_records) >= 10 else "Category IQR/Median Rule",
            "total_transactions_analyzed": len(exp_records),
            "minimum_recommended": 10,
            "anomalies": anomalies,
        },
        "savings_prediction": {
            "average_monthly_net_savings": avg_monthly_savings,
            "uncertainty_note": uncertainty_note,
            "goal_projections": savings_goal_projections,
        },
    }
