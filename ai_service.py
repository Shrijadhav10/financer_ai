from typing import Callable, Optional
import re

from groq import APIStatusError, Groq
from dotenv import load_dotenv
from datetime import datetime
from utils.deployment import get_secret
from utils.helpers import format_inr

load_dotenv()

client = Groq(api_key=get_secret("GROQ_API_KEY"))


def _document_matches_period(doc, month, year, day=None):
    if month is None or year is None:
        return True

    try:
        abbr_month = datetime(year, month, 1).strftime("%b")
    except ValueError:
        return True

    doc_lower = doc.lower()

    if day is not None:
        date_label = f"on {day:02d} {abbr_month} {year}".lower()
        return date_label in doc_lower

    return f" {abbr_month.lower()} {year}" in doc_lower


def _limit_history(history, max_lines=6):
    if not history:
        return ""
    lines = [line for line in history.splitlines() if line.strip()]
    return "\n".join(lines[-max_lines:])


def _build_summary(all_data, compact=False, include_monthly_category=True, verified_monthly_exclusion=None):
    total_spend = round(all_data["price"].sum(), 2)
    monthly = (
        all_data.groupby(all_data['date'].dt.to_period('M'))['price']
        .sum()
        .sort_index()
    )
    monthly = monthly.tail(6)
    monthly_summary = "; ".join(
        f"{period}: {format_inr(val, 2)}" for period, val in monthly.items()
    ) or "No monthly data available."

    monthly_by_category = (
        all_data.assign(month=all_data["date"].dt.to_period("M"))
        .groupby(["month", "category"])["price"]
        .sum()
        .sort_index()
    )
    excluded_categories = set()
    if verified_monthly_exclusion:
        match = re.search(
            r"Excluded categories:\s*(.+)",
            verified_monthly_exclusion,
            re.IGNORECASE,
        )
        if match:
            excluded_categories = {
                item.strip().casefold()
                for item in match.group(1).split(",")
                if item.strip()
            }

    monthly_category_items = [
        (period, category, amount)
        for (period, category), amount in monthly_by_category.items()
        if str(category).casefold() not in excluded_categories
    ][-12:]
    monthly_category_summary = "; ".join(
        f"{period} {category}: {format_inr(amount, 2)}"
        for period, category, amount in monthly_category_items
    ) or "No monthly category data available."

    if compact:
        monthly_category_facts = (
            f"Monthly spend by category (complete for this selection): "
            f"{monthly_category_summary}\n"
            if include_monthly_category
            else ""
        )
        if compact == "general":
            top_categories = (
                all_data.groupby('category')['price']
                .sum()
                .sort_values(ascending=False)
            )
            category_summary = "; ".join(
                f"{cat}: {format_inr(val, 2)}"
                for cat, val in list(top_categories.items())[:10]
            ) or "No category data available."
            yearly_category_totals = (
                all_data.assign(year=all_data["date"].dt.year)
                .groupby(["year", "category"])["price"]
                .sum()
                .sort_index()
            )
            yearly_category_summary = "; ".join(
                f"{year} {category}: {format_inr(amount, 2)}"
                for (year, category), amount in list(yearly_category_totals.items())[-30:]
            ) or "No yearly category data available."
            top_expenses = (
                all_data.groupby("expense")["price"]
                .sum()
                .sort_values(ascending=False)
                .head(10)
            )
            return f"""
Selected records: {len(all_data)}
Total spend: {format_inr(total_spend, 2)}
Date range: {all_data['date'].min().date()} to {all_data['date'].max().date()}
Top categories: {category_summary}
Category spend by year (concise multi-year summary): {yearly_category_summary}
Recent monthly trends (latest 6 months): {monthly_summary}
""".strip()
        return f"""
Selected records: {len(all_data)}
Total spend: {format_inr(total_spend, 2)}
Date range: {all_data['date'].min().date()} to {all_data['date'].max().date()}
Monthly spend (complete for this selection): {monthly_summary}
{monthly_category_facts}
""".strip()

    top_categories = (
        all_data.groupby('category')['price']
        .sum()
        .sort_values(ascending=False)
    )
    category_summary = "; ".join(
        f"{cat}: {format_inr(val, 2)}" for cat, val in top_categories.items()
    ) or "No category data available."

    top_expenses = (
        all_data.groupby("expense")["price"]
        .sum()
        .sort_values(ascending=False)
        .head(10)
    )
    expense_summary = "; ".join(
        f"{expense}: {format_inr(amount, 2)}"
        for expense, amount in top_expenses.items()
    ) or "No expense data available."

    yearly_category_totals = (
        all_data.assign(year=all_data["date"].dt.year)
        .groupby(["year", "category"])["price"]
        .sum()
        .sort_index()
    )
    yearly_category_summary = "; ".join(
        f"{year} {category}: {format_inr(amount, 2)}"
        for (year, category), amount in yearly_category_totals.items()
    ) or "No yearly category data available."

    return f"""
Selected records: {len(all_data)}
Total spend: {format_inr(total_spend, 2)}
Date range: {all_data['date'].min().date()} to {all_data['date'].max().date()}
Spend by category (complete for this selection): {category_summary}
Spend by year and category (complete for this selection): {yearly_category_summary}
Top expenses (complete totals for listed expenses): {expense_summary}
Monthly spend (complete for this selection): {"; ".join(f"{period}: {format_inr(amount, 2)}" for period, amount in all_data.groupby(all_data['date'].dt.to_period('M'))['price'].sum().sort_index().items())}
Monthly spend by category (complete for this selection): {"; ".join(f"{period} {category}: {format_inr(amount, 2)}" for (period, category), amount in all_data.assign(month=all_data['date'].dt.to_period('M')).groupby(['month', 'category'])['price'].sum().sort_index().items())}
""".strip()


def generate_answer_with_memory(
    query,
    db,
    all_data,
    history="",
    month=None,
    year=None,
    day=None,
    on_token: Optional[Callable[[str], None]] = None,
    verified_monthly_exclusion=None,
    focus_label=None,
):
    if all_data.empty:
        period_text = "this period" if month else "the dataset"
        return f"I found no expense records for {period_text}."

    query_lower = query.lower()
    exclusion_pattern = (
        r"\b(?:except|excluding|exclude|other than|not including|apart from)\b"
    )
    monthly_pattern = (
        r"\b(?:monthly|month[- ]wise|month by month|per month|months?|month)\b"
    )
    has_monthly_exclusion_context = bool(
        re.search(exclusion_pattern, query, re.IGNORECASE)
        and re.search(monthly_pattern, query, re.IGNORECASE)
    )
    if (
        not has_monthly_exclusion_context
        and re.search(monthly_pattern, query, re.IGNORECASE)
        and re.search(exclusion_pattern, history, re.IGNORECASE)
    ):
        has_monthly_exclusion_context = True

    has_monthly_context = bool(re.search(monthly_pattern, query, re.IGNORECASE))
    asks_for_transaction_details = re.search(
        r"\b(?:transactions?|records|entries|dates?|when|places|destinations)\b",
        query,
        re.IGNORECASE,
    )
    if has_monthly_exclusion_context or verified_monthly_exclusion:
        context = "No transaction examples are needed; use the verified monthly facts."
    elif asks_for_transaction_details:
        context_rows = []
        for _, row in all_data.sort_values('date', ascending=False).head(20).iterrows():
            date_str = row['date'].strftime("%d %b %Y")
            context_rows.append(
                f"on {date_str}, spent {format_inr(row['price'], 2)} on "
                f"{row['expense']} in category {row['category']}"
            )
        context = "\n".join(context_rows)
    elif year is not None or month is not None:
        context = "No transaction examples are needed; use the verified aggregate facts."
    elif focus_label or re.search(
        r"\b(?:how can i save|how to save|saving money|financial advice|"
        r"budget advice|ways to save)\b",
        query,
        re.IGNORECASE,
    ):
        context = "No transaction examples are needed for this question."
    elif db is not None:
        from embedder import model

        query_embedding = model.encode([query])
        retrieved = db.search(query_embedding, min(3, len(all_data)))
        context = "\n".join(str(document)[:300] for document in retrieved[:3])
    else:
        context = "No transaction examples are available for this question."

    is_period_specific = (
        has_monthly_exclusion_context
        or has_monthly_context
        or year is not None
        or month is not None
        or bool(verified_monthly_exclusion)
    )
    summary_mode = (
        True
        if is_period_specific and (has_monthly_exclusion_context or has_monthly_context or month is not None or verified_monthly_exclusion)
        else "general"
    )
    verified_facts = _build_summary(
        all_data,
        compact=summary_mode,
        include_monthly_category=True,
        verified_monthly_exclusion=verified_monthly_exclusion,
    )
    date_context = "The selected records are the complete dataset available for this question."
    if year is not None and month is None:
        date_context = f"The selected records are filtered to {year}."
    elif month is not None and year is not None:
        month_name = datetime(year, month, 1).strftime("%B")
        if day is not None:
            date_context = (
                f"The selected records are filtered to {day} {month_name} {year}."
            )
        else:
            date_context = f"The selected records are filtered to {month_name} {year}."

    exclusion_facts = (
        f"\nVERIFIED MONTHLY EXCLUSION RESULTS (calculated in Python):\n"
        f"{verified_monthly_exclusion}\n"
        if verified_monthly_exclusion
        else ""
    )
    history = _limit_history(history)
    prompt = f"""Current date: {datetime.now().date()}

{date_context}

VERIFIED FACTS (calculated from all selected records in Python):
{verified_facts}

FOCUSED RECORDS:
{focus_label or "No category or expense filter was applied."}

{exclusion_facts}
RETRIEVED TRANSACTION EXAMPLES (may be incomplete; do not use these to calculate totals):
{context}

RECENT CONVERSATION:
{history or "No previous conversation."}

CURRENT USER QUESTION (this is the highest-priority instruction):
{query}
"""

    answer_parts = []
    try:
        stream = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are the user's personal financial advisor. Use the supplied "
                        "multi-year financial history to explain past patterns and support "
                        "future decisions, while making clear that forecasts are estimates. "
                        "Be crisp, clear, and easy to understand. Answer only the current "
                        "user question; use older conversation only when it is clearly a "
                        "follow-up. For greetings, greet briefly and ask how you can help. "
                        "Treat the named categories as exclusions, not as the requested "
                        "category. "
                        "The verified facts were computed from the user's records in Python; "
                        "treat them as the source of truth. Use verified monthly exclusion "
                        "results as-is and do not recalculate them. For percentages, use "
                        "the complete category totals and total spend from the verified "
                        "facts for the same selected period. "
                        "Retrieved transactions are partial examples, not the full ledger. "
                        "All amounts are Indian rupees; use Indian digit grouping, not "
                        "million/billion abbreviations or western grouping. Lead with the "
                        "direct answer and use as much detail as the question needs. Never "
                        "output code unless requested. Complete requested lists and "
                        "explanations rather than stopping mid-answer. If the records do "
                        "not support an answer, say so."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            stream=True,
        )
        finish_reason = None
        for chunk in stream:
            choice = chunk.choices[0]
            if getattr(choice, "finish_reason", None):
                finish_reason = choice.finish_reason
            content = getattr(choice.delta, "content", None)
            if content:
                answer_parts.append(content)
                if on_token is not None:
                    on_token(content)
    except APIStatusError as error:
        if error.status_code == 413:
            return (
                "I couldn't send this much context to the AI service. "
                "Please narrow the question to a specific year or shorter period."
            )
        raise

    answer = "".join(answer_parts).strip()
    if not answer:
        return (
            "The AI service returned an empty answer. Please try asking again "
            "with a little more detail."
        )
    if finish_reason == "length":
        truncation_notice = (
            "\n\nThe AI answer reached its response limit before finishing. "
            "Ask me to continue or narrow the question to a shorter period."
        )
        if on_token is not None:
            on_token(truncation_notice)
        return answer + truncation_notice
    return answer
