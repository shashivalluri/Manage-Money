from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.ml.engine import get_ml_analytics
from app.models.models import User
from app.services.finance import calculate_financial_health_score, get_dashboard_summary
from app.services.notifications import (
    evaluate_budget_alerts,
    evaluate_goal_reminders,
    evaluate_subscription_reminders,
)

dashboard_router = APIRouter(prefix="/dashboard", tags=["Dashboard"])
analytics_router = APIRouter(prefix="/analytics", tags=["Analytics & ML"])


@dashboard_router.get("/summary")
def dashboard_summary(
    period: str = Query(default="month", pattern="^(month|year|all|custom)$"),
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Opportunistically evaluate deduplicated reminders when dashboard loads
    evaluate_budget_alerts(db, current_user.id)
    evaluate_subscription_reminders(db, current_user.id)
    evaluate_goal_reminders(db, current_user.id)
    return get_dashboard_summary(db, current_user.id, date_from=date_from, date_to=date_to, period=period)


@analytics_router.get("/ml")
def ml_analytics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_ml_analytics(db, current_user.id)


@analytics_router.get("/health-score")
def health_score(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return calculate_financial_health_score(db, current_user.id)
