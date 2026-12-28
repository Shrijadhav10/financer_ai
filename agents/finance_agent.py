import re
from typing import Callable, Optional

import pandas as pd

from components.query_rewriter import resolve_query
from agents.intent_router import detect_intent
from utils.date_extractor import (
    extract_date_filter,
    extract_months,
    filter_by_date,
    get_month_year_text,
    get_day_month_year_text,
)
from utils.helpers import format_inr

from agents.answer_router import build_answer_router, route_answer
from tools.expense_tools import (
    get_total_spend,
    get_category_spend,
    get_top_categories,
    get_item_spend,
    get_item_spend_detailed,
)

from tools.analytics_tools import (
    detect_overspending,
    savings_suggestions,
    forecast_spending,
    calculate_purchase_affordability,
    spending_trend,
)

from ai_service import generate_answer_with_memory


def _find_requested_category(query, df):
    categories = sorted(
        (str(category) for category in df["category"].dropna().unique()),
        key=len,
        reverse=True,
    )
    query_lower = query.lower()

    for category in categories:
        category_forms = [category.lower()]
        if not category.lower().endswith("s"):
            category_forms.append(f"{category.lower()}s")

        for category_form in category_forms:
            if re.search(
                rf"(?<!\w){re.escape(category_form)}(?!\w)",
                query_lower,
            ):
                return category

    return None


def _find_excluded_categories(query, df):
    exclusion_match = re.search(
        r"\b(?:except(?:\s+for)?|excluding|exclude|other than|not including|apart from)\b(.*)",
        query,
        re.IGNORECASE,
    )
    if not exclusion_match:
        return []

    exclusion_clause = re.split(
        r"\b(?:then|how much|what|give|show|list|tell|calculate|monthly|month)\b",
        exclusion_match.group(1),
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    clause_tokens = set(re.findall(r"[a-z]+", exclusion_clause.casefold()))
    excluded = []

    for category in df["category"].dropna().unique():
        category_name = str(category)
        category_tokens = re.findall(r"[a-z]+", category_name.casefold())
        normalized_name = " ".join(category_tokens)
        if not category_tokens:
            continue

        full_name_match = re.search(
            rf"(?<!\w){re.escape(normalized_name)}(?!\w)",
            " ".join(re.findall(r"[a-z]+", exclusion_clause.casefold())),
        )
        if full_name_match or category_tokens[-1] in clause_tokens:
            excluded.append(category_name)

    return excluded


def _monthly_exclusion_facts(df, excluded_categories):
    category_mask = df["category"].astype(str).str.casefold().isin(
        {category.casefold() for category in excluded_categories}
    )
    month = df["date"].dt.to_period("M")
    monthly_total = df.groupby(month)["price"].sum().sort_index()
    monthly_excluded = df.loc[category_mask].groupby(month[category_mask])["price"].sum()
    monthly_remaining = monthly_total.subtract(monthly_excluded, fill_value=0)
    monthly_lines = [
        f"{period}: {format_inr(amount, 2)}"
        for period, amount in monthly_remaining.items()
    ]
    return (
        f"Excluded categories: {', '.join(excluded_categories)}\n"
        "Verified monthly spend after exclusions (calculated in Python):\n"
        + "\n".join(monthly_lines)
    )


def _is_standalone_period_expense_query(query):
    if not re.search(
        r"\b(?:expense|expenses|spending|expenditure)\b",
        query,
        re.IGNORECASE,
    ):
        return False

    if re.search(
        r"\b(?:places?|destinations?|items?|transactions?|records?|entries?)\b",
        query,
        re.IGNORECASE,
    ):
        return False

    _, year, _ = extract_date_filter(query)
    return year is not None


def _is_monthly_breakdown_query(query):
    return bool(
        re.search(
            r"\b(?:monthly|month[- ]wise|monthwise|month by month|per month|each month)\b",
            query,
            re.IGNORECASE,
        )
    )


def _inherit_history_context(query, history, df):
    if not history:
        return query

    category = _find_requested_category(query, df)
    if (
        category is None
        and not _is_standalone_period_expense_query(query)
        and not _is_monthly_breakdown_query(query)
    ):
        for line in reversed(history.splitlines()):
            category = _find_requested_category(line, df)
            if category is not None:
                query = f"{query} about {category}"
                break

    _, year, _ = extract_date_filter(query)
    has_all_time_scope = re.search(
        r"\b(all time|overall|ever|entire history)\b",
        query.lower(),
    )
    if year is None and not has_all_time_scope:
        for line in reversed(history.splitlines()):
            month, year, day = extract_date_filter(line)
            if year is None:
                continue

            if day is not None and month is not None:
                query = f"{query} on {day} {month} {year}"
            elif month is not None:
                query = f"{query} in {get_month_year_text(month, year)}"
            else:
                query = f"{query} in {year}"
            break

    return query


def _category_spend_response(query, df, category):
    month, year, day = extract_date_filter(query)
    filtered_df = filter_by_date(df, month, year, day)
    date_text = get_day_month_year_text(month, year, day)

    if filtered_df.empty:
        return f"No spending data found for {date_text}."

    amount = get_category_spend(filtered_df, category)
    if year is None:
        date_text = "all time"

    return f"Your {category.title()} spending for {date_text} is {format_inr(amount)}"


def _category_year_breakdown(df, category):
    matching = df[
        df["category"].astype(str).str.casefold() == category.casefold()
    ]
    if matching.empty:
        return f"No {category.title()} spending data found."

    yearly_totals = (
        matching.groupby(matching["date"].dt.year)["price"]
        .sum()
        .sort_index()
    )
    lines = [
        f"{year}: {format_inr(amount)}"
        for year, amount in yearly_totals.items()
    ]
    return f"{category.title()} spending by year:\n" + "\n".join(lines)


def _category_transaction_list(query, df, category):
    month, year, day = extract_date_filter(query)
    filtered_df = filter_by_date(df, month, year, day)
    matching = filtered_df[
        filtered_df["category"].astype(str).str.casefold() == category.casefold()
    ].sort_values("date")

    date_text = get_day_month_year_text(month, year, day)
    if matching.empty:
        return f"No {category.title()} transactions found for {date_text}."

    if year is None:
        date_text = "all time"

    transactions = [
        f"- {row['date'].strftime('%d %b %Y')}: {row['expense']} — {format_inr(row['price'], 2)}"
        for _, row in matching.iterrows()
    ]
    return (
        f"{category.title()} transactions for {date_text} "
        f"({len(transactions)}):\n"
        + "\n".join(transactions)
    )


def _item_transaction_dates(query, df, item_name):
    month, year, day = extract_date_filter(query)
    filtered_df = filter_by_date(df, month, year, day)
    item_data = get_item_spend_detailed(filtered_df, item_name)
    if not item_data:
        return f"No spending found for '{item_name}' {get_day_month_year_text(month, year, day)}."

    date_period = (
        get_day_month_year_text(month, year, day)
        if day
        else get_month_year_text(month, year)
        if month
        else "overall"
    )
    transactions = "\n".join(
        f"- {transaction['date'].strftime('%d-%b-%Y')}: "
        f"{transaction['expense']} — {format_inr(transaction['amount'], 2)}"
        for transaction in item_data["transactions"]
    )
    return (
        f"Transactions for '{item_name}' ({date_period}) "
        f"({item_data['count']}):\n{transactions}"
    )


def _trailing_month_count(query):
    match = re.search(
        r"\b(?:last|past|previous)\s+(\d{1,2})\s+months?\b",
        query,
        re.IGNORECASE,
    )
    if not match:
        return None

    month_count = int(match.group(1))
    return month_count if 1 <= month_count <= 36 else None


def _trailing_monthly_spend_response(query, df):
    month_count = _trailing_month_count(query)
    if (
        month_count is None
        or not re.search(r"\b(?:spend|spent|spending|expense|expenses)\b", query, re.I)
        or _find_requested_category(query, df) is not None
        or re.search(
            r"\b(?:except|excluding|exclude|other than|not including|apart from|"
            r"transaction|transactions|records|entries|when|dates?)\b",
            query,
            re.IGNORECASE,
        )
    ):
        return None

    end_date = pd.Timestamp.now().normalize()
    start_date = end_date - pd.DateOffset(months=month_count)
    period_range = pd.period_range(
        start=start_date.to_period("M"),
        end=end_date.to_period("M"),
        freq="M",
    )
    selected = df.loc[
        df["date"].between(start_date, end_date, inclusive="both")
    ]
    totals = selected.groupby(selected["date"].dt.to_period("M"))["price"].sum()

    lines = []
    for period in period_range:
        if period in totals.index:
            lines.append(f"{period.strftime('%b %Y')}: {format_inr(totals[period], 2)}")
        else:
            lines.append(f"{period.strftime('%b %Y')}: No transactions recorded")

    return (
        f"Monthly spending for the last {month_count} months "
        f"({start_date.strftime('%d %b %Y')} – {end_date.strftime('%d %b %Y')}). "
        "The first and last month may be partial:\n"
        + "\n".join(lines)
        + f"\nTotal recorded spend: {format_inr(selected['price'].sum(), 2)}"
    )


def _yearly_monthly_spend_response(query, df):
    if not _is_monthly_breakdown_query(query):
        return None

    _, year, _ = extract_date_filter(query)
    if year is None:
        year_match = re.search(r"\b(20\d{2})\b", query)
        if year_match:
            year = int(year_match.group(1))

    if (
        year is None
        or _find_requested_category(query, df) is not None
        or re.search(
            r"\b(?:except|excluding|exclude|other than|not including|apart from|"
            r"transaction|transactions|records|entries|when|dates?)\b",
            query,
            re.IGNORECASE,
        )
    ):
        return None

    selected = df.loc[df["date"].dt.year == year]
    totals = selected.groupby(selected["date"].dt.month)["price"].sum()
    current_period = pd.Timestamp.now().to_period("M")
    lines = []
    for month_number in range(1, 13):
        month_label = pd.Timestamp(year=year, month=month_number, day=1).strftime("%B")
        if month_number in totals.index:
            lines.append(
                f"{month_label}: {format_inr(totals[month_number], 2)}"
            )
        elif pd.Period(year=year, month=month_number, freq="M") > current_period:
            lines.append(f"{month_label}: Not elapsed")
        else:
            lines.append(f"{month_label}: No records in the loaded data")

    return (
        f"Month-wise spend for {year} (based on loaded records):\n"
        + "\n".join(lines)
        + f"\nTotal recorded spend for {year}: "
        + format_inr(selected["price"].sum(), 2)
    )


def _generate_llm_response(
    query,
    df,
    db,
    history,
    category,
    month,
    year,
    day,
    on_token,
):
    filtered_df = filter_by_date(df, month, year, day)
    if category is not None:
        filtered_df = filtered_df[
            filtered_df["category"].astype(str).str.casefold()
            == category.casefold()
        ]

    return generate_answer_with_memory(
        query,
        db,
        filtered_df,
        history,
        month,
        year,
        day,
        on_token=on_token,
    )


def _run_finance_agent_impl(
    query,
    df,
    db,
    history="",
    on_token: Optional[Callable[[str], None]] = None,
    intent_override=None,
    calculations_only=False,
):
    force_llm = bool(
        re.search(
            r"\b(?:use\s+llm|use\s+ai|ask\s+ai|ai\s+answer)\b",
            query,
            flags=re.IGNORECASE,
        )
    )
    query = re.sub(
        r"\b(?:use\s+llm|use\s+ai|ask\s+ai|ai\s+answer|llm)\b",
        "",
        query,
        flags=re.IGNORECASE,
    )
    query = re.sub(r"^[\s:,\-]+", "", query).strip()

    query_lower = query.lower()
    mentioned_months = extract_months(query)
    if re.fullmatch(
        r"(?:hi|hello|hey|good morning|good afternoon|good evening)[!. ]*",
        query_lower,
    ):
        return "Hi! What would you like to know about your finances?"

    if not force_llm:
        monthly_spend_response = _trailing_monthly_spend_response(query, df)
        if monthly_spend_response is not None:
            return monthly_spend_response

        yearly_monthly_response = _yearly_monthly_spend_response(query, df)
        if yearly_monthly_response is not None:
            return yearly_monthly_response

    item_dates_match = re.search(
        r"\bwhen\b.*?\b(?:spend|spent|purchase|bought)\b.*?\bon\s+(.+?)\s*[?.!]*$",
        query,
        re.IGNORECASE,
    )
    if item_dates_match and not force_llm:
        item_name = item_dates_match.group(1).strip()
        return _item_transaction_dates(query, df, item_name)

    asks_for_personal_advice = bool(
        re.search(
            r"\b(?:how\s+(?:can|could|do)\s+i\s+save|how\s+to\s+save|"
            r"save\s+money|saving\s+money|ways?\s+to\s+save|"
            r"budget(?:ing)?\s+advice|financial\s+advice|"
            r"advice|advise|recommend(?:ation)?s?)\b",
            query,
            re.IGNORECASE,
        )
    )
    asks_for_general_overview = bool(
        re.search(
            r"\b(?:overview|high[- ]level|summary|summari[sz]e|overall picture)\b",
            query,
            re.IGNORECASE,
        )
        and _find_requested_category(query, df) is None
    )
    if (asks_for_personal_advice or asks_for_general_overview) and not re.search(
        r"\b(?:can i afford|should i buy|purchase advice|buying)\b",
        query,
        re.IGNORECASE,
    ):
        month, year, day = extract_date_filter(query)
        period_data = filter_by_date(df, month, year, day)
        return generate_answer_with_memory(
            query,
            db,
            period_data,
            history="",
            month=month,
            year=year,
            day=day,
            on_token=on_token,
        )

    history_lower = history.lower()
    has_exclusion_context = bool(
        re.search(
            r"\b(?:except|excluding|exclude|other than|not including|apart from)\b",
            query_lower,
        )
        or (
            not calculations_only
            and re.search(
                r"\b(?:except|excluding|exclude|other than|not including|apart from)\b",
                history_lower,
            )
        )
    )
    asks_for_all_spending = re.search(
        r"\b(?:all|overall|total)\s+(?:of\s+)?(?:my\s+)?(?:spending|expenses)\b"
        r"|\bmy\s+(?:spending|expenses)\b",
        query_lower,
    )
    asks_for_monthly_breakdown = re.search(
        r"\b(?:monthly|month[- ]wise|month by month|per month|"
        r"(?:last|this|current)\s+(?:\d+\s+)?months?)\b",
        query_lower,
    )
    has_spending_request = re.search(
        r"\b(spend|spent|spending|expense|expenses)\b",
        query_lower,
    )
    if has_exclusion_context and (
        asks_for_all_spending
        or asks_for_monthly_breakdown
        or has_spending_request
    ):
        month, year, day = extract_date_filter(query)
        period_data = filter_by_date(df, month, year, day)
        monthly_exclusion_facts = None
        if asks_for_monthly_breakdown:
            exclusion_query = (
                query
                if re.search(
                    r"\b(?:except|excluding|exclude|other than|not including|apart from)\b",
                    query_lower,
                )
                else history
            )
            excluded_categories = _find_excluded_categories(
                exclusion_query,
                period_data,
            )
            if excluded_categories:
                monthly_exclusion_facts = _monthly_exclusion_facts(
                    period_data,
                    excluded_categories,
                )
        if calculations_only:
            exclusion_query = (
                query
                if re.search(
                    r"\b(?:except|excluding|exclude|other than|not including|apart from)\b",
                    query_lower,
                )
                else history
            )
            excluded_categories = _find_excluded_categories(
                exclusion_query,
                period_data,
            )
            if not excluded_categories:
                return (
                    "I couldn't identify the excluded categories. "
                    "Please name the categories exactly as they appear in your data."
                )
            if asks_for_monthly_breakdown:
                return _monthly_exclusion_facts(period_data, excluded_categories)
            category_mask = period_data["category"].astype(str).str.casefold()
            excluded_names = {name.casefold() for name in excluded_categories}
            remaining = period_data.loc[~category_mask.isin(excluded_names)]
            return (
                f"Total spend excluding {', '.join(excluded_categories)}: "
                f"{format_inr(remaining['price'].sum())}"
            )
        return generate_answer_with_memory(
            query,
            db,
            period_data,
            history,
            month,
            year,
            day,
            on_token=on_token,
            verified_monthly_exclusion=monthly_exclusion_facts,
        )

    if force_llm:
        month, year, day = extract_date_filter(query)
        if len(mentioned_months) > 1:
            period_data = df[
                df["date"].dt.month.isin(mentioned_months)
                & (df["date"].dt.year == year)
            ]
            month = None
            day = None
        else:
            period_data = filter_by_date(df, month, year, day)
        focus_label = None
        category = _find_requested_category(query, period_data)
        if category is not None:
            period_data = period_data[
                period_data["category"].astype(str).str.casefold()
                == category.casefold()
            ]
            focus_label = f"category '{category}'"
        else:
            item_match = re.search(
                r"\b(?:spend|spent|spending)\b.*?\bon\s+([a-z0-9_-]+)\b",
                query,
                re.IGNORECASE,
            )
            if item_match:
                item_name = item_match.group(1)
                period_data = period_data[
                    period_data["expense"].astype(str).str.contains(
                        re.escape(item_name),
                        case=False,
                        na=False,
                    )
                ]
                focus_label = (
                    f"expense descriptions containing '{item_name}'"
                )
        generation_options = {}
        if focus_label is not None:
            generation_options["focus_label"] = focus_label
        return generate_answer_with_memory(
            query,
            db,
            period_data,
            history,
            month,
            year,
            day,
            on_token=on_token,
            **generation_options,
        )

    if history and len(mentioned_months) <= 1:
        if (
            not _is_standalone_period_expense_query(query)
            and not _is_monthly_breakdown_query(query)
        ):
            query = resolve_query(query, history)
        query = _inherit_history_context(query, history, df)

    if not force_llm:
        yearly_monthly_response = _yearly_monthly_spend_response(query, df)
        if yearly_monthly_response is not None:
            return yearly_monthly_response

    category = _find_requested_category(query, df)
    query_lower = query.lower()
    has_spend_request = re.search(r"\b(spend|spent|spending|expense|expenses)\b", query_lower)
    asks_for_ranking = re.search(
        r"\b(top|most|highest|rank|ranking|compare|comparison)\b",
        query_lower,
    )
    month, year, day = extract_date_filter(query)
    asks_for_year_breakdown = re.search(
        r"\b(?:by|per|each)\s+year\b",
        query_lower,
    )
    asks_for_transaction_list = re.search(
        r"\b(list|transactions?|records|entries|details|places|destinations)\b",
        query_lower,
    )
    if category is not None and asks_for_transaction_list and not asks_for_ranking:
        return _category_transaction_list(query, df, category)

    asks_for_percentage = re.search(
        r"\b(percent(?:age)?|pct|share|proportion|portion)\b|%",
        query_lower,
    )
    if asks_for_percentage:
        period_data = filter_by_date(df, month, year, day)
        if calculations_only:
            category = _find_requested_category(query, period_data)
            if category is None:
                return (
                    "Which category's share should I calculate? "
                    "Please name a category."
                )
            total = get_total_spend(period_data)
            category_total = get_category_spend(period_data, category)
            percentage = category_total / total * 100 if total else 0
            return (
                f"{category.title()} is {percentage:.2f}% of spending "
                f"({format_inr(category_total)} of {format_inr(total)})."
            )
        return generate_answer_with_memory(
            query,
            db,
            period_data,
            history,
            month,
            year,
            day,
            on_token=on_token,
        )

    asks_for_analysis = re.search(
        r"\b(analy[sz]e|analysis|insights?|patterns?|explain|why)\b",
        query_lower,
    )
    if asks_for_analysis and len(mentioned_months) > 1:
        _, year, _ = extract_date_filter(query)
        period_data = df[
            df["date"].dt.month.isin(mentioned_months)
            & (df["date"].dt.year == year)
        ]
        return generate_answer_with_memory(
            query,
            db,
            period_data,
            history,
            month=None,
            year=year,
            day=None,
            on_token=on_token,
        )

    if asks_for_analysis and not asks_for_ranking:
        return _generate_llm_response(
            query,
            df,
            db,
            history,
            category,
            month,
            year,
            day,
            on_token,
        )

    if (
        category is not None
        and has_spend_request
        and not asks_for_ranking
    ):
        if asks_for_year_breakdown and year is None:
            return _category_year_breakdown(df, category)
        if year is not None:
            return _category_spend_response(query, df, category)
    
    intent = intent_override or detect_intent(query)

    if intent == "TOTAL_SPEND":
        total = get_total_spend(df)
        return f"Your total spending is {format_inr(total)}"

    elif intent == "DATE_SPEND":
        month, year, day = extract_date_filter(query)
        filtered_df = filter_by_date(df, month, year, day)

        if filtered_df.empty:
            date_text = get_day_month_year_text(month, year, day)
            return f"No spending data found for {date_text}."

        total = get_total_spend(filtered_df)
        date_text = get_day_month_year_text(month, year, day)
        return f"Your spending on {date_text} is {format_inr(total)}"

    elif intent == "MONTHLY_SPEND":
        month, year, day = extract_date_filter(query)
        filtered_df = filter_by_date(df, month, year, day)

        if filtered_df.empty:
            date_text = get_month_year_text(month, year)
            return f"No spending data found for {date_text}."

        total = get_total_spend(filtered_df)
        date_text = get_month_year_text(month, year)
        return f"Your spending in {date_text} is {format_inr(total)}"

    elif intent == "CATEGORY_SPEND":
        category = _find_requested_category(query, df)
        if category is None:
            available_categories = sorted(
                (str(value).title() for value in df["category"].dropna().unique()),
                key=str.casefold,
            )
            category_list = ", ".join(available_categories)
            return (
                "Which category would you like me to total?"
                if not category_list
                else f"Which category would you like me to total? Available categories: {category_list}."
            )

        return _category_spend_response(query, df, category)

    elif intent == "ITEM_SPEND":
        # Extract item name from query
        # Try to find quoted text first
        quoted_match = re.search(r'["\']([^"\']+)["\']', query)
        item_name = quoted_match.group(1) if quoted_match else None
        
        # If no quotes, try to extract common patterns like "on X", "for X", "spent on X"
        if not item_name:
            patterns = [
                r'spent on (\w+)',
                r'spent on ([^\?\.\!]+?)(?:\?|$)',
                r'on (\w+)',
                r'for (\w+)',
                r'how much.*?(\w+)',
                r'how much.*?(\w[\w\s]*)',
            ]
            for pattern in patterns:
                match = re.search(pattern, query.lower())
                if match:
                    item_name = match.group(1).strip()
                    break
        
        if not item_name:
            # Try to use context from history if available
            if history and "on " in query.lower():
                return "I couldn't identify which item you're asking about. Try asking like: 'How much did I spend on athithi?' or 'What's my spending on banana?'"
            return "I couldn't identify which item you're asking about. Try asking like: 'How much did I spend on athithi?' or 'What's my spending on banana?'"
        
        month, year, day = extract_date_filter(query)
        
        # If no date in current query, try to extract from history context
        if month is None and year is None and history:
            # Look for date references in recent history
            if "june" in history.lower() and "2026" in history.lower():
                month, year = 6, 2026
            elif "last month" in history.lower():
                from datetime import datetime, timedelta
                today = datetime.now()
                last_month = today - timedelta(days=30)
                month, year = last_month.month, last_month.year
        
        filtered_df = filter_by_date(df, month, year, day)
        
        # Check if user is asking for dates/details
        asking_for_dates = any(keyword in query.lower() for keyword in [
            "when", "date", "dates", "which date", "on what date", 
            "specific date", "all dates", "list", "transactions", "details", "breakdown"
        ])
        
        if asking_for_dates:
            # Use detailed transaction data
            item_data = get_item_spend_detailed(filtered_df, item_name)
            
            if not item_data:
                date_period = get_day_month_year_text(month, year, day) if day else (get_month_year_text(month, year) if month else "overall")
                return f"No spending found for '{item_name}' {date_period}."
            
            date_period = get_day_month_year_text(month, year, day) if day else (get_month_year_text(month, year) if month else "overall")
            
            response = f"**Detailed Spending on '{item_name.title()}' ({date_period}):**\n\n"
            response += f"📊 **Summary:**\n"
            response += f"- Total: {format_inr(item_data['total'])}\n"
            response += f"- Transactions: {item_data['count']}\n"
            response += f"- Average per transaction: {format_inr(item_data['average'])}\n\n"
            
            response += f"📋 **Transaction Details:**\n"
            for i, txn in enumerate(item_data['transactions'], 1):
                date_str = txn['date'].strftime('%d-%b-%Y') if hasattr(txn['date'], 'strftime') else str(txn['date'])
                response += f"\n{i}. **{date_str}** - {format_inr(txn['amount'], 2)} ({txn['expense']})"
            
            return response
        else:
            # Use summary data (faster)
            item_data = get_item_spend(filtered_df, item_name)
            
            if item_data["count"] == 0:
                date_period = get_day_month_year_text(month, year, day) if day else (get_month_year_text(month, year) if month else "overall")
                return f"No spending found for '{item_name}' {date_period}."
            
            date_period = get_day_month_year_text(month, year, day) if day else (get_month_year_text(month, year) if month else "overall")
            
            response = f"**Spending on '{item_name.title()}' ({date_period}):**\n\n"
            response += f"- Total: {format_inr(item_data['total'])}\n"
            response += f"- Transactions: {item_data['count']}\n"
            response += f"- Average per transaction: {format_inr(item_data['average'])}"
            
            if item_data['count'] > 0:
                response += f"\n\n💡 _Tip: Ask 'When did I spend on {item_name}?' for dates_"
            
            return response

    elif intent == "TOP_CATEGORY_SPEND":
        month, year, day = extract_date_filter(query)
        filtered_df = filter_by_date(df, month, year, day)
        categories = get_top_categories(filtered_df)

        if categories.empty:
            return "No spending categories found in the selected period."

        top_items = list(categories.items())[:5]
        top_lines = [f"{cat}: {format_inr(val)}" for cat, val in top_items]
        period_text = get_day_month_year_text(month, year, day) if day else get_month_year_text(month, year) if month else "all time"
        return f"Top spending categories for {period_text}:\n" + "\n".join(top_lines)

    elif intent == "FORECAST":
        month, year, day = extract_date_filter(query)
        filtered_df = filter_by_date(df, month, year, day)
        forecast = forecast_spending(filtered_df, periods=6)

        if not forecast:
            return "Not enough historical spending data to generate a forecast."

        forecast_lines = [f"{period}: {format_inr(amount)}" for period, amount in forecast]
        return "Spending forecast for the next 6 months:\n" + "\n".join(forecast_lines)

    elif intent in {"SAVINGS", "OVESPENDING"}:
        return generate_answer_with_memory(
            query,
            db,
            df,
            history,
            month,
            year,
            day,
            on_token=on_token,
        )

    elif intent == "PURCHASE_ADVICE":
        from datetime import datetime

        price_match = re.search(r'(\d+(?:,\d{3})*(?:\.\d{2})?)', query.replace(',', ''))
        target_price = float(price_match.group(1)) if price_match else None

        if not target_price:
            return "I couldn't find the price of the item. Please mention the price clearly (e.g., '269000 Rs' or '2,69,000')."

        month, year, day = extract_date_filter(query)
        months_until = 1
        if month is not None and year is not None:
            today = datetime.now()
            target_date = datetime(year, month, 1)
            if target_date > today:
                delta = (target_date - today).days
                months_until = max(1, round(delta / 30))

        affordability = calculate_purchase_affordability(df, target_price, months_until)
        if not affordability:
            return "Not enough spending data to analyze affordability."

        trend = spending_trend(df, 6)
        total_spend = get_total_spend(df)
        avg_monthly = affordability["avg_monthly_spend"]

        response = f"""
**Purchase Analysis: Item Price {format_inr(target_price)}**

**Your Spending Profile:**
- Average monthly spend: {format_inr(avg_monthly)}
- Total historical spend: {format_inr(total_spend)}
- {trend}

**Affordability Check ({months_until} month{'s' if months_until > 1 else ''} to save):**
- Monthly savings needed: {format_inr(affordability['monthly_needed_to_save'])}
- Your current monthly surplus: {format_inr(affordability['monthly_surplus'])}

**Recommendation:**
"""

        if affordability["is_affordable"]:
            response += f"✅ **You CAN afford this purchase!** Your current spending allows you to save {format_inr(affordability['monthly_surplus'])} extra per month. You can buy the bike in {months_until} month(s) by reducing discretionary spending slightly."
        else:
            shortfall = abs(affordability["monthly_surplus"])
            months_needed = round(target_price / avg_monthly)
            response += f"❌ **Currently tight.** You'd need to save {format_inr(affordability['monthly_needed_to_save'])}/month, but currently spend {format_inr(avg_monthly)}/month. You can afford it in about {int(months_needed)} months if you:"
            response += f"\n  1. Cut unnecessary expenses by {format_inr(shortfall)}/month\n  2. Redirect that towards savings\n  3. Or wait {int(months_needed)} months and buy from regular savings"

        response += f"\n\n**Action Steps:**\n1. Track discretionary spending (dining out, entertainment)\n2. Set automatic savings of {format_inr(affordability['monthly_needed_to_save'])} per month\n3. Monitor progress monthly"

        return response

    elif intent == "FINANCIAL_ADVICE":
        return generate_answer_with_memory(
            query,
            db,
            df,
            history,
            month,
            year,
            day,
            on_token=on_token,
        )

    else:
        return _generate_llm_response(
            query,
            df,
            db,
            history,
            category,
            month,
            year,
            day,
            on_token,
        )


CALCULATION_ONLY_HELP = (
    "I can calculate totals, date-specific or category spending, top categories, "
    "item transaction dates, monthly exclusions, category percentages, and "
    "spending forecasts. Choose Auto or AI explanation for advice and open-ended "
    "analysis."
)


def _auto_answer(query, context):
    return _run_finance_agent_impl(
        query,
        context["df"],
        context["db"],
        context["history"],
        context["on_token"],
    )


def _ai_answer(query, context):
    return _run_finance_agent_impl(
        f"Use AI: {query}",
        context["df"],
        context["db"],
        context["history"],
        context["on_token"],
    )


def _calculation_intent(query, df):
    lowered = query.casefold()
    month, year, _ = extract_date_filter(query)
    if re.search(r"\b(?:forecast|predict)\b", lowered):
        return "FORECAST"
    if re.search(r"\b(?:top|most|highest|rank|ranking)\b", lowered):
        return "TOP_CATEGORY_SPEND"

    category = _find_requested_category(query, df)
    asks_spending = re.search(
        r"\b(?:spend|spent|spending|expense|expenses|amount|total)\b",
        lowered,
    )
    if category and asks_spending:
        return "CATEGORY_SPEND"

    if re.search(r"\b(?:transactions?|records|entries|when|dates?)\b", lowered):
        item_query = re.search(
            r"\b(?:on|for)\s+[\"']?([a-z0-9][a-z0-9 _-]*)",
            query,
            re.IGNORECASE,
        )
        if item_query:
            return "ITEM_SPEND"

    if re.search(r"\b(?:how much|total|amount)\b", lowered) and re.search(
        r"\b(?:on|for)\s+[\"']?[a-z]",
        lowered,
    ):
        return "ITEM_SPEND"

    if asks_spending and year is not None:
        return "DATE_SPEND" if month is not None else "MONTHLY_SPEND"

    if asks_spending and re.search(
        r"\b(?:how much|total|amount)\b",
        lowered,
    ):
        return "TOTAL_SPEND"

    if re.search(r"\b(?:total|overall|all[- ]time)\b", lowered) and asks_spending:
        return "TOTAL_SPEND"

    return None


def _calculations_answer(query, context):
    lowered = query.casefold()
    if re.search(
        r"\b(?:analy[sz]e|analysis|insights?|explain|why|advice|advise|save|saving|budget|recommend)\b",
        lowered,
    ):
        return CALCULATION_ONLY_HELP

    monthly_spend_response = _trailing_monthly_spend_response(
        query,
        context["df"],
    )
    if monthly_spend_response is not None:
        return monthly_spend_response

    yearly_monthly_response = _yearly_monthly_spend_response(
        query,
        context["df"],
    )
    if yearly_monthly_response is not None:
        return yearly_monthly_response

    has_exclusion = re.search(
        r"\b(?:except|excluding|exclude|other than|not including|apart from)\b",
        lowered,
    )
    asks_for_spending = re.search(
        r"\b(?:spend|spent|spending|expense|expenses)\b",
        lowered,
    )
    asks_for_percentage = re.search(
        r"\b(?:percent(?:age)?|pct|share|proportion|portion)\b|%",
        lowered,
    )
    if has_exclusion and asks_for_spending:
        return _run_finance_agent_impl(
            query,
            context["df"],
            context["db"],
            context["history"],
            context["on_token"],
            calculations_only=True,
        )

    if asks_for_percentage:
        return _run_finance_agent_impl(
            query,
            context["df"],
            context["db"],
            context["history"],
            context["on_token"],
            calculations_only=True,
        )

    intent = _calculation_intent(query, context["df"])
    if intent is None:
        return CALCULATION_ONLY_HELP
    return _run_finance_agent_impl(
        query,
        context["df"],
        context["db"],
        context["history"],
        context["on_token"],
        intent_override=intent,
        calculations_only=True,
    )


_ANSWER_ROUTER = build_answer_router(
    auto_handler=_auto_answer,
    ai_handler=_ai_answer,
    calculations_handler=_calculations_answer,
)


def run_finance_agent(
    query,
    df,
    db,
    history="",
    on_token: Optional[Callable[[str], None]] = None,
    answer_mode="auto",
):
    request_context = {
        "df": df,
        "db": db,
        "history": history,
        "on_token": on_token,
    }
    return route_answer(
        _ANSWER_ROUTER,
        query,
        answer_mode,
        request_context,
    )


