from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.exceptions import bad_request, not_found, to_decimal
from app.db.session import get_db
from app.ml.engine import check_transaction_anomaly
from app.models.models import (
    AIConversation,
    AIMessage,
    Category,
    ExpenseTransaction,
    FinancialReport,
    Notification,
    UploadedReceipt,
    User,
)
from app.schemas.schemas import (
    AIChatRequest,
    AIConversationOut,
    AIMessageOut,
    NotificationOut,
    ReceiptConfirmRequest,
    ReceiptOut,
    ReportGenerateRequest,
    ReportOut,
)
from app.services.ai_assistant import generate_assistant_reply
from app.services.notifications import (
    evaluate_budget_alerts,
    evaluate_goal_reminders,
    evaluate_subscription_reminders,
)
from app.services.ocr import ALLOWED_RECEIPT_TYPES, process_receipt_upload
from app.services.reports import generate_financial_report

ai_router = APIRouter(prefix="/assistant", tags=["AI Assistant"])
receipts_router = APIRouter(prefix="/receipts", tags=["Receipt Scanner"])
notifications_router = APIRouter(prefix="/notifications", tags=["Notifications"])
reports_router = APIRouter(prefix="/reports", tags=["Reports"])

SUGGESTED_QUESTIONS = [
    "How much did I spend this month?",
    "Which category consumed most of my money?",
    "How much did I save last month?",
    "Where can I reduce my expenses?",
    "Am I following my monthly budget?",
    "What are my biggest recurring expenses?",
    "How much should I save to reach my target?",
]


# ==================== AI ASSISTANT ====================
@ai_router.get("/status")
def assistant_status():
    provider = "gemini" if settings.GEMINI_API_KEY else ("openai" if settings.OPENAI_API_KEY else "deterministic_fallback")
    return {
        "llm_configured": provider != "deterministic_fallback",
        "provider": provider,
        "suggested_questions": SUGGESTED_QUESTIONS,
        "notice": (
            "All financial calculations are computed deterministically from your database records. "
            "AI recommendations are educational suggestions, not certified financial advice."
        ),
    }


@ai_router.get("/conversations", response_model=list[AIConversationOut])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(AIConversation)
        .filter(AIConversation.user_id == current_user.id)
        .order_by(AIConversation.updated_at.desc())
        .limit(30)
        .all()
    )


@ai_router.get("/conversations/{conversation_id}/messages", response_model=list[AIMessageOut])
def get_conversation_messages(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(AIConversation)
        .filter(AIConversation.id == conversation_id, AIConversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise not_found("Conversation")
    return conv.messages


@ai_router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(AIConversation)
        .filter(AIConversation.id == conversation_id, AIConversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise not_found("Conversation")
    db.delete(conv)
    db.commit()
    return {"message": "Conversation deleted"}


@ai_router.post("/chat")
def chat_with_assistant(
    payload: AIChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.conversation_id:
        conv = (
            db.query(AIConversation)
            .filter(AIConversation.id == payload.conversation_id, AIConversation.user_id == current_user.id)
            .first()
        )
        if not conv:
            raise not_found("Conversation")
    else:
        conv = AIConversation(
            user_id=current_user.id,
            title=payload.message.strip()[:60],
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)

    history = [{"role": m.role, "content": m.content} for m in conv.messages[-8:]]
    user_msg = AIMessage(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="user",
        content=payload.message.strip(),
    )
    db.add(user_msg)
    db.flush()

    reply_text, facts, provider_used = generate_assistant_reply(
        db=db,
        user=current_user,
        question=payload.message.strip(),
        history=history,
    )
    bot_msg = AIMessage(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="assistant",
        content=reply_text,
        data_context=facts,
    )
    db.add(bot_msg)
    db.commit()
    db.refresh(bot_msg)

    return {
        "conversation_id": conv.id,
        "provider": provider_used,
        "user_message": AIMessageOut.model_validate(user_msg),
        "assistant_message": AIMessageOut.model_validate(bot_msg),
    }


# ==================== RECEIPT SCANNER ====================
@receipts_router.get("", response_model=list[ReceiptOut])
def list_receipts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(UploadedReceipt)
        .filter(UploadedReceipt.user_id == current_user.id)
        .order_by(UploadedReceipt.created_at.desc())
        .limit(40)
        .all()
    )


@receipts_router.post("/upload", response_model=ReceiptOut, status_code=status.HTTP_201_CREATED)
async def upload_receipt(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if file.content_type not in ALLOWED_RECEIPT_TYPES:
        raise bad_request("Unsupported file type. Upload a JPG, PNG, WEBP image or PDF receipt.")
    data = await file.read()
    if not data:
        raise bad_request("Uploaded file is empty")
    if len(data) > settings.max_upload_bytes:
        raise bad_request(f"File exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB size limit")

    return process_receipt_upload(
        db=db,
        user_id=current_user.id,
        file_name=file.filename or "receipt",
        mime_type=file.content_type,
        file_bytes=data,
    )


@receipts_router.post("/{receipt_id}/confirm")
def confirm_receipt(
    receipt_id: int,
    payload: ReceiptConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(UploadedReceipt)
        .filter(UploadedReceipt.id == receipt_id, UploadedReceipt.user_id == current_user.id)
        .first()
    )
    if not rec:
        raise not_found("Receipt")
    if rec.status == "confirmed":
        raise bad_request("This receipt has already been converted into an expense transaction")

    cat = db.get(Category, payload.category_id)
    if not cat or cat.user_id not in (None, current_user.id) or cat.type != "expense":
        raise bad_request("Invalid expense category")

    amt = to_decimal(payload.amount)
    is_anom, anom_reason = check_transaction_anomaly(db, current_user.id, amt, payload.category_id)
    expense = ExpenseTransaction(
        user_id=current_user.id,
        category_id=payload.category_id,
        merchant=payload.merchant.strip(),
        amount=amt,
        currency=current_user.currency,
        payment_method=payload.payment_method,
        description=payload.description or f"Scanned from receipt: {rec.file_name}",
        notes=payload.notes,
        transaction_date=payload.transaction_date,
        receipt_id=rec.id,
        is_anomaly=is_anom,
        anomaly_reason=anom_reason,
    )
    db.add(expense)
    rec.status = "confirmed"
    db.commit()
    db.refresh(expense)
    evaluate_budget_alerts(db, current_user.id, payload.transaction_date.strftime("%Y-%m"))
    return {"message": "Expense saved from verified receipt", "expense_id": expense.id}


@receipts_router.delete("/{receipt_id}")
def delete_receipt(
    receipt_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(UploadedReceipt)
        .filter(UploadedReceipt.id == receipt_id, UploadedReceipt.user_id == current_user.id)
        .first()
    )
    if not rec:
        raise not_found("Receipt")
    db.delete(rec)
    db.commit()
    return {"message": "Receipt deleted"}


# ==================== NOTIFICATIONS ====================
@notifications_router.get("", response_model=dict)
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(60)
        .all()
    )
    unread = sum(1 for n in items if not n.is_read)
    return {
        "items": [NotificationOut.model_validate(n) for n in items],
        "unread_count": unread,
    }


@notifications_router.post("/check")
def check_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    b = evaluate_budget_alerts(db, current_user.id)
    s = evaluate_subscription_reminders(db, current_user.id)
    g = evaluate_goal_reminders(db, current_user.id)
    return {"new_notifications": b + s + g}


@notifications_router.patch("/{notif_id}/read")
def mark_read(
    notif_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = db.query(Notification).filter(Notification.id == notif_id, Notification.user_id == current_user.id).first()
    if not n:
        raise not_found("Notification")
    n.is_read = True
    db.commit()
    return {"message": "Marked as read"}


@notifications_router.post("/read-all")
def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(
        Notification.user_id == current_user.id, Notification.is_read.is_(False)
    ).update({"is_read": True})
    db.commit()
    return {"message": "All notifications marked as read"}


# ==================== REPORTS ====================
@reports_router.get("", response_model=list[ReportOut])
def list_reports(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(FinancialReport)
        .filter(FinancialReport.user_id == current_user.id)
        .order_by(FinancialReport.created_at.desc())
        .limit(40)
        .all()
    )


@reports_router.post("/generate", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
def generate_report_endpoint(
    payload: ReportGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.date_from > payload.date_to:
        raise bad_request("Start date must be on or before end date")
    return generate_financial_report(
        db=db,
        user=current_user,
        report_type=payload.report_type,
        fmt=payload.format,
        date_from=payload.date_from,
        date_to=payload.date_to,
        title=payload.title,
    )


@reports_router.get("/{report_id}/download")
def download_report(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(FinancialReport)
        .filter(FinancialReport.id == report_id, FinancialReport.user_id == current_user.id)
        .first()
    )
    if not rec:
        raise not_found("Report")
    fpath = Path(rec.file_path)
    if not fpath.exists():
        raise not_found("Report file")
    media_map = {
        "pdf": "application/pdf",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "csv": "text/csv",
    }
    return FileResponse(
        path=str(fpath),
        filename=fpath.name,
        media_type=media_map.get(rec.format, "application/octet-stream"),
    )


@reports_router.delete("/{report_id}")
def delete_report(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(FinancialReport)
        .filter(FinancialReport.id == report_id, FinancialReport.user_id == current_user.id)
        .first()
    )
    if not rec:
        raise not_found("Report")
    p = Path(rec.file_path)
    if p.exists():
        try:
            p.unlink()
        except OSError:
            pass
    db.delete(rec)
    db.commit()
    return {"message": "Report deleted"}
