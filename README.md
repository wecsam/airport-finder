# Airport Finder

When you visit a new place in your light GA aircraft, you sometimes want a rental car to be delivered to the FBO. These scripts can help you find the right FBO. They find airports near your destination and generate a Google Sheets spreadsheet of the rental car providers at each airport.

![Example of what the spreadsheet might look like](example.png)

Note: currently, the availability of rental car companies is only scraped from FlightBridge.

## Setup

### Get the spreadsheet

1.  Make a copy of the [Airport Finder](https://docs.google.com/spreadsheets/d/10h9w30Ylv7gQbn4H-B3b5pO0g9USy1nLNiVGMh_qKHU/edit?usp=sharing) spreadsheet on Google Drive.

    *   It should already contain the code from [FindAirports.gs](FindAirports.gs); you should see it it you go to **Extensions** > **App Script**.

2.  Rename it to `Airport Finder`. Alternatively, update `SHEET_NAME` in [config.py](config.py) to match.

### Set up Google APIs

1.  **Enable the Drive and Sheets APIs**

    1.  Go to the [Google Cloud Console](https://console.cloud.google.com).
    2.  Create a project if you don't already have one.
    3.  Search for **Google Drive API** at the top and click **Enable**.
    4.  Search for **Google Sheets API** at the top and click **Enable**.

2.  **Create a Service Account**

    1.  In the Cloud Console menu, go to **IAM & Admin** > **Service Accounts**.
    2.  Click **Create Service Account** at the top. Name it something like "flight-scraper", click **Create and Continue**, then click **Done**.
    3.  Note the e-mail address of the service account for the next step.

3.  **Share the Sheet**

    *   In the Google Sheet spreadsheet, click **Share** in the upper-right corner and add the service account as an **Editor**.

4.  **Generate the Key File**

    1.  If you haven't already, clone this repository.
    2.  Back in the Cloud Console, click on your new service account in the list. Go to the **Keys** tab.
    3.  Click **Add Key** > **Create new key**. Choose **JSON** and click **Create**.
    4.  A file will download to your computer. Rename this file to `google-credentials.json` and put it in the root of this repository. Git will ignore it.

### Install Python dependencies

If you don't already have Python, install it. These scripts were tested with Python 3.13.

Install the libraries:

```bash
pip install -r requirements.txt
```

You'll also need to run [Playwright](https://playwright.dev/)'s initial setup:

```bash
playwright install
```

Playwright scrapes the webpages by controlling a web browser. See [Browsers](https://playwright.dev/docs/browsers) for more information on selecting a web browser and keeping it up to date.

## Usage

1.  In the spreadsheet, enter a destination into cell B1 and click the magnifying glass icon in cell C1.

    *   The Google Apps Script calls the Maps API to geocode the destination, searches the Airports sheet for the 100 closest airports by straight-line distance, and uses the Routes API to get the driving times.

2.  Run [scrape_fbos.py](scrape_fbos.py). It will scrape [FlightBridge's directory](https://flightbridge.com/directory) for FBOs.

    *   You will see a web browser open and load FlightBridge. You do not need to interact with it.
    *   The FBO names will appear in column F.
    *   FlightBridge reservation links will appear in column G.

3.  Run [check_rental_cars.py](check_rental_cars.py). It checks each FBO using FlightBridge for the rental car delivery options.

    *   You will see a web browser open and load FlightBridge. It will pause for you to log in to FlightBridge.
        *   This is required because guests on FlightBridge cannot create self-serve rental reservations, and the script needs the self-serve rental car page to see the rental car delivery options.
    *   The rental car delivery options will appear in column H.
