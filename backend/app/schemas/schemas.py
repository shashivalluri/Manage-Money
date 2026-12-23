from datetime import date, datetime
from decimal import Decimal
from typing import Any, Generic, List, Literal, Optional, TypeVar

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.exceptions import Money

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    page_size: int
    total_pages: int


# ---------- Auth & Users ----------
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    currency: str = Field(default="USD", min_length=3, max_length=10)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class UserProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    bio: Optional[str] = None
    occupation: Optional[str] = None
    phone: Optional[str] = None
    date_of_birth: Optional[date] = None
    emergency_fund_months: int = 6
    theme: str = "light"
    notification_prefs: dict = Field(default_factory=dict)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    avatar_url: Optional[str] = None
    currency: str
    monthly_income_target: Money
    timezone: str
    created_at: datetime
    profile: Optional[UserProfileOut] = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    currency: Optional[str] = Field(default=None, min_length=3, max_length=10)
    monthly_income_target: Optional[Decimal] = Field(default=None, ge=0)
    timezone: Optional[str] = Field(default=None, max_length=64)
    bio: Optional[str] = Field(default=None, max_length=500)
    occupation: Optional[str] = Field(default=None, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=40)
    date_of_birth: Optional[date] = None
    emergency_fund_months: Optional[int] = Field(default=None, ge=1, le=36)
    theme: Optional[Literal["light", "dark"]] = None
    notification_prefs: Optional[dict] = None


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    device_info: Optional[str] = None
    ip_address: Optional[str] = None
    expires_at: datetime
    revoked: bool
    created_at: datetime


# ---------- Categories ----------
class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    type: Literal["income", "expense"]
    color: str = Field(default="#10b981", max_length=20)
    icon: str = Field(default="tag", max_length=48)


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    color: Optional[str] = Field(default=None, max_length=20)
    icon: Optional[str] = Field(default=None, max_length=48)


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: Optional[int] = None
    name: str
    type: str
    color: str
    icon: str
    is_default: bool


# ---------- Income ----------
class IncomeCreate(BaseModel):
    category_id: int
    source: str = Field(min_length=1, max_length=160)
    amount: Decimal = Field(gt=0)
    currency: Optional[str] = Field(default=None, max_length=10)
    payment_method: str = Field(default="bank_transfer", max_length=60)
    description: Optional[str] = Field(default=None, max_length=1000)
    transaction_date: date


class IncomeUpdate(BaseModel):
    category_id: Optional[int] = None
    source: Optional[str] = Field(default=None, min_length=1, max_length=160)
    amount: Optional[Decimal] = Field(default=None, gt=0)
    payment_method: Optional[str] = Field(default=None, max_length=60)
    description: Optional[str] = Field(default=None, max_length=1000)
    transaction_date: Optional[date] = None


class IncomeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    category_id: int
    category: Optional[CategoryOut] = None
    source: str
    amount: Money
    currency: str
    payment_method: str
    description: Optional[str] = None
    transaction_date: date
    created_at: datetime


# ---------- Expenses ----------
class ExpenseCreate(BaseModel):
    category_id: Optional[int] = None  # If omitted, auto-categorized by ML/rules!
    merchant: str = Field(min_length=1, max_length=160)
    amount: Decimal = Field(gt=0)
    currency: Optional[str] = Field(default=None, max_length=10)
    payment_method: str = Field(default="card", max_length=60)
    description: Optional[str] = Field(default=None, max_length=500)
    notes: Optional[str] = Field(default=None, max_length=2000)
    transaction_date: date
    receipt_id: Optional[int] = None


class ExpenseUpdate(BaseModel):
    category_id: Optional[int] = None
    merchant: Optional[str] = Field(default=None, min_length=1, max_length=160)
    amount: Optional[Decimal] = Field(default=None, gt=0)
    payment_method: Optional[str] = Field(default=None, max_length=60)
    description: Optional[str] = Field(default=None, max_length=500)
    notes: Optional[str] = Field(default=None, max_length=2000)
    transaction_date: Optional[date] = None


class ExpenseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    category_id: int
    predicted_category_id: Optional[int] = None
    category: Optional[CategoryOut] = None
    merchant: str
    amount: Money
    currency: str
    payment_method: str
    description: Optional[str] = None
    notes: Optional[str] = None
    transaction_date: date
    attachment_url: Optional[str] = None
    receipt_id: Optional[int] = None
    is_anomaly: bool
    anomaly_reason: Optional[str] = None
    created_at: datetime


class PredictCategoryRequest(BaseModel):
    merchant: str
    description: Optional[str] = ""


class CategoryRuleCreate(BaseModel):
    keyword: str = Field(min_length=2, max_length=120)
    category_id: int


class CategoryRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    keyword: str
    category_id: int
    match_count: int


# ---------- Budgets ----------
class BudgetCreate(BaseModel):
    category_id: Optional[int] = None
    name: str = Field(min_length=1, max_length=120)
    amount: Decimal = Field(gt=0)
    period: Literal["monthly", "yearly"] = "monthly"
    month: str = Field(pattern=r"^\d{4}(-\d{2})?$")


class BudgetUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    amount: Optional[Decimal] = Field(default=None, gt=0)
    category_id: Optional[int] = None


class BudgetOut(BaseModel):
    id: int
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    category_color: Optional[str] = None
    name: str
    amount: Money
    spent: Money
    remaining: Money
    utilization_percent: Money
    status: Literal["safe", "approaching", "exceeded"]
    period: str
    month: str
    suggested_amount: Optional[Money] = None
    suggestion_note: Optional[str] = None


# ---------- Savings Goals ----------
class SavingsGoalCreate(BaseModel):
    name: str = Field(min_length=1, max_length=140)
    category: str = Field(default="personal", max_length=60)
    target_amount: Decimal = Field(gt=0)
    current_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    monthly_contribution: Decimal = Field(default=Decimal("0.00"), ge=0)
    target_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=1000)


class SavingsGoalUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=140)
    category: Optional[str] = Field(default=None, max_length=60)
    target_amount: Optional[Decimal] = Field(default=None, gt=0)
    monthly_contribution: Optional[Decimal] = Field(default=None, ge=0)
    target_date: Optional[date] = None
    status: Optional[Literal["active", "completed", "paused"]] = None
    notes: Optional[str] = Field(default=None, max_length=1000)


class SavingsContributionCreate(BaseModel):
    amount: Decimal = Field(gt=0)
    note: Optional[str] = Field(default=None, max_length=300)
    contribution_date: date


class SavingsContributionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    goal_id: int
    amount: Money
    note: Optional[str] = None
    contribution_date: date


class SavingsGoalOut(BaseModel):
    id: int
    name: str
    category: str
    target_amount: Money
    current_amount: Money
    remaining_amount: Money
    progress_percent: Money
    monthly_contribution: Money
    target_date: Optional[date] = None
    estimated_completion_date: Optional[date] = None
    status: str
    notes: Optional[str] = None
    contributions: List[SavingsContributionOut] = Field(default_factory=list)


# ---------- Subscriptions & Recurring ----------
class SubscriptionCreate(BaseModel):
    category_id: Optional[int] = None
    name: str = Field(min_length=1, max_length=140)
    provider: Optional[str] = Field(default=None, max_length=140)
    amount: Decimal = Field(gt=0)
    billing_cycle: Literal["weekly", "monthly", "quarterly", "annual"] = "monthly"
    next_payment_date: date
    reminder_days_before: int = Field(default=3, ge=0, le=30)
    notes: Optional[str] = Field(default=None, max_length=1000)


class SubscriptionUpdate(BaseModel):
    category_id: Optional[int] = None
    name: Optional[str] = Field(default=None, min_length=1, max_length=140)
    provider: Optional[str] = Field(default=None, max_length=140)
    amount: Optional[Decimal] = Field(default=None, gt=0)
    billing_cycle: Optional[Literal["weekly", "monthly", "quarterly", "annual"]] = None
    next_payment_date: Optional[date] = None
    status: Optional[Literal["active", "paused", "cancelled"]] = None
    reminder_days_before: Optional[int] = Field(default=None, ge=0, le=30)
    notes: Optional[str] = Field(default=None, max_length=1000)


class SubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    category_id: Optional[int] = None
    category: Optional[CategoryOut] = None
    name: str
    provider: Optional[str] = None
    amount: Money
    billing_cycle: str
    next_payment_date: date
    status: str
    reminder_days_before: int
    notes: Optional[str] = None
    monthly_equivalent: Optional[Money] = None


# ---------- Loans ----------
class LoanCreate(BaseModel):
    name: str = Field(min_length=1, max_length=140)
    lender: str = Field(min_length=1, max_length=140)
    loan_type: Literal["personal", "home", "auto", "education", "credit_card", "other"] = "personal"
    principal_amount: Decimal = Field(gt=0)
    outstanding_balance: Optional[Decimal] = Field(default=None, ge=0)
    interest_rate: Decimal = Field(default=Decimal("0.00"), ge=0, le=100)
    emi_amount: Optional[Decimal] = Field(default=None, ge=0)
    tenure_months: int = Field(default=12, ge=1, le=600)
    start_date: date
    next_due_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=1000)


class LoanUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=140)
    lender: Optional[str] = Field(default=None, min_length=1, max_length=140)
    outstanding_balance: Optional[Decimal] = Field(default=None, ge=0)
    interest_rate: Optional[Decimal] = Field(default=None, ge=0, le=100)
    emi_amount: Optional[Decimal] = Field(default=None, ge=0)
    next_due_date: Optional[date] = None
    status: Optional[Literal["active", "paid_off"]] = None
    notes: Optional[str] = Field(default=None, max_length=1000)


class LoanRepaymentCreate(BaseModel):
    amount: Decimal = Field(gt=0)
    principal_component: Optional[Decimal] = Field(default=None, ge=0)
    interest_component: Optional[Decimal] = Field(default=None, ge=0)
    payment_date: date
    note: Optional[str] = Field(default=None, max_length=300)


class LoanRepaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    loan_id: int
    amount: Money
    principal_component: Money
    interest_component: Money
    payment_date: date
    note: Optional[str] = None


class LoanOut(BaseModel):
    id: int
    name: str
    lender: str
    loan_type: str
    principal_amount: Money
    outstanding_balance: Money
    amount_paid: Money
    progress_percent: Money
    interest_rate: Money
    emi_amount: Money
    tenure_months: int
    start_date: date
    next_due_date: Optional[date] = None
    status: str
    notes: Optional[str] = None
    data_source: str = "manual_entry"
    repayments: List[LoanRepaymentOut] = Field(default_factory=list)


# ---------- Notifications ----------
class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    type: str
    title: str
    message: str
    severity: str
    is_read: bool
    related_entity_type: Optional[str] = None
    related_entity_id: Optional[int] = None
    created_at: datetime


# ---------- AI Assistant ----------
class AIChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: Optional[int] = None


class AIMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    role: str
    content: str
    data_context: Optional[dict] = None
    created_at: datetime


class AIConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    created_at: datetime
    updated_at: datetime


# ---------- Receipts ----------
class ReceiptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    file_name: str
    mime_type: str
    file_size: int
    ocr_engine: str
    raw_text: Optional[str] = None
    extracted_merchant: Optional[str] = None
    extracted_date: Optional[date] = None
    extracted_amount: Optional[Money] = None
    suggested_category_id: Optional[int] = None
    status: str
    error_message: Optional[str] = None
    created_at: datetime


class ReceiptConfirmRequest(BaseModel):
    merchant: str = Field(min_length=1, max_length=160)
    amount: Decimal = Field(gt=0)
    transaction_date: date
    category_id: int
    payment_method: str = Field(default="card", max_length=60)
    description: Optional[str] = Field(default=None, max_length=500)
    notes: Optional[str] = Field(default=None, max_length=2000)


# ---------- Reports ----------
class ReportGenerateRequest(BaseModel):
    report_type: Literal["monthly", "annual", "income", "expense", "category", "savings", "budget"]
    format: Literal["pdf", "xlsx", "csv"]
    date_from: date
    date_to: date
    title: Optional[str] = Field(default=None, max_length=200)


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    report_type: str
    format: str
    title: str
    date_from: date
    date_to: date
    summary_json: Optional[dict] = None
    created_at: datetime
