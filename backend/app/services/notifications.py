from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import safe_percent, to_decimal
from app.models.models import (
    Budget,
    ExpenseTransaction,
    Notification,
    SavingsGoal,
    Subscription,
    UserProfile,
)
from sqlalchemy import func


def _user_pref_enabled(db: Session, user_id: int, pref_key: str) -> bool:
    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    if not profile or not isinstance(profile.notification_prefs, dict):
        return True
    return bool(profile.notification_prefs.get(pref_key, True))


def create_notification_once(
    db: Session,
    user_id: int,
    notif_type: str,
    title: str,
    message: str,
    severity: str = "info",
    dedup_key: Optional[str] = None,
    related_entity_type: Optional[str] = None,
    related_entity_id: Optional[int] = None,
) -> Optional[Notification]:
    """Create a notification while strictly preventing duplicates for the same dedup_key."""
    if dedup_key:
        existing = (
            db.query(Notification)
            .filter(Notification.user_id == user_id, Notification.dedup_key == dedup_key)
            .first()
        )
        if existing:
            return None

    notif = Notification(
        user_id=user_id,
        type=notif_type,
        title=title,
        message=message,
        severity=severity,
        dedup_key=dedup_key,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
    )
    db.add(notif)
    try:
        db.commit()
        db.refresh(notif)
        return notif
    except IntegrityError:
        db.rollback()
        return None


def month_bounds(month_str: str) -> tuple[date, date]:
    """Return inclusive start and end date for 'YYYY-MM' or 'YYYY'."""
    if len(month_str) == 4:
        year = int(month_str)
        return date(year, 1, 1), date(year, 12, 31)
    year, month = int(month_str[:4]), int(month_str[5:7])
    start = date(year, month, 1)
    if month == 12:
        end = date(year, 12, 31)
    else:
        end = date(year, month + 1, 1) - timedelta(days=1)
    return start, end


def evaluate_budget_alerts(db: Session, user_id: int, month_str: Optional[str] = None) -> int:
    if not _user_pref_enabled(db, user_id, "budget_alerts"):
        return 0
    query = db.query(Budget).filter(Budget.user_id == user_id)
    if month_str:
        query = query.filter(Budget.month == month_str)
    budgets = query.all()
    created = 0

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
        pct = safe_percent(spent, limit_amt)

        if pct >= Decimal("100.00") and not b.alert_100_sent:
            res = create_notification_once(
                db=db,
                user_id=user_id,
                notif_type="budget_exceeded",
                title=f"Budget Exceeded: {b.name}",
                message=f"You spent {spent:,.2f} of your {limit_amt:,.2f} budget ({pct:.1f}%) for {b.month}.",
                severity="danger",
                dedup_key=f"budget:{b.id}:{b.month}:100",
                related_entity_type="budget",
                related_entity_id=b.id,
            )
            b.alert_100_sent = True
            db.commit()
            if res:
                created += 1
        elif pct >= Decimal("80.00") and pct < Decimal("100.00") and not b.alert_80_sent:
            res = create_notification_once(
                db=db,
                user_id=user_id,
                notif_type="budget_warning",
                title=f"Approaching Budget Limit: {b.name}",
                message=f"You have used {pct:.1f}% ({spent:,.2f} / {limit_amt:,.2f}) of your {b.month} budget.",
                severity="warning",
                dedup_key=f"budget:{b.id}:{b.month}:80",
                related_entity_type="budget",
                related_entity_id=b.id,
            )
            b.alert_80_sent = True
            db.commit()
            if res:
                created += 1
    return created


def evaluate_subscription_reminders(db: Session, user_id: int) -> int:
    if not _user_pref_enabled(db, user_id, "subscription_reminders"):
        return 0
    today = date.today()
    subs = (
        db.query(Subscription)
        .filter(Subscription.user_id == user_id, Subscription.status == "active")
        .all()
    )
    created = 0
    for s in subs:
        days_left = (s.next_payment_date - today).days
        if 0 <= days_left <= s.reminder_days_before:
            when = "today" if days_left == 0 else f"in {days_left} day(s)"
            res = create_notification_once(
                db=db,
                user_id=user_id,
                notif_type="subscription_renewal",
                title=f"Upcoming Renewal: {s.name}",
                message=f"{s.name} ({to_decimal(s.amount):,.2f}) is due {when} on {s.next_payment_date.isoformat()}.",
                severity="info",
                dedup_key=f"sub:{s.id}:{s.next_payment_date.isoformat()}",
                related_entity_type="subscription",
                related_entity_id=s.id,
            )
            if res:
                created += 1
    return created


def evaluate_goal_reminders(db: Session, user_id: int) -> int:
    if not _user_pref_enabled(db, user_id, "goal_reminders"):
        return 0
    today = date.today()
    goals = (
        db.query(SavingsGoal)
        .filter(SavingsGoal.user_id == user_id, SavingsGoal.status == "active")
        .all()
    )
    created = 0
    for g in goals:
        if g.target_date and 0 <= (g.target_date - today).days <= 14:
            rem = to_decimal(g.target_amount) - to_decimal(g.current_amount)
            if rem > Decimal("0.00"):
                res = create_notification_once(
                    db=db,
                    user_id=user_id,
                    notif_type="goal_reminder",
                    title=f"Goal Target Soon: {g.name}",
                    message=f"{rem:,.2f} remaining to reach your target of {to_decimal(g.target_amount):,.2f} by {g.target_date.isoformat()}.",
                    severity="warning",
                    dedup_key=f"goal:{g.id}:{today.strftime('%Y-%m')}:deadline",
                    related_entity_type="savings_goal",
                    related_entity_id=g.id,
                )
                if res:
                    created += 1
    return created
