from __future__ import annotations

import argparse
from pathlib import Path
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .config import get_excel_output_path
from .database import get_db


def export_participants(output_path: Path | None = None) -> Path:
    db = get_db()
    rows = [dict(row) for row in db.fetch_all()]
    output_path = (output_path or get_excel_output_path()).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    df = pd.DataFrame(
        rows,
        columns=[
            "telegram_id",
            "username",
            "first_name",
            "last_name",
            "phone",
            "unique_number",
            "campaign_answer",
            "created_at",
        ],
    )

    display_columns = {
        "telegram_id": "Telegram ID",
        "username": "Foydalanuvchi nomi",
        "first_name": "Ism",
        "last_name": "Familiya",
        "phone": "Telefon",
        "unique_number": "Ishtirokchi raqami",
        "campaign_answer": "Bilbord savoliga javob",
        "created_at": "Ro‘yxatdan o‘tgan vaqt",
    }

    df.rename(columns=display_columns, inplace=True)
    df = df[list(display_columns.values())]

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Ishtirokchilar")
        worksheet = writer.sheets["Ishtirokchilar"]
        header_fill = PatternFill("solid", fgColor="FFE8D5")
        header_font = Font(bold=True, color="1F2933")
        header_alignment = Alignment(horizontal="center", vertical="center")

        for col_idx, column in enumerate(df.columns, start=1):
            cell = worksheet.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = header_alignment

            column_letter = get_column_letter(col_idx)
            max_length = len(column)
            for value in df[column]:
                if value is None:
                    continue
                max_length = max(max_length, len(str(value)))
            worksheet.column_dimensions[column_letter].width = max_length + 2

    return output_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Экспорт участников конкурса в Excel")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Путь к XLSX файлу (по умолчанию значение EXCEL_EXPORT_PATH или ./data/participants.xlsx)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    excel_path = export_participants(args.output)
    print(f"Данные сохранены в {excel_path}")


if __name__ == "__main__":
    main()
