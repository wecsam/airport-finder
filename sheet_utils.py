import re
import gspread
from gspread.worksheet import Worksheet

def connect_to_worksheet(credentials_file: str, sheet_name: str, tab_name: str) -> Worksheet:
    """Authenticates with Google Sheets and returns the target worksheet."""
    print("Connecting to Google Sheets...")
    gc = gspread.service_account(filename=credentials_file)
    sh = gc.open(sheet_name)
    return sh.worksheet(tab_name)

def write_header(worksheet: Worksheet, header_row: int, col_index: int, title: str) -> None:
    """Writes a header title to a specific row and column."""
    worksheet.update_cell(header_row, col_index, title)

def extract_url_from_formula(formula_str: str) -> str | None:
    """Extracts the raw URL from a Google Sheets =HYPERLINK("url", "text") formula."""
    match = re.search(r'HYPERLINK\("([^"]+)"', formula_str, re.IGNORECASE)
    return match.group(1) if match else None
