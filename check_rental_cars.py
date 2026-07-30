import time
import argparse
import datetime
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, Page
from gspread.worksheet import Worksheet

from config import (
    SHEET_NAME, TAB_NAME, CREDENTIALS_FILE,
    HEADER_ROW, DATA_START_ROW, COL_IDENTIFIER,
    COL_RESERVATION_LINK, COL_RENTAL_CARS
)
from sheet_utils import connect_to_worksheet, write_header, extract_url_from_formula


def parse_args() -> argparse.Namespace:
    """Parses command-line arguments for arrival and departure dates."""
    default_arrival = (datetime.datetime.now() + datetime.timedelta(days=7)).strftime("%m/%d/%Y")
    default_departure = (datetime.datetime.now() + datetime.timedelta(days=14)).strftime("%m/%d/%Y")

    parser = argparse.ArgumentParser(
        description=(
            "Check rental car delivery options on FlightBridge. "
            "Run scrape_fbos.py first to populate the Google Sheet with links to FlightBridge."
        )
    )
    parser.add_argument(
        "--arrival-date",
        type=str,
        default=default_arrival,
        help=f"Arrival date in MM/DD/YYYY format. Default is one week from today ({default_arrival})."
    )
    parser.add_argument(
        "--departure-date",
        type=str,
        default=default_departure,
        help=f"Departure date in MM/DD/YYYY format. Default is two weeks from today ({default_departure})."
    )
    return parser.parse_args()


def manual_login(page: Page) -> None:
    print("Navigating to FlightBridge...")
    page.goto("https://www.flightbridge.com/pilot/reservationlisting")

    print("\n" + "="*50)
    print("*** ACTION REQUIRED ***")
    print("1. Please look at the browser window.")
    print("2. Log into your FlightBridge account manually.")
    print("3. Wait until you see your dashboard fully load.")
    print("="*50 + "\n")

    input("Press ENTER right here in the terminal once you are logged in...")
    page.wait_for_timeout(3000)
    print("Resuming automation...\n")


def navigate_to_reservation_builder(page: Page, url: str) -> None:
    page.goto(url)
    page.wait_for_selector("#btn-submit", timeout=10000)
    page.click("#btn-submit")
    page.wait_for_url("**/reservation/edit/**", timeout=15000)


def fill_reservation_dates(page: Page, arrival_date: str, departure_date: str) -> None:
    page.wait_for_selector("#ArrivalDate", timeout=10000)
    page.fill("#ArrivalDate", "")
    page.fill("#ArrivalDate", arrival_date)
    page.fill("#DepartureDate", "")
    page.fill("#DepartureDate", departure_date)


def add_car_rental_service(page: Page) -> bool:
    car_rental_btn = page.locator("a.add-service").filter(has_text="Car Rental").first

    if car_rental_btn.count() == 0:
        print("    -> Car Rental service button not available.")
        return False

    car_rental_btn.click()
    return True


def open_rental_car_booking_page(page: Page) -> None:
    book_btn = page.locator("a", has_text="Book Rental Car").first
    book_btn.wait_for(state="visible", timeout=10000)
    book_btn.click()
    page.wait_for_selector("#RentalLocation", timeout=15000)


def extract_rental_providers(page: Page) -> list[str]:
    options = page.locator("#RentalLocation option").all()
    providers = []

    for option in options:
        val = option.get_attribute("value")
        text = option.inner_text().strip()
        if val and val != "-1" and not text.startswith("- Select") and not text.startswith("Other"):
            providers.append(text)

    return providers


def process_single_fbo_rental_cars(page: Page, url: str, arrival: str, departure: str) -> str:
    navigate_to_reservation_builder(page, url)
    fill_reservation_dates(page, arrival, departure)

    if not add_car_rental_service(page):
        return "Car Rental Unavailable"

    open_rental_car_booking_page(page)
    providers = extract_rental_providers(page)

    if providers:
        return ", ".join(providers)
    return "No Providers Listed"


def process_all_reservations(worksheet: Worksheet, page: Page, arrival: str, departure: str) -> None:
    formulas = worksheet.get_all_values(value_render_option="FORMULA")

    parsed_current = urlparse(page.url)
    active_domain = f"{parsed_current.scheme}://{parsed_current.netloc}"

    for i, row in enumerate(formulas[DATA_START_ROW - 1:], start=DATA_START_ROW):
        link_idx = COL_RESERVATION_LINK - 1
        ident_idx = COL_IDENTIFIER - 1

        if len(row) <= link_idx or not row[link_idx].strip():
            continue

        identifier = row[ident_idx].strip() if len(row) > ident_idx else f"Row {i}"
        raw_spreadsheet_url = extract_url_from_formula(row[link_idx].strip())

        if not raw_spreadsheet_url:
            continue

        target_path = urlparse(raw_spreadsheet_url).path
        safe_url = active_domain + target_path

        print(f"[{i}] Processing rental cars for {identifier}...")

        try:
            provider_summary = process_single_fbo_rental_cars(page, safe_url, arrival, departure)
            print(f"    -> Providers found: {provider_summary}")
            worksheet.update_cell(i, COL_RENTAL_CARS, provider_summary)

        except Exception as e:
            print(f"    -> Error processing {identifier}: {str(e)}")
            worksheet.update_cell(i, COL_RENTAL_CARS, "Error checking rental cars")

        time.sleep(1)


def main():
    args = parse_args()

    worksheet = connect_to_worksheet(CREDENTIALS_FILE, SHEET_NAME, TAB_NAME)
    write_header(worksheet, HEADER_ROW, COL_RENTAL_CARS, "Rental Car Providers")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()

        manual_login(page)

        process_all_reservations(
            worksheet=worksheet,
            page=page,
            arrival=args.arrival_date,
            departure=args.departure_date,
        )

        print("\nFinished! All rental car provider data written to Google Sheets.")
        browser.close()


if __name__ == "__main__":
    main()
