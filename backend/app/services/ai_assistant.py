import calendar
from datetime import date, timedelta
from decimal import Decimal
from typing import Dict, List, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import safe_percent, to_decimal
from app.models.models import (
    Category,
    ExpenseTransaction,
    IncomeTransaction,
    Loan,
    SavingsGoal,
    Subscription,
    User,
)
from app.services.finance import (
    calculate_financial_health_score,
    get_budget_details,
    subscription_monthly_equivalent,
)


def _month_range(year: int, month: int) -> Tuple[date, date]:
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def gather_user_financial_facts(db: Session, user: User) -> dict:
    """Deterministic DB-backed facts only. The LLM may ONLY explain these numbers."""
    today = date.today()
    cur_start, cur_end = _month_range(today.year, today.month)
    pm_y, pm_m = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
    prev_start, prev_end = _month_range(pm_y, pm_m)

    def _sum_range(model, start: date, end: date) -> Decimal:
        return to_decimal(
            db.query(func.coalesce(func.sum(model.amount), 0))
            .filter(
                model.user_id == user.id,
                model.transaction_date >= start,
                model.transaction_date <= end,
            )
            .scalar()
        )

    cur_inc = _sum_range(IncomeTransaction, cur_start, cur_end)
    cur_exp = _sum_range(ExpenseTransaction, cur_start, cur_end)
    cur_sav = to_decimal(cur_inc - cur_exp)
    cur_sav_rate = safe_percent(cur_sav, cur_inc) if cur_sav > Decimal("0.00") else Decimal("0.00")

    prev_inc = _sum_range(IncomeTransaction, prev_start, prev_end)
    prev_exp = _sum_range(ExpenseTransaction, prev_start, prev_end)
    prev_sav = to_decimal(prev_inc - prev_exp)

    # Category breakdown this month
    cat_rows = (
        db.query(
            Category.name,
            func.coalesce(func.sum(ExpenseTransaction.amount), 0).label("total"),
            func.count(ExpenseTransaction.id).label("cnt"),
        )
        .join(ExpenseTransaction, ExpenseTransaction.category_id == Category.id)
        .filter(
            ExpenseTransaction.user_id == user.id,
            ExpenseTransaction.transaction_date >= cur_start,
            ExpenseTransaction.transaction_date <= cur_end,
        )
        .group_by(Category.name)
        .order_by(func.sum(ExpenseTransaction.amount).desc())
        .all()
    )
    top_categories = [
        {
            "category": r.name,
            "amount": float(to_decimal(r.total)),
            "transactions": int(r.cnt),
            "share_percent": float(safe_percent(to_decimal(r.total), cur_exp)),
        }
        for r in cat_rows
    ]

    budgets = get_budget_details(db, user.id, month_filter=today.strftime("%Y-%m"))
    budget_summary = [
        {
            "name": b["name"],
            "category": b["category_name"],
            "limit": float(b["amount"]),
            "spent": float(b["spent"]),
            "remaining": float(b["remaining"]),
            "utilization_percent": float(b["utilization_percent"]),
            "status": b["status"],
        }
        for b in budgets
    ]

    subs = (
        db.query(Subscription)
        .filter(Subscription.user_id == user.id, Subscription.status == "active")
        .order_by(Subscription.amount.desc())
        .all()
    )
    sub_list = [
        {
            "name": s.name,
            "amount": float(to_decimal(s.amount)),
            "billing_cycle": s.billing_cycle,
            "monthly_equivalent": float(subscription_monthly_equivalent(s.amount, s.billing_cycle)),
            "next_payment_date": s.next_payment_date.isoformat(),
        }
        for s in subs
    ]
    total_sub_monthly = sum((Decimal(str(s["monthly_equivalent"])) for s in sub_list), Decimal("0.00"))

    goals = db.query(SavingsGoal).filter(SavingsGoal.user_id == user.id).all()
    goal_list = [
        {
            "name": g.name,
            "target_amount": float(to_decimal(g.target_amount)),
            "current_amount": float(to_decimal(g.current_amount)),
            "remaining": float(max(Decimal("0.00"), to_decimal(g.target_amount) - to_decimal(g.current_amount))),
            "monthly_contribution": float(to_decimal(g.monthly_contribution)),
            "target_date": g.target_date.isoformat() if g.target_date else None,
            "status": g.status,
        }
        for g in goals
    ]

    loans = db.query(Loan).filter(Loan.user_id == user.id, Loan.status == "active").all()
    total_debt = to_decimal(sum((to_decimal(l.outstanding_balance) for l in loans), Decimal("0.00")))

    health = calculate_financial_health_score(db, user.id)

    return {
        "currency": user.currency,
        "as_of_date": today.isoformat(),
        "current_month": {
            "label": today.strftime("%B %Y"),
            "income": float(cur_inc),
            "expenses": float(cur_exp),
            "net_savings": float(cur_sav),
            "savings_rate_percent": float(cur_sav_rate),
            "top_expense_categories": top_categories[:6],
        },
        "last_month": {
            "label": date(pm_y, pm_m, 1).strftime("%B %Y"),
            "income": float(prev_inc),
            "expenses": float(prev_exp),
            "net_savings": float(prev_sav),
        },
        "budgets_this_month": budget_summary,
        "active_subscriptions": sub_list[:10],
        "subscriptions_monthly_total": float(to_decimal(total_sub_monthly)),
        "savings_goals": goal_list,
        "active_debt_total": float(total_debt),
        "financial_health_score": {
            "overall_score": health["overall_score"],
            "grade": health["grade"],
        },
    }


def _build_deterministic_answer(question: str, facts: dict) -> str:
    q = question.lower()
    cur = facts["currency"]
    cm = facts["current_month"]
    lm = facts["last_month"]
    top_cats = cm["top_expense_categories"]
    budgets = facts["budgets_this_month"]
    subs = facts["active_subscriptions"]
    goals = facts["savings_goals"]

    def fmt(val: float) -> str:
        return f"{cur} {val:,.2f}"

    parts: List[str] = []

    if any(k in q for k in ("spend", "spent", "expense", "how much did i spend")) and "last month" not in q:
        parts.append(
            f"In **{cm['label']}**, your total recorded expenses are **{fmt(cm['expenses'])}** "
            f"against **{fmt(cm['income'])}** in income."
        )
        if top_cats:
            top = top_cats[0]
            parts.append(
                f"Your largest expense category is **{top['category']}** at **{fmt(top['amount'])}** "
                f"({top['share_percent']:.1f}% of this month's spending across {top['transactions']} transaction(s))."
            )
    elif "last month" in q:
        parts.append(
            f"In **{lm['label']}**, you earned **{fmt(lm['income'])}**, spent **{fmt(lm['expenses'])}**, "
            f"and had net savings of **{fmt(lm['net_savings'])}**."
        )
        diff = cm["expenses"] - lm["expenses"]
        if cm["expenses"] > 0 or lm["expenses"] > 0:
            trend = "higher" if diff > 0 else "lower"
            parts.append(f"So far in {cm['label']}, spending is **{fmt(abs(diff))} {trend}** than last month.")
    elif any(k in q for k in ("category", "most of my money", "highest", "top")):
        if top_cats:
            lines = [
                f"- **{c['category']}**: {fmt(c['amount'])} ({c['share_percent']:.1f}%, {c['transactions']} tx)"
                for c in top_cats[:5]
            ]
            parts.append(f"Here is your top spending breakdown for **{cm['label']}**:\n" + "\n".join(lines))
        else:
            parts.append(f"No expense transactions are recorded for {cm['label']} yet.")
    elif any(k in q for k in ("budget", "over budget", "limit")):
        if budgets:
            lines = []
            for b in budgets:
                icon_txt = "EXCEEDED" if b["status"] == "exceeded" else ("APPROACHING" if b["status"] == "approaching" else "SAFE")
                lines.append(
                    f"- **{b['name']}** ({icon_txt}): {fmt(b['spent'])} / {fmt(b['limit'])} ({b['utilization_percent']:.1f}%)"
                )
            parts.append(f"Your **{cm['label']}** budget performance:\n" + "\n".join(lines))
        else:
            parts.append("You haven't created any budgets for this month yet. Setting an overall monthly budget and top-category limits is a great first step.")
    elif any(k in q for k in ("subscription", "recurring", "renewal")):
        if subs:
            lines = [
                f"- **{s['name']}**: {fmt(s['amount'])}/{s['billing_cycle']} (monthly eq: {fmt(s['monthly_equivalent'])}, next due {s['next_payment_date']})"
                for s in subs[:5]
            ]
            parts.append(
                f"Your active subscriptions total roughly **{fmt(facts['subscriptions_monthly_total'])}/month**:\n"
                + "\n".join(lines)
            )
        else:
            parts.append("You have no active subscriptions recorded right now.")
    elif any(k in q for k in ("goal", "target", "reach", "save to reach")):
        if goals:
            lines = []
            today = date.today()
            for g in goals:
                rem = g["remaining"]
                extra = ""
                if g["target_date"] and rem > 0:
                    td = date.fromisoformat(g["target_date"])
                    months_left = max(1, round((td - today).days / 30.0))
                    needed = rem / months_left
                    extra = f" — need approx. **{fmt(needed)}/mo** to reach by {g['target_date']}"
                lines.append(f"- **{g['name']}**: {fmt(g['current_amount'])} / {fmt(g['target_amount'])} ({fmt(rem)} left){extra}")
            parts.append("Here is your savings goals status:\n" + "\n".join(lines))
        else:
            parts.append("You haven't added any savings goals yet. Create a goal on the Savings Goals page to calculate your required monthly contribution.")
    elif any(k in q for k in ("reduce", "cut", "save more", "where can i", "tip", "advice")):
        parts.append(f"Based on your **{cm['label']}** records ({fmt(cm['expenses'])} spent, {cm['savings_rate_percent']:.1f}% savings rate):")
        if top_cats:
            top = top_cats[0]
            parts.append(f"- Cutting **{top['category']}** ({fmt(top['amount'])}) by 10% would free up **{fmt(top['amount'] * 0.10)}/month**.")
        if facts["subscriptions_monthly_total"] > 0:
            parts.append(f"- Review active subscriptions costing **{fmt(facts['subscriptions_monthly_total'])}/month** to cancel any unused services.")
        exceeded = [b for b in budgets if b["status"] == "exceeded"]
        if exceeded:
            parts.append(f"- Focus on exceeded budget(s): {', '.join(b['name'] for b in exceeded)}.")
    else:
        parts.append(
            f"**{cm['label']} Financial Snapshot:**\n"
            f"- Income: **{fmt(cm['income'])}**\n"
            f"- Expenses: **{fmt(cm['expenses'])}**\n"
            f"- Net Savings: **{fmt(cm['net_savings'])}** ({cm['savings_rate_percent']:.1f}% savings rate)\n"
            f"- Active Subscriptions: **{fmt(facts['subscriptions_monthly_total'])}/mo**\n"
            f"- Financial Health Score: **{facts['financial_health_score']['overall_score']}/100 ({facts['financial_health_score']['grade']})**"
        )
        if top_cats:
            parts.append(f"Top expense category: **{top_cats[0]['category']}** ({fmt(top_cats[0]['amount'])}).")

    parts.append("_Note: Powered by deterministic database analytics (no external LLM key configured). Insights are educational suggestions, not financial advice._")
    return "\n\n".join(parts)


def generate_assistant_reply(
    db: Session,
    user: User,
    question: str,
    history: List[dict],
) -> Tuple[str, dict, str]:
    """
    Returns (reply_text, data_context, provider_used).
    NEVER allows the LLM to invent financial figures — all numbers come from gather_user_financial_facts().
    """
    facts = gather_user_financial_facts(db, user)

    system_prompt = (
        "You are MANAGE MONEY's intelligent personal finance assistant. "
        "CRITICAL RULES:\n"
        "1. Use ONLY the verified database figures provided in the JSON FACTS below. NEVER invent, guess, or alter transaction records, balances, or statistics.\n"
        "2. If a requested number is missing or zero, say so honestly.\n"
        "3. Provide concise, actionable, educational budgeting explanations in clean Markdown.\n"
        "4. Include a brief reminder that recommendations are educational suggestions, not certified financial advice.\n"
        f"\nVERIFIED FINANCIAL FACTS (JSON):\n{facts}"
    )

    if settings.GEMINI_API_KEY:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            transcript = []
            for h in history[-6:]:
                transcript.append(f"{h['role'].upper()}: {h['content']}")
            transcript.append(f"USER: {question}")
            resp = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents="\n".join(transcript),
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.2,
                ),
            )
            if resp.text and resp.text.strip():
                return resp.text.strip(), facts, "gemini"
        except Exception:
            pass

    if settings.OPENAI_API_KEY:
        try:
            from openai import OpenAI

            client = OpenAI(api_key=settings.OPENAI_API_KEY)
            msgs = [{"role": "system", "content": system_prompt}]
            for h in history[-6:]:
                msgs.append({"role": h["role"], "content": h["content"]})
            msgs.append({"role": "user", "content": question})
            resp = client.chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=msgs,
                temperature=0.2,
                max_tokens=700,
            )
            content = resp.choices[0].message.content
            if content and content.strip():
                return content.strip(), facts, "openai"
        except Exception:
            pass

    return _build_deterministic_answer(question, facts), facts, "deterministic_fallback"
