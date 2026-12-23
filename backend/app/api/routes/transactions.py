import math
import secrets
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.exceptions import bad_request, not_found, to_decimal
from app.db.session import get_db
from app.ml.engine import check_transaction_anomaly, learn_from_correction, predict_expense_category
from app.models.models import Category, ExpenseTransaction, IncomeTransaction, User
from app.schemas.schemas import (
    ExpenseCreate,
    ExpenseOut,
    ExpenseUpdate,
    IncomeCreate,
    IncomeOut,
    IncomeUpdate,
    PaginatedResponse,
    PredictCategoryRequest,
)
from app.services.notifications import create_notification_once, evaluate_budget_alerts

income_router = APIRouter(prefix="/income", tags=["Income"])
expense_router = APIRouter(prefix="/expenses", tags=["Expenses"])

ALLOWED_ATTACHMENTS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}


def _verify_category(db: Session, user_id: int, category_id: int, expected_type: str) -> Category:
    cat = db.get(Category, category_id)
    if not cat or cat.user_id not in (None, user_id) or cat.type != expected_type:
        raise bad_request(f"Invalid {expected_type} category selected")
    return cat


# ==================== INCOME ====================
@income_router.get("", response_model=PaginatedResponse[IncomeOut])
def list_income(
    search: Optional[str] = None,
    category_id: Optional[int] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    payment_method: Optional[str] = None,
    sort_by: str = Query(default="date", pattern="^(date|amount|source)$"),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(IncomeTransaction).filter(IncomeTransaction.user_id == current_user.id)
    if search:
        s = f"%{search.strip()}%"
        q = q.filter(or_(IncomeTransaction.source.ilike(s), IncomeTransaction.description.ilike(s)))
    if category_id:
        q = q.filter(IncomeTransaction.category_id == category_id)
    if date_from:
        q = q.filter(IncomeTransaction.transaction_date >= date_from)
    if date_to:
        q = q.filter(IncomeTransaction.transaction_date <= date_to)
    if payment_method:
        q = q.filter(IncomeTransaction.payment_method == payment_method)

    col = {
        "date": IncomeTransaction.transaction_date,
        "amount": IncomeTransaction.amount,
        "source": IncomeTransaction.source,
    }[sort_by]
    q = q.order_by(col.desc() if sort_order == "desc" else col.asc(), IncomeTransaction.id.desc())

    total = q.count()
    items = q.offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@income_router.post("", response_model=IncomeOut, status_code=status.HTTP_201_CREATED)
def create_income(
    payload: IncomeCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _verify_category(db, current_user.id, payload.category_id, "income")
    rec = IncomeTransaction(
        user_id=current_user.id,
        category_id=payload.category_id,
        source=payload.source.strip(),
        amount=to_decimal(payload.amount),
        currency=(payload.currency or current_user.currency).upper(),
        payment_method=payload.payment_method,
        description=payload.description,
        transaction_date=payload.transaction_date,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


@income_router.put("/{income_id}", response_model=IncomeOut)
def update_income(
    income_id: int,
    payload: IncomeUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(IncomeTransaction)
        .filter(IncomeTransaction.id == income_id, IncomeTransaction.user_id == current_user.id)
        .first()
    )
    if not rec:
        raise not_found("Income transaction")
    if payload.category_id is not None:
        _verify_category(db, current_user.id, payload.category_id, "income")
        rec.category_id = payload.category_id
    if payload.source is not None:
        rec.source = payload.source.strip()
    if payload.amount is not None:
        rec.amount = to_decimal(payload.amount)
    if payload.payment_method is not None:
        rec.payment_method = payload.payment_method
    if payload.description is not None:
        rec.description = payload.description
    if payload.transaction_date is not None:
        rec.transaction_date = payload.transaction_date
    db.commit()
    db.refresh(rec)
    return rec


@income_router.delete("/{income_id}")
def delete_income(
    income_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(IncomeTransaction)
        .filter(IncomeTransaction.id == income_id, IncomeTransaction.user_id == current_user.id)
        .first()
    )
    if not rec:
        raise not_found("Income transaction")
    db.delete(rec)
    db.commit()
    return {"message": "Income transaction deleted"}


# ==================== EXPENSES ====================
@expense_router.post("/predict-category")
def predict_category_endpoint(
    payload: PredictCategoryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cat_id, method, confidence = predict_expense_category(
        db, current_user.id, payload.merchant, payload.description or ""
    )
    cat = db.get(Category, cat_id) if cat_id else None
    return {
        "category_id": cat_id,
        "category_name": cat.name if cat else None,
        "method": method,
        "confidence": confidence,
    }


@expense_router.get("", response_model=PaginatedResponse[ExpenseOut])
def list_expenses(
    search: Optional[str] = None,
    category_id: Optional[int] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    payment_method: Optional[str] = None,
    only_anomalies: bool = False,
    sort_by: str = Query(default="date", pattern="^(date|amount|merchant)$"),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(ExpenseTransaction).filter(ExpenseTransaction.user_id == current_user.id)
    if search:
        s = f"%{search.strip()}%"
        q = q.filter(
            or_(
                ExpenseTransaction.merchant.ilike(s),
                ExpenseTransaction.description.ilike(s),
                ExpenseTransaction.notes.ilike(s),
            )
        )
    if category_id:
        q = q.filter(ExpenseTransaction.category_id == category_id)
    if date_from:
        q = q.filter(ExpenseTransaction.transaction_date >= date_from)
    if date_to:
        q = q.filter(ExpenseTransaction.transaction_date <= date_to)
    if payment_method:
        q = q.filter(ExpenseTransaction.payment_method == payment_method)
    if only_anomalies:
        q = q.filter(ExpenseTransaction.is_anomaly.is_(True))

    col = {
        "date": ExpenseTransaction.transaction_date,
        "amount": ExpenseTransaction.amount,
        "merchant": ExpenseTransaction.merchant,
    }[sort_by]
    q = q.order_by(col.desc() if sort_order == "desc" else col.asc(), ExpenseTransaction.id.desc())

    total = q.count()
    items = q.offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@expense_router.post("", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: ExpenseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    predicted_id, _, _ = predict_expense_category(
        db, current_user.id, payload.merchant, payload.description or ""
    )
    if payload.category_id is not None:
        _verify_category(db, current_user.id, payload.category_id, "expense")
        final_cat_id = payload.category_id
    else:
        if not predicted_id:
            raise bad_request("Please select an expense category")
        final_cat_id = predicted_id

    amt = to_decimal(payload.amount)
    is_anom, anom_reason = check_transaction_anomaly(db, current_user.id, amt, final_cat_id)

    rec = ExpenseTransaction(
        user_id=current_user.id,
        category_id=final_cat_id,
        predicted_category_id=predicted_id,
        merchant=payload.merchant.strip(),
        amount=amt,
        currency=(payload.currency or current_user.currency).upper(),
        payment_method=payload.payment_method,
        description=payload.description,
        notes=payload.notes,
        transaction_date=payload.transaction_date,
        receipt_id=payload.receipt_id,
        is_anomaly=is_anom,
        anomaly_reason=anom_reason,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)

    # Learn if user overrode ML prediction
    if predicted_id and payload.category_id and payload.category_id != predicted_id:
        learn_from_correction(db, current_user.id, payload.merchant, payload.category_id)

    # Trigger budget alerts (deduplicated)
    evaluate_budget_alerts(db, current_user.id, payload.transaction_date.strftime("%Y-%m"))

    if is_anom and anom_reason:
        create_notification_once(
            db=db,
            user_id=current_user.id,
            notif_type="anomaly_detected",
            title=f"Unusual Expense: {rec.merchant}",
            message=anom_reason,
            severity="warning",
            dedup_key=f"anomaly:exp:{rec.id}",
            related_entity_type="expense",
            related_entity_id=rec.id,
        )

    return rec


@expense_router.put("/{expense_id}", response_model=ExpenseOut)
def update_expense(
    expense_id: int,
    payload: ExpenseUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(ExpenseTransaction)
        .filter(ExpenseTransaction.id == expense_id, ExpenseTransaction.user_id == current_user.id)
        .first()
    )
    if not rec:
        raise not_found("Expense transaction")

    old_cat_id = rec.category_id
    if payload.category_id is not None:
        _verify_category(db, current_user.id, payload.category_id, "expense")
        rec.category_id = payload.category_id
    if payload.merchant is not None:
        rec.merchant = payload.merchant.strip()
    if payload.amount is not None:
        rec.amount = to_decimal(payload.amount)
    if payload.payment_method is not None:
        rec.payment_method = payload.payment_method
    if payload.description is not None:
        rec.description = payload.description
    if payload.notes is not None:
        rec.notes = payload.notes
    if payload.transaction_date is not None:
        rec.transaction_date = payload.transaction_date

    is_anom, anom_reason = check_transaction_anomaly(
        db, current_user.id, rec.amount, rec.category_id, exclude_expense_id=rec.id
    )
    rec.is_anomaly = is_anom
    rec.anomaly_reason = anom_reason
    db.commit()
    db.refresh(rec)

    if payload.category_id is not None and payload.category_id != old_cat_id:
        learn_from_correction(db, current_user.id, rec.merchant, payload.category_id)

    evaluate_budget_alerts(db, current_user.id, rec.transaction_date.strftime("%Y-%m"))
    return rec


@expense_router.post("/{expense_id}/attachment", response_model=ExpenseOut)
async def upload_expense_attachment(
    expense_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(ExpenseTransaction)
        .filter(ExpenseTransaction.id == expense_id, ExpenseTransaction.user_id == current_user.id)
        .first()
    )
    if not rec:
        raise not_found("Expense transaction")
    if file.content_type not in ALLOWED_ATTACHMENTS:
        raise bad_request("Only JPG, PNG, WEBP, or PDF attachments are supported")
    data = await file.read()
    if not data or len(data) > settings.max_upload_bytes:
        raise bad_request(f"File must be non-empty and under {settings.MAX_UPLOAD_SIZE_MB} MB")

    ext = ALLOWED_ATTACHMENTS[file.content_type]
    fname = f"exp_{rec.id}_{secrets.token_hex(6)}{ext}"
    (settings.upload_path / "attachments" / fname).write_bytes(data)
    rec.attachment_url = f"/uploads/attachments/{fname}"
    db.commit()
    db.refresh(rec)
    return rec


@expense_router.delete("/{expense_id}")
def delete_expense(
    expense_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(ExpenseTransaction)
        .filter(ExpenseTransaction.id == expense_id, ExpenseTransaction.user_id == current_user.id)
        .first()
    )
    if not rec:
        raise not_found("Expense transaction")
    db.delete(rec)
    db.commit()
    return {"message": "Expense transaction deleted"}
