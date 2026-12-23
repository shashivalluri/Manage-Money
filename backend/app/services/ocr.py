import hashlib
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Optional, Tuple

import pdfplumber
from PIL import Image
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import to_decimal
from app.ml.engine import predict_expense_category
from app.models.models import UploadedReceipt

ALLOWED_RECEIPT_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}

AMOUNT_PATTERNS = [
    r"(?:grand\s+total|total\s+due|amount\s+due|total\s+amount|total)\s*[:\-]?\s*[\$€£₹]?\s*(\d{1,3}(?:[,\s]\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)",
    r"(?:paid|balance\s+due|net\s+total)\s*[:\-]?\s*[\$€£₹]?\s*(\d{1,3}(?:[,\s]\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)",
    r"[\$€£₹]\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2}))",
]

DATE_PATTERNS = [
    (r"\b(\d{4})-(\d{2})-(\d{2})\b", "%Y-%m-%d"),
    (r"\b(\d{2})/(\d{2})/(\d{4})\b", "%m/%d/%Y"),
    (r"\b(\d{2})-(\d{2})-(\d{4})\b", "%d-%m-%Y"),
    (r"\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})\b", "%d %b %Y"),
    (r"\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4})\b", "%b %d %Y"),
]


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_receipt_text(raw_text: str) -> Tuple[Optional[str], Optional[date], Optional[Decimal]]:
    lines = [l.strip() for l in raw_text.splitlines() if l.strip()]
    merchant = None
    for line in lines[:5]:
        cleaned = re.sub(r"[^\w\s&'\-\.]", "", line).strip()
        if len(cleaned) >= 2 and not re.match(r"^(receipt|invoice|tax|date|bill|tel|phone|www\.|http)", cleaned, re.I):
            merchant = cleaned[:150]
            break

    extracted_date = None
    for pat, fmt in DATE_PATTERNS:
        m = re.search(pat, raw_text, re.I)
        if m:
            raw_d = m.group(0).replace(",", "")
            try:
                # Handle full month names gracefully
                if "%b" in fmt:
                    for try_fmt in (fmt, fmt.replace("%b", "%B")):
                        try:
                            extracted_date = datetime.strptime(raw_d, try_fmt).date()
                            break
                        except ValueError:
                            continue
                else:
                    extracted_date = datetime.strptime(raw_d, fmt).date()
            except ValueError:
                if fmt == "%m/%d/%Y":
                    try:
                        extracted_date = datetime.strptime(raw_d, "%d/%m/%Y").date()
                    except ValueError:
                        pass
            if extracted_date:
                break

    extracted_amount = None
    for pat in AMOUNT_PATTERNS:
        matches = re.findall(pat, raw_text, re.I)
        if matches:
            candidates = []
            for raw_num in matches:
                num_clean = raw_num.replace(",", "").replace(" ", "")
                try:
                    val = to_decimal(num_clean)
                    if val > Decimal("0.00"):
                        candidates.append(val)
                except (InvalidOperation, ValueError):
                    continue
            if candidates:
                extracted_amount = max(candidates)
                break

    return merchant, extracted_date, extracted_amount


def _extract_pdf_text(file_path: Path) -> Tuple[str, str]:
    texts = []
    with pdfplumber.open(str(file_path)) as pdf:
        for page in pdf.pages[:5]:
            t = page.extract_text()
            if t:
                texts.append(t)
    return "\n".join(texts).strip(), "pdfplumber"


def _extract_image_text(file_path: Path, mime_type: str) -> Tuple[str, str, Optional[str]]:
    # Try Gemini Vision first if GEMINI_API_KEY is configured
    if settings.GEMINI_API_KEY:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            img_bytes = file_path.read_bytes()
            prompt = (
                "Extract all readable text verbatim from this receipt image. "
                "Include merchant name, date, line items, and total amount. "
                "Do not invent missing details."
            )
            resp = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=[
                    types.Part.from_bytes(data=img_bytes, mime_type=mime_type),
                    prompt,
                ],
            )
            text = (resp.text or "").strip()
            if text:
                return text, "gemini_vision", None
        except Exception as exc:
            gemini_err = f"Gemini Vision OCR failed: {exc}"
        else:
            gemini_err = "Gemini Vision returned empty text."
    else:
        gemini_err = None

    # Try local Tesseract OCR
    try:
        import pytesseract

        if settings.TESSERACT_CMD:
            pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
        img = Image.open(str(file_path))
        text = pytesseract.image_to_string(img).strip()
        if text:
            return text, "tesseract", None
        return "", "tesseract", "Image OCR returned no readable text. Please ensure the receipt is clear, well-lit, and not blurry."
    except Exception as exc:
        detail = (
            "Local Tesseract OCR engine is not installed on this server"
            if "not installed" in str(exc).lower() or "tesseract" in str(exc).lower()
            else f"Tesseract OCR error: {exc}"
        )
        if gemini_err:
            return "", "none", f"{gemini_err}; {detail}."
        return "", "none", (
            f"{detail}. To scan image receipts, either install Tesseract-OCR or configure GEMINI_API_KEY in .env. "
            "PDF text receipts work natively without external setup, or you can enter the fields manually below."
        )


def process_receipt_upload(
    db: Session,
    user_id: int,
    file_name: str,
    mime_type: str,
    file_bytes: bytes,
) -> UploadedReceipt:
    file_hash = compute_sha256(file_bytes)
    ext = ALLOWED_RECEIPT_TYPES[mime_type]

    # Check duplicate receipt for this user
    duplicate = (
        db.query(UploadedReceipt)
        .filter(UploadedReceipt.user_id == user_id, UploadedReceipt.file_hash == file_hash)
        .first()
    )

    safe_name = f"u{user_id}_{file_hash[:16]}{ext}"
    save_path = settings.upload_path / "receipts" / safe_name
    save_path.write_bytes(file_bytes)

    if duplicate:
        rec = UploadedReceipt(
            user_id=user_id,
            file_name=file_name[:250],
            file_path=str(save_path),
            file_hash=file_hash,
            mime_type=mime_type,
            file_size=len(file_bytes),
            ocr_engine="duplicate_check",
            raw_text=duplicate.raw_text,
            extracted_merchant=duplicate.extracted_merchant,
            extracted_date=duplicate.extracted_date,
            extracted_amount=duplicate.extracted_amount,
            suggested_category_id=duplicate.suggested_category_id,
            status="duplicate",
            error_message=f"This exact file matches an earlier upload ({duplicate.file_name}, #{duplicate.id}). Review carefully to avoid double-recording.",
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return rec

    raw_text = ""
    ocr_engine = "none"
    error_message = None

    if mime_type == "application/pdf":
        try:
            raw_text, ocr_engine = _extract_pdf_text(save_path)
            if not raw_text:
                error_message = (
                    "No embedded text was found in this PDF (it may be a scanned image PDF). "
                    "Please fill in the details manually or upload a text-based PDF."
                )
        except Exception as exc:
            error_message = f"Failed to parse PDF receipt: {exc}"
    else:
        raw_text, ocr_engine, error_message = _extract_image_text(save_path, mime_type)

    merchant, ex_date, ex_amount = parse_receipt_text(raw_text) if raw_text else (None, None, None)
    suggested_cat_id = None
    if merchant or raw_text:
        suggested_cat_id, _, _ = predict_expense_category(
            db, user_id, merchant or "", (raw_text or "")[:300]
        )

    status_str = "pending_review" if (merchant or ex_amount or ex_date or raw_text) else "failed"
    if status_str == "failed" and not error_message:
        error_message = "Could not extract receipt fields automatically. Please enter them manually to save the expense."

    rec = UploadedReceipt(
        user_id=user_id,
        file_name=file_name[:250],
        file_path=str(save_path),
        file_hash=file_hash,
        mime_type=mime_type,
        file_size=len(file_bytes),
        ocr_engine=ocr_engine,
        raw_text=(raw_text[:8000] if raw_text else None),
        extracted_merchant=merchant,
        extracted_date=ex_date,
        extracted_amount=ex_amount,
        suggested_category_id=suggested_cat_id,
        status=status_str,
        error_message=error_message,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec
