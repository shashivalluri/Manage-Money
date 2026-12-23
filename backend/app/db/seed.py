from sqlalchemy.orm import Session

from app.models.models import Category

DEFAULT_EXPENSE_CATEGORIES = [
    ("Housing & Rent", "#0f766e", "home"),
    ("Food & Dining", "#059669", "utensils"),
    ("Groceries", "#10b981", "shopping-cart"),
    ("Transportation", "#2563eb", "car"),
    ("Utilities & Bills", "#7c3aed", "zap"),
    ("Healthcare", "#dc2626", "heart-pulse"),
    ("Entertainment", "#db2777", "film"),
    ("Shopping", "#d97706", "shopping-bag"),
    ("Education", "#4f46e5", "graduation-cap"),
    ("Travel", "#0891b2", "plane"),
    ("Subscriptions", "#9333ea", "repeat"),
    ("Personal Care", "#ec4899", "sparkles"),
    ("Insurance", "#475569", "shield"),
    ("Other Expense", "#64748b", "tag"),
]

DEFAULT_INCOME_CATEGORIES = [
    ("Salary", "#059669", "briefcase"),
    ("Freelance", "#10b981", "laptop"),
    ("Business", "#0d9488", "building-2"),
    ("Investments", "#2563eb", "trending-up"),
    ("Dividends", "#0284c7", "pie-chart"),
    ("Rental Income", "#7c3aed", "home"),
    ("Bonus", "#d97706", "award"),
    ("Gift / Refund", "#ec4899", "gift"),
    ("Other Income", "#64748b", "plus-circle"),
]


def seed_default_categories(db: Session) -> None:
    existing = {
        (c.name.lower(), c.type)
        for c in db.query(Category).filter(Category.user_id.is_(None)).all()
    }
    added = False
    for name, color, icon in DEFAULT_EXPENSE_CATEGORIES:
        if (name.lower(), "expense") not in existing:
            db.add(
                Category(
                    user_id=None,
                    name=name,
                    type="expense",
                    color=color,
                    icon=icon,
                    is_default=True,
                )
            )
            added = True
    for name, color, icon in DEFAULT_INCOME_CATEGORIES:
        if (name.lower(), "income") not in existing:
            db.add(
                Category(
                    user_id=None,
                    name=name,
                    type="income",
                    color=color,
                    icon=icon,
                    is_default=True,
                )
            )
            added = True
    if added:
        db.commit()
