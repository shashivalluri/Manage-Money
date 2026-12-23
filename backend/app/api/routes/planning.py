from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import bad_request, not_found, safe_percent, to_decimal
from app.db.session import get_db
from app.models.models import (
    Budget,
    Category,
    Loan,
    LoanRepayment,
    RecurringPayment,
    SavingsContribution,
    SavingsGoal,
    Subscription,
    User,
)
from app.schemas.schemas import (
    BudgetCreate,
    BudgetOut,
    BudgetUpdate,
    LoanCreate,
    LoanOut,
    LoanRepaymentCreate,
    LoanRepaymentOut,
    LoanUpdate,
    SavingsContributionCreate,
    SavingsContributionOut,
    SavingsGoalCreate,
    SavingsGoalOut,
    SavingsGoalUpdate,
    SubscriptionCreate,
    SubscriptionOut,
    SubscriptionUpdate,
)
from app.services.finance import (
    calculate_emi,
    estimate_goal_completion,
    get_budget_details,
    subscription_monthly_equivalent,
)
from app.services.notifications import evaluate_budget_alerts, evaluate_subscription_reminders

budgets_router = APIRouter(prefix="/budgets", tags=["Budgets"])
savings_router = APIRouter(prefix="/savings", tags=["Savings Goals"])
subscriptions_router = APIRouter(prefix="/subscriptions", tags=["Subscriptions & Recurring"])
loans_router = APIRouter(prefix="/loans", tags=["Loans & Debt"])


# ==================== BUDGETS ====================
@budgets_router.get("", response_model=list[BudgetOut])
def list_budgets(
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}(-\d{2})?$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_budget_details(db, current_user.id, month_filter=month)


@budgets_router.post("", response_model=BudgetOut, status_code=status.HTTP_201_CREATED)
def create_budget(
    payload: BudgetCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.category_id is not None:
        cat = db.get(Category, payload.category_id)
        if not cat or cat.user_id not in (None, current_user.id) or cat.type != "expense":
            raise bad_request("Invalid expense category for budget")
    b = Budget(
        user_id=current_user.id,
        category_id=payload.category_id,
        name=payload.name.strip(),
        amount=to_decimal(payload.amount),
        period=payload.period,
        month=payload.month,
    )
    db.add(b)
    db.commit()
    db.refresh(b)
    evaluate_budget_alerts(db, current_user.id, b.month)
    items = get_budget_details(db, current_user.id, month_filter=b.month)
    return next(x for x in items if x["id"] == b.id)


@budgets_router.put("/{budget_id}", response_model=BudgetOut)
def update_budget(
    budget_id: int,
    payload: BudgetUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    b = db.query(Budget).filter(Budget.id == budget_id, Budget.user_id == current_user.id).first()
    if not b:
        raise not_found("Budget")
    if payload.name is not None:
        b.name = payload.name.strip()
    if payload.amount is not None:
        b.amount = to_decimal(payload.amount)
        b.alert_80_sent = False
        b.alert_100_sent = False
    if payload.category_id is not None:
        b.category_id = payload.category_id
    db.commit()
    evaluate_budget_alerts(db, current_user.id, b.month)
    items = get_budget_details(db, current_user.id, month_filter=b.month)
    return next(x for x in items if x["id"] == b.id)


@budgets_router.delete("/{budget_id}")
def delete_budget(
    budget_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    b = db.query(Budget).filter(Budget.id == budget_id, Budget.user_id == current_user.id).first()
    if not b:
        raise not_found("Budget")
    db.delete(b)
    db.commit()
    return {"message": "Budget deleted"}


# ==================== SAVINGS GOALS ====================
def _serialize_goal(g: SavingsGoal) -> SavingsGoalOut:
    target = to_decimal(g.target_amount)
    curr = to_decimal(g.current_amount)
    rem = max(Decimal("0.00"), to_decimal(target - curr))
    pct = min(Decimal("100.00"), safe_percent(curr, target))
    est = estimate_goal_completion(target, curr, g.monthly_contribution)
    return SavingsGoalOut(
        id=g.id,
        name=g.name,
        category=g.category,
        target_amount=target,
        current_amount=curr,
        remaining_amount=rem,
        progress_percent=pct,
        monthly_contribution=to_decimal(g.monthly_contribution),
        target_date=g.target_date,
        estimated_completion_date=est,
        status=g.status,
        notes=g.notes,
        contributions=[
            SavingsContributionOut.model_validate(c)
            for c in sorted(g.contributions, key=lambda x: x.contribution_date, reverse=True)[:20]
        ],
    )


@savings_router.get("", response_model=list[SavingsGoalOut])
def list_goals(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goals = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.user_id == current_user.id)
        .order_by(SavingsGoal.created_at.desc())
        .all()
    )
    return [_serialize_goal(g) for g in goals]


@savings_router.post("", response_model=SavingsGoalOut, status_code=status.HTTP_201_CREATED)
def create_goal(
    payload: SavingsGoalCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    curr = to_decimal(payload.current_amount)
    target = to_decimal(payload.target_amount)
    status_val = "completed" if curr >= target else "active"
    g = SavingsGoal(
        user_id=current_user.id,
        name=payload.name.strip(),
        category=payload.category,
        target_amount=target,
        current_amount=curr,
        monthly_contribution=to_decimal(payload.monthly_contribution),
        target_date=payload.target_date,
        status=status_val,
        notes=payload.notes,
    )
    db.add(g)
    db.commit()
    db.refresh(g)
    return _serialize_goal(g)


@savings_router.put("/{goal_id}", response_model=SavingsGoalOut)
def update_goal(
    goal_id: int,
    payload: SavingsGoalUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    g = db.query(SavingsGoal).filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id).first()
    if not g:
        raise not_found("Savings goal")
    if payload.name is not None:
        g.name = payload.name.strip()
    if payload.category is not None:
        g.category = payload.category
    if payload.target_amount is not None:
        g.target_amount = to_decimal(payload.target_amount)
    if payload.monthly_contribution is not None:
        g.monthly_contribution = to_decimal(payload.monthly_contribution)
    if payload.target_date is not None:
        g.target_date = payload.target_date
    if payload.status is not None:
        g.status = payload.status
    if payload.notes is not None:
        g.notes = payload.notes
    if g.current_amount >= g.target_amount and payload.status is None:
        g.status = "completed"
    db.commit()
    db.refresh(g)
    return _serialize_goal(g)


@savings_router.post("/{goal_id}/contributions", response_model=SavingsGoalOut)
def add_goal_contribution(
    goal_id: int,
    payload: SavingsContributionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Allocate savings to a goal WITHOUT double-counting it as an expense."""
    g = db.query(SavingsGoal).filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id).first()
    if not g:
        raise not_found("Savings goal")
    amt = to_decimal(payload.amount)
    c = SavingsContribution(
        goal_id=g.id,
        user_id=current_user.id,
        amount=amt,
        note=payload.note,
        contribution_date=payload.contribution_date,
    )
    db.add(c)
    g.current_amount = to_decimal(g.current_amount + amt)
    if g.current_amount >= g.target_amount:
        g.status = "completed"
    db.commit()
    db.refresh(g)
    return _serialize_goal(g)


@savings_router.delete("/{goal_id}")
def delete_goal(
    goal_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    g = db.query(SavingsGoal).filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id).first()
    if not g:
        raise not_found("Savings goal")
    db.delete(g)
    db.commit()
    return {"message": "Savings goal deleted"}


# ==================== SUBSCRIPTIONS ====================
def _advance_date(d: date, cycle: str) -> date:
    if cycle == "weekly":
        return d + timedelta(days=7)
    if cycle == "quarterly":
        return d + timedelta(days=91)
    if cycle == "annual":
        return date(d.year + 1, d.month, min(d.day, 28))
    # monthly
    m = d.month + 1
    y = d.year + (1 if m > 12 else 0)
    m = 1 if m > 12 else m
    return date(y, m, min(d.day, 28))


def _serialize_sub(s: Subscription) -> SubscriptionOut:
    out = SubscriptionOut.model_validate(s)
    out.monthly_equivalent = subscription_monthly_equivalent(s.amount, s.billing_cycle)
    return out


@subscriptions_router.get("", response_model=dict)
def list_subscriptions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    subs = (
        db.query(Subscription)
        .filter(Subscription.user_id == current_user.id)
        .order_by(Subscription.next_payment_date.asc())
        .all()
    )
    items = [_serialize_sub(s) for s in subs]
    active = [s for s in subs if s.status == "active"]
    monthly_total = to_decimal(
        sum((subscription_monthly_equivalent(s.amount, s.billing_cycle) for s in active), Decimal("0.00"))
    )
    annual_total = to_decimal(monthly_total * Decimal("12"))
    return {
        "items": items,
        "summary": {
            "active_count": len(active),
            "cancelled_count": sum(1 for s in subs if s.status == "cancelled"),
            "monthly_total": float(monthly_total),
            "annual_total": float(annual_total),
        },
    }


@subscriptions_router.post("", response_model=SubscriptionOut, status_code=status.HTTP_201_CREATED)
def create_subscription(
    payload: SubscriptionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = Subscription(
        user_id=current_user.id,
        category_id=payload.category_id,
        name=payload.name.strip(),
        provider=payload.provider,
        amount=to_decimal(payload.amount),
        billing_cycle=payload.billing_cycle,
        next_payment_date=payload.next_payment_date,
        reminder_days_before=payload.reminder_days_before,
        notes=payload.notes,
    )
    db.add(s)
    db.flush()
    db.add(
        RecurringPayment(
            user_id=current_user.id,
            subscription_id=s.id,
            title=s.name,
            amount=s.amount,
            due_date=s.next_payment_date,
            status="upcoming",
        )
    )
    db.commit()
    db.refresh(s)
    evaluate_subscription_reminders(db, current_user.id)
    return _serialize_sub(s)


@subscriptions_router.put("/{sub_id}", response_model=SubscriptionOut)
def update_subscription(
    sub_id: int,
    payload: SubscriptionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = db.query(Subscription).filter(Subscription.id == sub_id, Subscription.user_id == current_user.id).first()
    if not s:
        raise not_found("Subscription")
    for field in ("category_id", "name", "provider", "billing_cycle", "next_payment_date", "status", "reminder_days_before", "notes"):
        val = getattr(payload, field)
        if val is not None:
            setattr(s, field, val)
    if payload.amount is not None:
        s.amount = to_decimal(payload.amount)
    db.commit()
    db.refresh(s)
    return _serialize_sub(s)


@subscriptions_router.post("/{sub_id}/advance-cycle", response_model=SubscriptionOut)
def advance_subscription_cycle(
    sub_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = db.query(Subscription).filter(Subscription.id == sub_id, Subscription.user_id == current_user.id).first()
    if not s:
        raise not_found("Subscription")
    s.next_payment_date = _advance_date(s.next_payment_date, s.billing_cycle)
    db.add(
        RecurringPayment(
            user_id=current_user.id,
            subscription_id=s.id,
            title=s.name,
            amount=s.amount,
            due_date=s.next_payment_date,
            status="upcoming",
        )
    )
    db.commit()
    db.refresh(s)
    return _serialize_sub(s)


@subscriptions_router.delete("/{sub_id}")
def delete_subscription(
    sub_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = db.query(Subscription).filter(Subscription.id == sub_id, Subscription.user_id == current_user.id).first()
    if not s:
        raise not_found("Subscription")
    db.delete(s)
    db.commit()
    return {"message": "Subscription deleted"}


# ==================== LOANS & DEBT ====================
def _serialize_loan(l: Loan) -> LoanOut:
    principal = to_decimal(l.principal_amount)
    out_bal = to_decimal(l.outstanding_balance)
    paid = max(Decimal("0.00"), to_decimal(principal - out_bal))
    pct = min(Decimal("100.00"), safe_percent(paid, principal))
    return LoanOut(
        id=l.id,
        name=l.name,
        lender=l.lender,
        loan_type=l.loan_type,
        principal_amount=principal,
        outstanding_balance=out_bal,
        amount_paid=paid,
        progress_percent=pct,
        interest_rate=l.interest_rate,
        emi_amount=to_decimal(l.emi_amount),
        tenure_months=l.tenure_months,
        start_date=l.start_date,
        next_due_date=l.next_due_date,
        status=l.status,
        notes=l.notes,
        repayments=[
            LoanRepaymentOut.model_validate(r)
            for r in sorted(l.repayments, key=lambda x: x.payment_date, reverse=True)[:24]
        ],
    )


@loans_router.get("", response_model=dict)
def list_loans(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    loans = db.query(Loan).filter(Loan.user_id == current_user.id).order_by(Loan.created_at.desc()).all()
    items = [_serialize_loan(l) for l in loans]
    total_principal = sum((to_decimal(l.principal_amount) for l in loans), Decimal("0.00"))
    total_outstanding = sum((to_decimal(l.outstanding_balance) for l in loans if l.status == "active"), Decimal("0.00"))
    total_emi = sum((to_decimal(l.emi_amount) for l in loans if l.status == "active"), Decimal("0.00"))
    return {
        "items": items,
        "summary": {
            "total_principal": float(to_decimal(total_principal)),
            "total_outstanding": float(to_decimal(total_outstanding)),
            "total_monthly_emi": float(to_decimal(total_emi)),
            "active_count": sum(1 for l in loans if l.status == "active"),
            "data_source_note": "Manually entered liabilities — not synced from external lenders or credit bureaus.",
        },
    }


@loans_router.post("", response_model=LoanOut, status_code=status.HTTP_201_CREATED)
def create_loan(
    payload: LoanCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    principal = to_decimal(payload.principal_amount)
    outstanding = to_decimal(payload.outstanding_balance) if payload.outstanding_balance is not None else principal
    emi = (
        to_decimal(payload.emi_amount)
        if payload.emi_amount and payload.emi_amount > 0
        else calculate_emi(principal, payload.interest_rate, payload.tenure_months)
    )
    loan = Loan(
        user_id=current_user.id,
        name=payload.name.strip(),
        lender=payload.lender.strip(),
        loan_type=payload.loan_type,
        principal_amount=principal,
        outstanding_balance=outstanding,
        interest_rate=payload.interest_rate,
        emi_amount=emi,
        tenure_months=payload.tenure_months,
        start_date=payload.start_date,
        next_due_date=payload.next_due_date,
        status="paid_off" if outstanding <= Decimal("0.00") else "active",
        notes=payload.notes,
    )
    db.add(loan)
    db.commit()
    db.refresh(loan)
    return _serialize_loan(loan)


@loans_router.put("/{loan_id}", response_model=LoanOut)
def update_loan(
    loan_id: int,
    payload: LoanUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    loan = db.query(Loan).filter(Loan.id == loan_id, Loan.user_id == current_user.id).first()
    if not loan:
        raise not_found("Loan")
    if payload.name is not None:
        loan.name = payload.name.strip()
    if payload.lender is not None:
        loan.lender = payload.lender.strip()
    if payload.outstanding_balance is not None:
        loan.outstanding_balance = to_decimal(payload.outstanding_balance)
    if payload.interest_rate is not None:
        loan.interest_rate = payload.interest_rate
    if payload.emi_amount is not None:
        loan.emi_amount = to_decimal(payload.emi_amount)
    if payload.next_due_date is not None:
        loan.next_due_date = payload.next_due_date
    if payload.status is not None:
        loan.status = payload.status
    if payload.notes is not None:
        loan.notes = payload.notes
    db.commit()
    db.refresh(loan)
    return _serialize_loan(loan)


@loans_router.post("/{loan_id}/repayments", response_model=LoanOut)
def record_repayment(
    loan_id: int,
    payload: LoanRepaymentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    loan = db.query(Loan).filter(Loan.id == loan_id, Loan.user_id == current_user.id).first()
    if not loan:
        raise not_found("Loan")
    amt = to_decimal(payload.amount)
    monthly_rate = loan.interest_rate / Decimal("100") / Decimal("12")
    interest = (
        to_decimal(payload.interest_component)
        if payload.interest_component is not None
        else to_decimal(loan.outstanding_balance * monthly_rate)
    )
    principal = (
        to_decimal(payload.principal_component)
        if payload.principal_component is not None
        else max(Decimal("0.00"), to_decimal(amt - interest))
    )
    rep = LoanRepayment(
        loan_id=loan.id,
        user_id=current_user.id,
        amount=amt,
        principal_component=principal,
        interest_component=interest,
        payment_date=payload.payment_date,
        note=payload.note,
    )
    db.add(rep)
    loan.outstanding_balance = max(Decimal("0.00"), to_decimal(loan.outstanding_balance - principal))
    if loan.outstanding_balance <= Decimal("0.00"):
        loan.status = "paid_off"
    elif loan.next_due_date:
        loan.next_due_date = _advance_date(loan.next_due_date, "monthly")
    db.commit()
    db.refresh(loan)
    return _serialize_loan(loan)


@loans_router.delete("/{loan_id}")
def delete_loan(
    loan_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    loan = db.query(Loan).filter(Loan.id == loan_id, Loan.user_id == current_user.id).first()
    if not loan:
        raise not_found("Loan")
    db.delete(loan)
    db.commit()
    return {"message": "Loan deleted"}
