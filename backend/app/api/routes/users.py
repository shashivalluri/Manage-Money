import json
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.exceptions import bad_request, to_decimal
from app.db.session import get_db
from app.models.models import (
    Budget,
    ExpenseTransaction,
    IncomeTransaction,
    Loan,
    SavingsGoal,
    Subscription,
    User,
    UserProfile,
)
from app.schemas.schemas import UserOut, UserUpdateRequest

router = APIRouter(prefix="/users", tags=["Users"])

ALLOWED_IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.put("/me", response_model=UserOut)
def update_me(
    payload: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.currency is not None:
        current_user.currency = payload.currency.upper()
    if payload.monthly_income_target is not None:
        current_user.monthly_income_target = to_decimal(payload.monthly_income_target)
    if payload.timezone is not None:
        current_user.timezone = payload.timezone

    profile = current_user.profile
    if profile is None:
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)
        db.flush()

    if payload.bio is not None:
        profile.bio = payload.bio
    if payload.occupation is not None:
        profile.occupation = payload.occupation
    if payload.phone is not None:
        profile.phone = payload.phone
    if payload.date_of_birth is not None:
        profile.date_of_birth = payload.date_of_birth
    if payload.emergency_fund_months is not None:
        profile.emergency_fund_months = payload.emergency_fund_months
    if payload.theme is not None:
        profile.theme = payload.theme
    if payload.notification_prefs is not None:
        merged = dict(profile.notification_prefs or {})
        merged.update(payload.notification_prefs)
        profile.notification_prefs = merged

    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/me/avatar", response_model=UserOut)
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise bad_request("Only JPG, PNG, or WEBP images are allowed for profile pictures")
    data = await file.read()
    if len(data) == 0:
        raise bad_request("Uploaded file is empty")
    if len(data) > 5 * 1024 * 1024:
        raise bad_request("Profile image must be 5 MB or smaller")

    ext = ALLOWED_IMAGE_TYPES[file.content_type]
    fname = f"avatar_u{current_user.id}_{secrets.token_hex(6)}{ext}"
    dest: Path = settings.upload_path / "avatars" / fname
    dest.write_bytes(data)

    current_user.avatar_url = f"/uploads/avatars/{fname}"
    db.commit()
    db.refresh(current_user)
    return current_user


@router.get("/me/export")
def export_my_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incomes = db.query(IncomeTransaction).filter(IncomeTransaction.user_id == current_user.id).all()
    expenses = db.query(ExpenseTransaction).filter(ExpenseTransaction.user_id == current_user.id).all()
    budgets = db.query(Budget).filter(Budget.user_id == current_user.id).all()
    goals = db.query(SavingsGoal).filter(SavingsGoal.user_id == current_user.id).all()
    subs = db.query(Subscription).filter(Subscription.user_id == current_user.id).all()
    loans = db.query(Loan).filter(Loan.user_id == current_user.id).all()

    bundle = {
        "user": {
            "email": current_user.email,
            "full_name": current_user.full_name,
            "currency": current_user.currency,
        },
        "income_transactions": [
            {
                "id": i.id,
                "source": i.source,
                "amount": float(to_decimal(i.amount)),
                "category": i.category.name if i.category else None,
                "payment_method": i.payment_method,
                "date": i.transaction_date.isoformat(),
                "description": i.description,
            }
            for i in incomes
        ],
        "expense_transactions": [
            {
                "id": e.id,
                "merchant": e.merchant,
                "amount": float(to_decimal(e.amount)),
                "category": e.category.name if e.category else None,
                "payment_method": e.payment_method,
                "date": e.transaction_date.isoformat(),
                "notes": e.notes,
            }
            for e in expenses
        ],
        "budgets": [
            {"name": b.name, "amount": float(to_decimal(b.amount)), "month": b.month, "period": b.period}
            for b in budgets
        ],
        "savings_goals": [
            {
                "name": g.name,
                "target": float(to_decimal(g.target_amount)),
                "current": float(to_decimal(g.current_amount)),
                "status": g.status,
            }
            for g in goals
        ],
        "subscriptions": [
            {
                "name": s.name,
                "amount": float(to_decimal(s.amount)),
                "billing_cycle": s.billing_cycle,
                "next_payment_date": s.next_payment_date.isoformat(),
                "status": s.status,
            }
            for s in subs
        ],
        "loans": [
            {
                "name": l.name,
                "lender": l.lender,
                "principal": float(to_decimal(l.principal_amount)),
                "outstanding": float(to_decimal(l.outstanding_balance)),
                "interest_rate": float(l.interest_rate),
                "status": l.status,
            }
            for l in loans
        ],
    }
    return Response(
        content=json.dumps(bundle, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="manage_money_export.json"'},
    )


@router.delete("/me")
def delete_my_account(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.delete(current_user)
    db.commit()
    return {"message": "Your account and all associated financial data have been permanently deleted."}
