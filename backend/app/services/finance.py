import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.exceptions import safe_percent, to_decimal
from app.models.models import (
    Budget,
    Category,
    ExpenseTransaction,
    IncomeTransaction,
    Loan,
    SavingsGoal,
    Subscription,
    UserProfile,
)
from app.services.notifications import month_bounds


def subscription_monthly_equivalent(amount: Decimal, billing_cycle: str) -> Decimal:
    amt = to_decimal(amount)
    if billing_cycle == "weekly":
        return to_decimal(amt * Decimal("52") / Decimal("12"))
    if billing_cycle == "quarterly":
        return to_decimal(amt / Decimal("3"))
    if billing_cycle == "annual":
        return to_decimal(amt / Decimal("12"))
    return amt


def estimate_goal_completion(
    target_amount: Decimal,
    current_amount: Decimal,
    monthly_contribution: Decimal,
) -> Optional[date]:
    remaining = to_decimal(target_amount) - to_decimal(current_amount)
    if remaining <= Decimal("0.00"):
        return date.today()
    contrib = to_decimal(monthly_contribution)
    if contrib <= Decimal("0.00"):
        return None
    months_needed = int((remaining / contrib).to_integral_value(rounding="ROUND_CEILING"))
    months_needed = min(months_needed, 600)
    today = date.today()
    y = today.year + (today.month - 1 + months_needed) // 12
    m = (today.month - 1 + months_needed) % 12 + 1
    d = min(today.day, calendar.monthrange(y, m)[1])
    return date(y, m, d)


def calculate_emi(principal: Decimal, annual_rate_pct: Decimal, tenure_months: int) -> Decimal:
    p = float(to_decimal(principal))
    n = max(1, int(tenure_months))
    r = float(annual_rate_pct) / 100.0 / 12.0
    if r <= 0:
        return to_decimal(Decimal(str(p / n)))
    emi = p * r * ((1 + r) ** n) / (((1 + r) ** n) - 1)
    return to_decimal(Decimal(str(round(emi, 2))))


def get_budget_details(db: Session, user_id: int, month_filter: Optional[str] = None) -> List[dict]:
    query = db.query(Budget).filter(Budget.user_id == user_id)
    if month_filter:
        query = query.filter(Budget.month == month_filter)
    budgets = query.order_by(Budget.month.desc(), Budget.id.desc()).all()

    results = []
    for b in budgets:
        start, end = month_bounds(b.month)
        exp_q = db.query(func.coalesce(func.sum(ExpenseTransaction.amount), 0)).filter(
            ExpenseTransaction.user_id == user_id,
            ExpenseTransaction.transaction_date >= start,
            ExpenseTransaction.transaction_date <= end,
        )
        if b.category_id is not None:
            exp_q = exp_q.filter(ExpenseTransaction.category_id == b.category_id)
        spent = to_decimal(exp_q.scalar())
        limit_amt = to_decimal(b.amount)
        remaining = to_decimal(limit_amt - spent)
        pct = safe_percent(spent, limit_amt)

        if pct >= Decimal("100.00"):
            status_str = "exceeded"
        elif pct >= Decimal("80.00"):
            status_str = "approaching"
        else:
            status_str = "safe"

        # Historical average suggestion over prior 3 months
        suggested_amount = None
        suggestion_note = None
        hist_start = start - timedelta(days=92)
        hist_end = start - timedelta(days=1)
        hist_q = db.query(func.coalesce(func.sum(ExpenseTransaction.amount), 0)).filter(
            ExpenseTransaction.user_id == user_id,
            ExpenseTransaction.transaction_date >= hist_start,
            ExpenseTransaction.transaction_date <= hist_end,
        )
        if b.category_id is not None:
            hist_q = hist_q.filter(ExpenseTransaction.category_id == b.category_id)
        hist_total = to_decimal(hist_q.scalar())
        if hist_total > Decimal("0.00"):
            hist_avg = to_decimal(hist_total / Decimal("3"))
            if abs(hist_avg - limit_amt) / limit_amt > Decimal("0.15"):
                suggested_amount = to_decimal(hist_avg * Decimal("1.10"))
                if hist_avg > limit_amt:
                    suggestion_note = (
                        f"3-month avg spending is {hist_avg:,.2f}, above this limit. Consider adjusting to ~{suggested_amount:,.2f}."
                    )
                else:
                    suggestion_note = (
                        f"3-month avg spending is {hist_avg:,.2f}. You may be able to lower this limit to ~{suggested_amount:,.2f} and save the difference."
                    )

        results.append(
            {
                "id": b.id,
                "category_id": b.category_id,
                "category_name": b.category.name if b.category else "Overall",
                "category_color": b.category.color if b.category else "#059669",
                "name": b.name,
                "amount": limit_amt,
                "spent": spent,
                "remaining": remaining,
                "utilization_percent": pct,
                "status": status_str,
                "period": b.period,
                "month": b.month,
                "suggested_amount": suggested_amount,
                "suggestion_note": suggestion_note,
            }
        )
    return results


def get_dashboard_summary(
    db: Session,
    user_id: int,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    period: str = "month",
) -> dict:
    today = date.today()
    if date_from is None or date_to is None:
        if period == "year":
            date_from = date(today.year, 1, 1)
            date_to = date(today.year, 12, 31)
        elif period == "all":
            date_from = date(2000, 1, 1)
            date_to = date(2100, 12, 31)
        else:
            date_from = date(today.year, today.month, 1)
            last_day = calendar.monthrange(today.year, today.month)[1]
            date_to = date(today.year, today.month, last_day)

    total_income = to_decimal(
        db.query(func.coalesce(func.sum(IncomeTransaction.amount), 0))
        .filter(
            IncomeTransaction.user_id == user_id,
            IncomeTransaction.transaction_date >= date_from,
            IncomeTransaction.transaction_date <= date_to,
        )
        .scalar()
    )
    total_expenses = to_decimal(
        db.query(func.coalesce(func.sum(ExpenseTransaction.amount), 0))
        .filter(
            ExpenseTransaction.user_id == user_id,
            ExpenseTransaction.transaction_date >= date_from,
            ExpenseTransaction.transaction_date <= date_to,
        )
        .scalar()
    )

    # All-time cash balance (deterministic income - expenses)
    all_income = to_decimal(
        db.query(func.coalesce(func.sum(IncomeTransaction.amount), 0))
        .filter(IncomeTransaction.user_id == user_id)
        .scalar()
    )
    all_expenses = to_decimal(
        db.query(func.coalesce(func.sum(ExpenseTransaction.amount), 0))
        .filter(ExpenseTransaction.user_id == user_id)
        .scalar()
    )
    net_savings = to_decimal(total_income - total_expenses)
    savings_rate = safe_percent(net_savings, total_income) if net_savings > Decimal("0.00") else Decimal("0.00")

    # Savings goals (tracked separately — never double-counted as expenses!)
    goals = db.query(SavingsGoal).filter(SavingsGoal.user_id == user_id).all()
    total_goal_target = to_decimal(sum((to_decimal(g.target_amount) for g in goals), Decimal("0.00")))
    total_goal_saved = to_decimal(sum((to_decimal(g.current_amount) for g in goals), Decimal("0.00")))
    total_cash_balance = to_decimal(all_income - all_expenses)
    available_balance = to_decimal(total_cash_balance - total_goal_saved)

    # Current month budget utilization
    current_month = today.strftime("%Y-%m")
    budget_items = get_budget_details(db, user_id, month_filter=current_month)
    overall_budget = next((b for b in budget_items if b["category_id"] is None), None)
    if overall_budget:
        budget_limit = overall_budget["amount"]
        budget_spent = overall_budget["spent"]
    else:
        budget_limit = to_decimal(sum((b["amount"] for b in budget_items), Decimal("0.00")))
        budget_spent = to_decimal(sum((b["spent"] for b in budget_items), Decimal("0.00")))
    budget_utilization = safe_percent(budget_spent, budget_limit)

    # Spending distribution by category
    cat_rows = (
        db.query(
            Category.id,
            Category.name,
            Category.color,
            func.coalesce(func.sum(ExpenseTransaction.amount), 0).label("total"),
            func.count(ExpenseTransaction.id).label("tx_count"),
        )
        .join(ExpenseTransaction, ExpenseTransaction.category_id == Category.id)
        .filter(
            ExpenseTransaction.user_id == user_id,
            ExpenseTransaction.transaction_date >= date_from,
            ExpenseTransaction.transaction_date <= date_to,
        )
        .group_by(Category.id, Category.name, Category.color)
        .order_by(func.sum(ExpenseTransaction.amount).desc())
        .all()
    )
    spending_distribution = [
        {
            "category_id": r.id,
            "name": r.name,
            "color": r.color,
            "amount": float(to_decimal(r.total)),
            "count": int(r.tx_count),
            "percentage": float(safe_percent(to_decimal(r.total), total_expenses)),
        }
        for r in cat_rows
    ]

    # Monthly Income vs Expenses trend (last 6 months or 12 months if period=year)
    months_count = 12 if period == "year" else 6
    month_keys = []
    y, m = today.year, today.month
    for _ in range(months_count):
        month_keys.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    month_keys.reverse()

    range_start, _ = month_bounds(month_keys[0])
    inc_rows = (
        db.query(IncomeTransaction.transaction_date, IncomeTransaction.amount)
        .filter(
            IncomeTransaction.user_id == user_id,
            IncomeTransaction.transaction_date >= range_start,
        )
        .all()
    )
    exp_rows = (
        db.query(ExpenseTransaction.transaction_date, ExpenseTransaction.amount)
        .filter(
            ExpenseTransaction.user_id == user_id,
            ExpenseTransaction.transaction_date >= range_start,
        )
        .all()
    )
    inc_by_m: Dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    exp_by_m: Dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for d_val, amt in inc_rows:
        inc_by_m[d_val.strftime("%Y-%m")] += to_decimal(amt)
    for d_val, amt in exp_rows:
        exp_by_m[d_val.strftime("%Y-%m")] += to_decimal(amt)

    monthly_trend = []
    for mk in month_keys:
        inc = to_decimal(inc_by_m[mk])
        exp = to_decimal(exp_by_m[mk])
        sav = to_decimal(inc - exp)
        dt = date(int(mk[:4]), int(mk[5:7]), 1)
        monthly_trend.append(
            {
                "month": mk,
                "label": dt.strftime("%b %y"),
                "income": float(inc),
                "expenses": float(exp),
                "savings": float(sav),
            }
        )

    # Recent transactions (unified latest 8)
    recent_inc = (
        db.query(IncomeTransaction)
        .filter(IncomeTransaction.user_id == user_id)
        .order_by(IncomeTransaction.transaction_date.desc(), IncomeTransaction.id.desc())
        .limit(8)
        .all()
    )
    recent_exp = (
        db.query(ExpenseTransaction)
        .filter(ExpenseTransaction.user_id == user_id)
        .order_by(ExpenseTransaction.transaction_date.desc(), ExpenseTransaction.id.desc())
        .limit(8)
        .all()
    )
    recent_combined = []
    for i in recent_inc:
        recent_combined.append(
            {
                "id": f"inc-{i.id}",
                "record_id": i.id,
                "type": "income",
                "title": i.source,
                "category": i.category.name if i.category else "Income",
                "color": i.category.color if i.category else "#059669",
                "amount": float(to_decimal(i.amount)),
                "date": i.transaction_date.isoformat(),
                "is_anomaly": False,
            }
        )
    for e in recent_exp:
        recent_combined.append(
            {
                "id": f"exp-{e.id}",
                "record_id": e.id,
                "type": "expense",
                "title": e.merchant,
                "category": e.category.name if e.category else "Expense",
                "color": e.category.color if e.category else "#64748b",
                "amount": float(to_decimal(e.amount)),
                "date": e.transaction_date.isoformat(),
                "is_anomaly": e.is_anomaly,
            }
        )
    recent_combined.sort(key=lambda x: (x["date"], x["record_id"]), reverse=True)
    recent_transactions = recent_combined[:8]

    # Upcoming recurring subscriptions (next 30 days)
    upcoming_subs = (
        db.query(Subscription)
        .filter(
            Subscription.user_id == user_id,
            Subscription.status == "active",
            Subscription.next_payment_date >= today,
            Subscription.next_payment_date <= today + timedelta(days=30),
        )
        .order_by(Subscription.next_payment_date.asc())
        .limit(6)
        .all()
    )
    upcoming_payments = [
        {
            "id": s.id,
            "name": s.name,
            "amount": float(to_decimal(s.amount)),
            "billing_cycle": s.billing_cycle,
            "due_date": s.next_payment_date.isoformat(),
            "days_until": (s.next_payment_date - today).days,
        }
        for s in upcoming_subs
    ]

    # Total active debt overview
    active_loans = (
        db.query(Loan).filter(Loan.user_id == user_id, Loan.status == "active").all()
    )
    total_debt = to_decimal(sum((to_decimal(l.outstanding_balance) for l in active_loans), Decimal("0.00")))

    # Savings goals snapshot
    goals_snapshot = [
        {
            "id": g.id,
            "name": g.name,
            "current_amount": float(to_decimal(g.current_amount)),
            "target_amount": float(to_decimal(g.target_amount)),
            "progress_percent": float(safe_percent(to_decimal(g.current_amount), to_decimal(g.target_amount))),
            "status": g.status,
        }
        for g in goals[:5]
    ]

    return {
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "period": period,
        "total_cash_balance": float(total_cash_balance),
        "available_balance": float(available_balance),
        "allocated_in_goals": float(total_goal_saved),
        "total_income": float(total_income),
        "total_expenses": float(total_expenses),
        "net_savings": float(net_savings),
        "monthly_savings_percent": float(savings_rate),
        "budget_limit": float(budget_limit),
        "budget_spent": float(budget_spent),
        "budget_utilization_percent": float(budget_utilization),
        "total_debt": float(total_debt),
        "goals_target_total": float(total_goal_target),
        "goals_saved_total": float(total_goal_saved),
        "goals_progress_percent": float(safe_percent(total_goal_saved, total_goal_target)),
        "recent_transactions": recent_transactions,
        "spending_distribution": spending_distribution,
        "monthly_trend": monthly_trend,
        "savings_goals": goals_snapshot,
        "upcoming_payments": upcoming_payments,
        "budgets": budget_items[:6],
    }


def calculate_financial_health_score(db: Session, user_id: int) -> dict:
    """Transparent, rule-based personal financial wellness indicator (NOT a credit score)."""
    today = date.today()
    last_90 = today - timedelta(days=90)

    inc_90 = to_decimal(
        db.query(func.coalesce(func.sum(IncomeTransaction.amount), 0))
        .filter(IncomeTransaction.user_id == user_id, IncomeTransaction.transaction_date >= last_90)
        .scalar()
    )
    exp_90 = to_decimal(
        db.query(func.coalesce(func.sum(ExpenseTransaction.amount), 0))
        .filter(ExpenseTransaction.user_id == user_id, ExpenseTransaction.transaction_date >= last_90)
        .scalar()
    )

    has_data = inc_90 > Decimal("0.00") or exp_90 > Decimal("0.00")
    components = []
    strengths = []
    improvements = []
    suggestions = []

    # 1. Savings Rate (25 pts) — target >= 20%
    if inc_90 > Decimal("0.00"):
        sr = max(Decimal("0.00"), safe_percent(inc_90 - exp_90, inc_90))
        sr_score = min(25.0, float((sr / Decimal("20")) * Decimal("25")))
        sr_detail = f"Saved {sr:.1f}% of income over the last 90 days (target: 20%+)."
    else:
        sr = Decimal("0.00")
        sr_score = 0.0
        sr_detail = "No income recorded in the last 90 days."
    components.append({
        "name": "Savings Rate",
        "score": round(sr_score, 1),
        "max_score": 25,
        "value": f"{sr:.1f}%",
        "explanation": sr_detail,
    })
    if sr_score >= 20:
        strengths.append("Strong savings rate relative to income.")
    elif has_data:
        improvements.append("Savings rate is below the 20% benchmark.")
        suggestions.append("Automate a fixed transfer to a savings goal right after receiving income.")

    # 2. Budget Adherence (20 pts)
    current_month = today.strftime("%Y-%m")
    budgets = get_budget_details(db, user_id, month_filter=current_month)
    if budgets:
        on_track = sum(1 for b in budgets if b["status"] != "exceeded")
        ba_score = (on_track / len(budgets)) * 20.0
        ba_val = f"{on_track}/{len(budgets)} on track"
        ba_detail = f"{on_track} of {len(budgets)} budgets for {current_month} are within their limit."
    else:
        ba_score = 10.0 if has_data else 0.0
        ba_val = "No budgets set"
        ba_detail = "Create monthly or category budgets to track adherence accurately (neutral midpoint given)."
    components.append({
        "name": "Budget Adherence",
        "score": round(ba_score, 1),
        "max_score": 20,
        "value": ba_val,
        "explanation": ba_detail,
    })
    if budgets and ba_score >= 16:
        strengths.append("Most active budgets are staying within target limits.")
    elif budgets and ba_score < 14:
        improvements.append("One or more budgets are currently exceeded.")
        suggestions.append("Review exceeded categories and adjust discretionary spending or re-balance limits.")
    elif not budgets:
        suggestions.append("Set a monthly overall budget and top-3 category budgets.")

    # 3. Expense-to-Income Ratio (20 pts) — <= 70% = full points
    if inc_90 > Decimal("0.00"):
        eir = safe_percent(exp_90, inc_90)
        if eir <= Decimal("70"):
            eir_score = 20.0
        elif eir >= Decimal("120"):
            eir_score = 0.0
        else:
            eir_score = float(((Decimal("120") - eir) / Decimal("50")) * Decimal("20"))
        eir_val = f"{eir:.1f}%"
        eir_detail = f"Expenses are {eir:.1f}% of income over the last 90 days (healthy target: <= 70%)."
    else:
        eir = Decimal("0.00")
        eir_score = 0.0
        eir_val = "N/A"
        eir_detail = "Add income transactions to compute expense-to-income ratio."
    components.append({
        "name": "Expense-to-Income Ratio",
        "score": round(eir_score, 1),
        "max_score": 20,
        "value": eir_val,
        "explanation": eir_detail,
    })
    if inc_90 > Decimal("0.00") and eir_score >= 16:
        strengths.append("Expenses are well controlled relative to income.")
    elif inc_90 > Decimal("0.00") and eir_score < 12:
        improvements.append("High expense-to-income ratio leaves limited margin for emergencies.")
        suggestions.append("Audit subscriptions and top spending categories to bring spending below 80% of income.")

    # 4. Emergency Fund Progress (20 pts)
    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    target_months = profile.emergency_fund_months if profile else 6
    avg_monthly_exp = exp_90 / Decimal("3") if exp_90 > Decimal("0.00") else Decimal("0.00")
    goals = db.query(SavingsGoal).filter(SavingsGoal.user_id == user_id).all()
    ef_goals = [g for g in goals if "emergency" in g.name.lower() or g.category.lower() == "emergency"]
    ef_saved = sum((to_decimal(g.current_amount) for g in ef_goals), Decimal("0.00"))
    if ef_saved == Decimal("0.00"):
        ef_saved = sum((to_decimal(g.current_amount) for g in goals), Decimal("0.00"))
    if avg_monthly_exp > Decimal("0.00"):
        ef_target = avg_monthly_exp * Decimal(str(target_months))
        ef_pct = min(Decimal("100"), safe_percent(ef_saved, ef_target))
        ef_score = float((ef_pct / Decimal("100")) * Decimal("20"))
        ef_val = f"{ef_pct:.1f}%"
        ef_detail = f"Saved {ef_saved:,.2f} toward a {target_months}-month emergency target of {ef_target:,.2f}."
    else:
        ef_score = 0.0
        ef_val = "No baseline"
        ef_detail = "Record expenses and an emergency fund goal to evaluate coverage."
    components.append({
        "name": "Emergency Fund Progress",
        "score": round(ef_score, 1),
        "max_score": 20,
        "value": ef_val,
        "explanation": ef_detail,
    })
    if ef_score >= 15:
        strengths.append("Solid emergency fund cushion.")
    elif has_data:
        improvements.append("Emergency fund is below your target coverage.")
        suggestions.append(f"Build an Emergency Fund goal covering {target_months} months of essential expenses.")

    # 5. Debt Repayment Progress (15 pts)
    loans = db.query(Loan).filter(Loan.user_id == user_id).all()
    if loans:
        total_orig = sum((to_decimal(l.principal_amount) for l in loans), Decimal("0.00"))
        total_out = sum((to_decimal(l.outstanding_balance) for l in loans), Decimal("0.00"))
        paid_pct = safe_percent(max(Decimal("0.00"), total_orig - total_out), total_orig)
        dr_score = float((paid_pct / Decimal("100")) * Decimal("15"))
        dr_val = f"{paid_pct:.1f}% repaid"
        dr_detail = f"Repaid {max(Decimal('0'), total_orig - total_out):,.2f} of {total_orig:,.2f} total loan principal."
    else:
        dr_score = 15.0 if has_data else 0.0
        dr_val = "No recorded debt"
        dr_detail = "No active loans or debts manually entered."
    components.append({
        "name": "Debt Repayment Progress",
        "score": round(dr_score, 1),
        "max_score": 15,
        "value": dr_val,
        "explanation": dr_detail,
    })
    if loans and dr_score >= 10:
        strengths.append("Consistent progress paying down loans.")
    elif loans and dr_score < 8:
        improvements.append("Large share of recorded debt principal remains outstanding.")
        suggestions.append("Prioritize higher-interest loans with extra principal payments when surplus cash allows.")

    overall = round(sum(c["score"] for c in components), 1)
    if not has_data:
        grade = "Insufficient Data"
    elif overall >= 80:
        grade = "Excellent"
    elif overall >= 65:
        grade = "Good"
    elif overall >= 45:
        grade = "Fair"
    else:
        grade = "Needs Attention"

    return {
        "overall_score": overall,
        "max_score": 100,
        "grade": grade,
        "has_sufficient_data": has_data,
        "components": components,
        "strengths": strengths,
        "improvements": improvements,
        "suggestions": suggestions,
        "methodology": (
            "Weighted transparent wellness score: Savings Rate (25%), Budget Adherence (20%), "
            "Expense-to-Income Ratio (20%), Emergency Fund Progress (20%), and Debt Repayment Progress (15%). "
            "Computed strictly from your recorded transactions over the past 90 days."
        ),
        "disclaimer": (
            "This is an educational personal-finance wellness indicator, not an official credit score or certified financial rating."
        ),
    }
