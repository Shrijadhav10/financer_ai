from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def format_indian_number(value, decimals=0):
    """Format a number with Indian digit grouping, such as 12,34,567.89."""
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            return "—"
        quantum = Decimal(1).scaleb(-decimals)
        amount = amount.quantize(quantum, rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        return "—"

    sign = "-" if amount < 0 else ""
    formatted = format(abs(amount), f".{decimals}f")
    integer, decimal_point, fraction = formatted.partition(".")

    if len(integer) > 3:
        last_three = integer[-3:]
        prefix = integer[:-3]
        groups = []
        while prefix:
            groups.append(prefix[-2:])
            prefix = prefix[:-2]
        integer = ",".join(list(reversed(groups)) + [last_three])

    decimal_part = f"{decimal_point}{fraction}" if decimals else ""
    return f"{sign}{integer}{decimal_part}"


def format_inr(value, decimals=0):
    """Format an amount in Indian rupees without western million grouping."""
    formatted = format_indian_number(value, decimals)
    if formatted == "—":
        return formatted
    if formatted.startswith("-"):
        return f"-₹{formatted[1:]}"
    return f"₹{formatted}"