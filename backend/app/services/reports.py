import csv
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import safe_percent, to_decimal
from app.models.models import (
    ExpenseTransaction,
    FinancialReport,
    IncomeTransaction,
    SavingsGoal,
    User,
)
from app.services.finance import get_budget_details


def _collect_report_data(db: Session, user: User, report_type: str, date_from: date, date_to: date) -> dict:
    incomes = (
        db.query(IncomeTransaction)
        .filter(
            IncomeTransaction.user_id == user.id,
            IncomeTransaction.transaction_date >= date_from,
            IncomeTransaction.transaction_date <= date_to,
        )
        .order_by(IncomeTransaction.transaction_date.desc())
        .all()
    )
    expenses = (
        db.query(ExpenseTransaction)
        .filter(
            ExpenseTransaction.user_id == user.id,
            ExpenseTransaction.transaction_date >= date_from,
            ExpenseTransaction.transaction_date <= date_to,
        )
        .order_by(ExpenseTransaction.transaction_date.desc())
        .all()
    )

    total_inc = to_decimal(sum((to_decimal(i.amount) for i in incomes), Decimal("0.00")))
    total_exp = to_decimal(sum((to_decimal(e.amount) for e in expenses), Decimal("0.00")))
    net_savings = to_decimal(total_inc - total_exp)
    savings_rate = safe_percent(net_savings, total_inc) if net_savings > Decimal("0.00") else Decimal("0.00")

    cat_totals = defaultdict(lambda: Decimal("0.00"))
    for e in expenses:
        cat_name = e.category.name if e.category else "Other"
        cat_totals[cat_name] += to_decimal(e.amount)
    categories = [
        {"category": k, "amount": float(to_decimal(v)), "share": float(safe_percent(v, total_exp))}
        for k, v in sorted(cat_totals.items(), key=lambda x: x[1], reverse=True)
    ]

    goals = db.query(SavingsGoal).filter(SavingsGoal.user_id == user.id).all()
    budgets = get_budget_details(db, user.id, month_filter=date_from.strftime("%Y-%m"))

    return {
        "currency": user.currency,
        "total_income": float(total_inc),
        "total_expenses": float(total_exp),
        "net_savings": float(net_savings),
        "savings_rate_percent": float(savings_rate),
        "income_count": len(incomes),
        "expense_count": len(expenses),
        "categories": categories,
        "incomes": [
            {
                "date": i.transaction_date.isoformat(),
                "type": "Income",
                "title": i.source,
                "category": i.category.name if i.category else "Income",
                "method": i.payment_method,
                "amount": float(to_decimal(i.amount)),
            }
            for i in incomes
        ],
        "expenses": [
            {
                "date": e.transaction_date.isoformat(),
                "type": "Expense",
                "title": e.merchant,
                "category": e.category.name if e.category else "Expense",
                "method": e.payment_method,
                "amount": float(to_decimal(e.amount)),
            }
            for e in expenses
        ],
        "goals": [
            {
                "name": g.name,
                "target": float(to_decimal(g.target_amount)),
                "saved": float(to_decimal(g.current_amount)),
                "progress": float(safe_percent(to_decimal(g.current_amount), to_decimal(g.target_amount))),
                "status": g.status,
            }
            for g in goals
        ],
        "budgets": [
            {
                "name": b["name"],
                "limit": float(b["amount"]),
                "spent": float(b["spent"]),
                "remaining": float(b["remaining"]),
                "utilization": float(b["utilization_percent"]),
                "status": b["status"],
            }
            for b in budgets
        ],
    }


def _write_csv(path: Path, data: dict, report_type: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Date", "Type", "Merchant/Source", "Category", "Payment Method", f"Amount ({data['currency']})"])
        if report_type != "expense":
            for r in data["incomes"]:
                w.writerow([r["date"], r["type"], r["title"], r["category"], r["method"], f"{r['amount']:.2f}"])
        if report_type != "income":
            for r in data["expenses"]:
                w.writerow([r["date"], r["type"], r["title"], r["category"], r["method"], f"{r['amount']:.2f}"])
        w.writerow([])
        w.writerow(["Summary Metric", f"Value ({data['currency']})"])
        w.writerow(["Total Income", f"{data['total_income']:.2f}"])
        w.writerow(["Total Expenses", f"{data['total_expenses']:.2f}"])
        w.writerow(["Net Savings", f"{data['net_savings']:.2f}"])
        w.writerow(["Savings Rate (%)", f"{data['savings_rate_percent']:.2f}%"])


def _write_xlsx(path: Path, title: str, data: dict, date_from: date, date_to: date) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    header_fill = PatternFill(start_color="065F46", end_color="065F46", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)

    ws.append([f"MANAGE MONEY — {title}"])
    ws["A1"].font = Font(bold=True, size=15, color="065F46")
    ws.append([f"Period: {date_from.isoformat()} to {date_to.isoformat()} | Currency: {data['currency']}"])
    ws.append([])
    ws.append(["Metric", "Value"])
    for cell in ws[4]:
        cell.fill = header_fill
        cell.font = header_font
    ws.append(["Total Income", data["total_income"]])
    ws.append(["Total Expenses", data["total_expenses"]])
    ws.append(["Net Savings", data["net_savings"]])
    ws.append(["Savings Rate (%)", data["savings_rate_percent"]])
    ws.append(["Income Transactions", data["income_count"]])
    ws.append(["Expense Transactions", data["expense_count"]])
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 20

    # Category sheet
    ws_cat = wb.create_sheet("Categories")
    ws_cat.append(["Category", "Total Spent", "Share (%)"])
    for cell in ws_cat[1]:
        cell.fill = header_fill
        cell.font = header_font
    for c in data["categories"]:
        ws_cat.append([c["category"], c["amount"], c["share"]])
    ws_cat.column_dimensions["A"].width = 24
    ws_cat.column_dimensions["B"].width = 16
    ws_cat.column_dimensions["C"].width = 14

    # Transactions sheet
    ws_tx = wb.create_sheet("Transactions")
    ws_tx.append(["Date", "Type", "Merchant/Source", "Category", "Method", "Amount"])
    for cell in ws_tx[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")
    for r in data["incomes"] + data["expenses"]:
        ws_tx.append([r["date"], r["type"], r["title"], r["category"], r["method"], r["amount"]])
    for col, width in [("A", 14), ("B", 12), ("C", 28), ("D", 20), ("E", 16), ("F", 14)]:
        ws_tx.column_dimensions[col].width = width

    # Goals & Budgets
    ws_gb = wb.create_sheet("Goals & Budgets")
    ws_gb.append(["Goal Name", "Saved", "Target", "Progress (%)", "Status"])
    for cell in ws_gb[1]:
        cell.fill = header_fill
        cell.font = header_font
    for g in data["goals"]:
        ws_gb.append([g["name"], g["saved"], g["target"], g["progress"], g["status"]])
    ws_gb.append([])
    ws_gb.append(["Budget Name", "Spent", "Limit", "Utilization (%)", "Status"])
    row_idx = ws_gb.max_row
    for cell in ws_gb[row_idx]:
        cell.fill = header_fill
        cell.font = header_font
    for b in data["budgets"]:
        ws_gb.append([b["name"], b["spent"], b["limit"], b["utilization"], b["status"]])

    wb.save(str(path))


def _write_pdf(path: Path, title: str, user: User, data: dict, date_from: date, date_to: date) -> None:
    doc = SimpleDocTemplate(str(path), pagesize=letter, topMargin=0.6 * inch, bottomMargin=0.6 * inch)
    styles = getSampleStyleSheet()
    story: List = []

    brand_style = ParagraphStyle(
        "Brand", parent=styles["Heading1"], textColor=colors.HexColor("#065F46"), fontSize=18
    )
    sub_style = ParagraphStyle("Sub", parent=styles["Normal"], textColor=colors.HexColor("#475569"), fontSize=10)
    h2_style = ParagraphStyle("H2", parent=styles["Heading2"], textColor=colors.HexColor("#0f172a"), fontSize=13, spaceBefore=12)

    story.append(Paragraph(f"MANAGE MONEY — {title}", brand_style))
    story.append(Paragraph(
        f"Prepared for {user.full_name} ({user.email}) | Period: {date_from.isoformat()} to {date_to.isoformat()} | Currency: {data['currency']}",
        sub_style,
    ))
    story.append(Spacer(1, 14))

    # Summary KPI table
    cur = data["currency"]
    sum_rows = [
        ["Metric", "Value"],
        ["Total Income", f"{cur} {data['total_income']:,.2f}"],
        ["Total Expenses", f"{cur} {data['total_expenses']:,.2f}"],
        ["Net Savings", f"{cur} {data['net_savings']:,.2f}"],
        ["Savings Rate", f"{data['savings_rate_percent']:.2f}%"],
    ]
    t = Table(sum_rows, colWidths=[3 * inch, 2.5 * inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#065F46")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("PADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(t)

    # Bar chart: Income vs Expenses vs Savings
    story.append(Spacer(1, 16))
    story.append(Paragraph("Cashflow Summary Chart", h2_style))
    drawing = Drawing(420, 160)
    bc = VerticalBarChart()
    bc.x = 50
    bc.y = 25
    bc.height = 115
    bc.width = 340
    vals = [
        max(0.0, data["total_income"]),
        max(0.0, data["total_expenses"]),
        max(0.0, data["net_savings"]),
    ]
    bc.data = [vals]
    bc.categoryAxis.categoryNames = ["Income", "Expenses", "Net Savings"]
    bc.bars[0].fillColor = colors.HexColor("#10b981")
    bc.valueAxis.valueMin = 0
    drawing.add(bc)
    story.append(drawing)

    # Category breakdown table
    if data["categories"]:
        story.append(Paragraph("Spending by Category", h2_style))
        cat_rows = [["Category", f"Amount ({cur})", "Share (%)"]]
        for c in data["categories"][:12]:
            cat_rows.append([c["category"], f"{c['amount']:,.2f}", f"{c['share']:.1f}%"])
        ct = Table(cat_rows, colWidths=[2.8 * inch, 1.8 * inch, 1.2 * inch])
        ct.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("PADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(ct)

    # Recent transactions table
    combined = (data["incomes"] + data["expenses"])
    combined.sort(key=lambda x: x["date"], reverse=True)
    if combined:
        story.append(Spacer(1, 10))
        story.append(Paragraph("Transaction Details (up to 40 latest)", h2_style))
        tx_rows = [["Date", "Type", "Merchant/Source", "Category", f"Amount ({cur})"]]
        for r in combined[:40]:
            tx_rows.append([r["date"], r["type"], r["title"][:28], r["category"][:18], f"{r['amount']:,.2f}"])
        txt = Table(tx_rows, colWidths=[0.95 * inch, 0.75 * inch, 2.0 * inch, 1.4 * inch, 1.1 * inch])
        txt.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(txt)

    doc.build(story)


def generate_financial_report(
    db: Session,
    user: User,
    report_type: str,
    fmt: str,
    date_from: date,
    date_to: date,
    title: str | None = None,
) -> FinancialReport:
    report_title = title or f"{report_type.title()} Financial Report ({date_from.isoformat()} to {date_to.isoformat()})"
    data = _collect_report_data(db, user, report_type, date_from, date_to)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    file_name = f"u{user.id}_{report_type}_{stamp}.{fmt}"
    file_path = settings.upload_path / "reports" / file_name

    if fmt == "csv":
        _write_csv(file_path, data, report_type)
    elif fmt == "xlsx":
        _write_xlsx(file_path, report_title, data, date_from, date_to)
    else:
        _write_pdf(file_path, report_title, user, data, date_from, date_to)

    summary = {
        "currency": data["currency"],
        "total_income": data["total_income"],
        "total_expenses": data["total_expenses"],
        "net_savings": data["net_savings"],
        "savings_rate_percent": data["savings_rate_percent"],
        "income_count": data["income_count"],
        "expense_count": data["expense_count"],
    }
    rec = FinancialReport(
        user_id=user.id,
        report_type=report_type,
        format=fmt,
        title=report_title,
        date_from=date_from,
        date_to=date_to,
        file_path=str(file_path),
        summary_json=summary,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec
