import argparse
import time
from playwright.sync_api import sync_playwright, Page
from gspread.worksheet import Worksheet

from config import (
    SHEET_NAME, TAB_NAME, CREDENTIALS_FILE,
    HEADER_ROW, DATA_START_ROW, COL_IDENTIFIER,
    COL_FBO_NAME, COL_RESERVATION_LINK
)
from sheet_utils import connect_to_worksheet, write_header


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Scrape FBO reservation links from FlightBridge. "
            "See README.md for setup instructions, including Google Sheets API credentials."
        )
    )
    return parser.parse_args()


def search_airport(page: Page, identifier: str) -> None:
    page.goto("https://www.flightbridge.com/directory")
    search_input_selector = "#AirportName"
    page.wait_for_selector(search_input_selector, timeout=5000)

    page.fill(search_input_selector, "")
    page.fill(search_input_selector, identifier)
    page.press(search_input_selector, "Enter")
    page.wait_for_timeout(3000)


def extract_fbo_info(page: Page) -> tuple[str, str]:
    fbo_panels = page.locator("div.block-heading:has(h4#fbo) + div .panel.panel-default")
    fb_fbo_card = fbo_panels.filter(has=page.locator("a[href*='/Go/']")).first

    if fb_fbo_card.count() > 0:
        href = fb_fbo_card.locator("a[href*='/Go/']").get_attribute("href")
        assert href is not None

        fbo_link_url = "https://www.flightbridge.com" + href
        fbo_link_formula = f'=HYPERLINK("{fbo_link_url}", "FlightBridge")'
        fbo_name = fb_fbo_card.locator("h5 strong").inner_text().strip()

        print(f"    -> Found FB FBO: {fbo_name}")
        return fbo_name, fbo_link_formula

    any_fbo_card = fbo_panels.first
    if any_fbo_card.count() > 0:
        fbo_name = any_fbo_card.locator("h5 strong").inner_text().strip()
        print(f"    -> Found FBO (No FB Link): {fbo_name}")
        return fbo_name, ""

    print("    -> No FBOs exist at this airport.")
    return "", ""


def process_airports(worksheet: Worksheet, page: Page) -> None:
    data = worksheet.get_all_values()
    print("Starting FlightBridge scraping loop...")

    for i, row in enumerate(data[DATA_START_ROW - 1:], start=DATA_START_ROW):
        ident_index = COL_IDENTIFIER - 1

        if len(row) <= ident_index or not row[ident_index].strip():
            continue

        identifier = row[ident_index].strip()
        print(f"[{i}] Searching for {identifier}...")

        try:
            search_airport(page, identifier)
            fbo_name, fbo_link = extract_fbo_info(page)
            worksheet.update_cell(i, COL_FBO_NAME, fbo_name)
            worksheet.update_cell(i, COL_RESERVATION_LINK, fbo_link)

        except Exception as e:
            print(f"    -> Error checking {identifier}: {str(e)}")
            worksheet.update_cell(i, COL_FBO_NAME, "Error checking UI")
            worksheet.update_cell(i, COL_RESERVATION_LINK, "")

        time.sleep(1)


def main():
    args = parse_args()

    worksheet = connect_to_worksheet(CREDENTIALS_FILE, SHEET_NAME, TAB_NAME)
    write_header(worksheet, HEADER_ROW, COL_FBO_NAME, "FBO Name")
    write_header(worksheet, HEADER_ROW, COL_RESERVATION_LINK, "Reservation Link")

    with sync_playwright() as p:
        # Launching visibly without storage_state
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()

        process_airports(worksheet, page)

        print("\nFinished! All FBO data written to Google Sheets.")
        browser.close()


if __name__ == "__main__":
    main()
