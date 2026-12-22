from io import StringIO
from pathlib import Path
import calendar
from datetime import datetime

import pandas as pd

# ==========================
# CONFIGURATION
# ==========================
def refresh_finance(
    input_file=r"G:\My Drive\Finanace\expense.xlsx",
    output_file=r"G:\My Drive\Finanace\finance_curated.csv",
):
    # all your existing code here

    MONTHS = [m.lower() for m in calendar.month_name if m]

    def is_month_total_row(expense_value):
        expense_text = str(expense_value).strip().lower()

        if not expense_text:
            return False

        return expense_text in MONTHS or expense_text == "total"

    # ==========================
    # PROCESSING
    # ==========================

    all_records = []

    with pd.ExcelFile(input_file) as excel:
        sheet_names = excel.sheet_names

    for sheet_name in sheet_names:

        if sheet_name.strip().lower() == "budget":
            print(f"Skipping sheet: {sheet_name}")
            continue

        print(f"Processing sheet: {sheet_name}")

        year = int(sheet_name)

        df = pd.read_excel(
            input_file,
            sheet_name=sheet_name,
            header=None
        )

        current_month = None
        current_day = None

        for _, row in df.iterrows():

            col_a = row[0] if len(row) > 0 else None
            expense = row[1] if len(row) > 1 else None
            price = row[2] if len(row) > 2 else None

            # --------------------------
            # Skip completely empty rows
            # --------------------------
            if pd.isna(col_a) and pd.isna(expense) and pd.isna(price):
                continue

            # --------------------------
            # Detect Month
            # --------------------------
            if isinstance(col_a, str):

                value = col_a.strip().lower()

                if value in MONTHS:
                    current_month = value.capitalize()
                    current_day = None
                    continue

            # --------------------------
            # Detect Day
            # --------------------------
            if pd.notna(col_a):

                try:
                    day = int(float(col_a))

                    if 1 <= day <= 31:
                        current_day = day

                except:
                    pass

            # --------------------------
            # Expense Row Validation
            # --------------------------
            if pd.isna(expense):
                continue

            if is_month_total_row(expense):
                continue

            if current_month is None:
                continue

            if current_day is None:
                continue

            try:

                full_date = pd.to_datetime(
                    f"{current_day}-{current_month}-{year}",
                    format="%d-%B-%Y"
                )

                all_records.append({
                    "Day": current_day,
                    "Month": current_month,
                    "Year": year,
                    "Date": full_date.strftime("%Y-%m-%d"),
                    "Expense": str(expense).lower().strip(),
                    "Price": float(price) if pd.notna(price) else 0
                })

            except Exception as e:
                print(
                    f"Skipping row: "
                    f"Year={year}, "
                    f"Month={current_month}, "
                    f"Day={current_day}"
                )

    # ==========================
    # OUTPUT
    # ==========================

    curated_df = pd.DataFrame(all_records)

    curated_df = curated_df.sort_values(
        by=["Year", "Date"]
    ).reset_index(drop=True)

    output_path = Path(output_file)
    csv_buffer = StringIO()
    curated_df.to_csv(csv_buffer, index=False)
    csv_content = csv_buffer.getvalue()
    existing_content = (
        output_path.read_bytes().decode("utf-8") if output_path.exists() else None
    )
    existing_normalized = (
        existing_content.replace("\r\n", "\n").replace("\r", "\n")
        if existing_content is not None
        else None
    )
    csv_normalized = csv_content.replace("\r\n", "\n").replace("\r", "\n")
    if (
        existing_normalized is None
        or existing_normalized != csv_normalized
    ):
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8", newline="") as output:
            output.write(csv_content)

    print("\nDone!")
    print(f"Records created: {len(curated_df)}")
    print(f"Saved to: {output_file}")

    print("\nSample Data:")
    print(curated_df.head())

    return curated_df

if __name__ == "__main__":
    refresh_finance()
