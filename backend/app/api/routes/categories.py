from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import bad_request, forbidden, not_found
from app.db.session import get_db
from app.models.models import Category, CategoryRule, ExpenseTransaction, IncomeTransaction, User
from app.schemas.schemas import (
    CategoryCreate,
    CategoryOut,
    CategoryRuleCreate,
    CategoryRuleOut,
    CategoryUpdate,
)

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("", response_model=list[CategoryOut])
def list_categories(
    type: Optional[str] = Query(default=None, pattern="^(income|expense)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Category).filter(or_(Category.user_id == current_user.id, Category.user_id.is_(None)))
    if type:
        q = q.filter(Category.type == type)
    return q.order_by(Category.is_default.desc(), Category.name.asc()).all()


@router.post("", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exists = (
        db.query(Category)
        .filter(
            or_(Category.user_id == current_user.id, Category.user_id.is_(None)),
            Category.type == payload.type,
            Category.name.ilike(payload.name.strip()),
        )
        .first()
    )
    if exists:
        raise bad_request(f"A {payload.type} category named '{payload.name}' already exists")
    cat = Category(
        user_id=current_user.id,
        name=payload.name.strip(),
        type=payload.type,
        color=payload.color,
        icon=payload.icon,
        is_default=False,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@router.put("/{category_id}", response_model=CategoryOut)
def update_category(
    category_id: int,
    payload: CategoryUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cat = db.get(Category, category_id)
    if not cat:
        raise not_found("Category")
    if cat.user_id != current_user.id:
        raise forbidden("Only custom categories you own can be edited")
    if payload.name is not None:
        cat.name = payload.name.strip()
    if payload.color is not None:
        cat.color = payload.color
    if payload.icon is not None:
        cat.icon = payload.icon
    db.commit()
    db.refresh(cat)
    return cat


@router.delete("/{category_id}")
def delete_category(
    category_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cat = db.get(Category, category_id)
    if not cat:
        raise not_found("Category")
    if cat.user_id != current_user.id:
        raise forbidden("System default categories cannot be deleted")
    in_use_exp = db.query(ExpenseTransaction).filter(ExpenseTransaction.category_id == category_id).first()
    in_use_inc = db.query(IncomeTransaction).filter(IncomeTransaction.category_id == category_id).first()
    if in_use_exp or in_use_inc:
        raise bad_request("Cannot delete a category that is currently used by existing transactions")
    db.delete(cat)
    db.commit()
    return {"message": "Category deleted"}


@router.get("/rules", response_model=list[CategoryRuleOut])
def list_rules(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(CategoryRule)
        .filter(CategoryRule.user_id == current_user.id)
        .order_by(CategoryRule.match_count.desc())
        .all()
    )


@router.post("/rules", response_model=CategoryRuleOut, status_code=status.HTTP_201_CREATED)
def create_rule(
    payload: CategoryRuleCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    kw = payload.keyword.strip().lower()
    cat = db.get(Category, payload.category_id)
    if not cat or (cat.user_id not in (None, current_user.id)):
        raise bad_request("Invalid category selected")
    existing = (
        db.query(CategoryRule)
        .filter(CategoryRule.user_id == current_user.id, CategoryRule.keyword == kw)
        .first()
    )
    if existing:
        existing.category_id = payload.category_id
        db.commit()
        db.refresh(existing)
        return existing
    rule = CategoryRule(user_id=current_user.id, keyword=kw, category_id=payload.category_id, match_count=1)
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/rules/{rule_id}")
def delete_rule(
    rule_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = (
        db.query(CategoryRule)
        .filter(CategoryRule.id == rule_id, CategoryRule.user_id == current_user.id)
        .first()
    )
    if not rule:
        raise not_found("Rule")
    db.delete(rule)
    db.commit()
    return {"message": "Rule deleted"}
