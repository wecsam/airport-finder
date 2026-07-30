function findAirportsFromDatabase() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const searchSheet = ss.getSheetByName("Search");
  const airportSheet = ss.getSheetByName("Airports");

  // STATUS UPDATE: Step 1
  ss.toast("Geocoding destination and reading database...", "Step 1 of 3", -1);
  SpreadsheetApp.flush();

  const targetLocation = searchSheet.getRange("B1").getValue();
  if (!targetLocation) {
    ss.toast("Execution stopped: No location entered in B1.", "Error", 5);
    return;
  }

  // Geocode location
  const geocoder = Maps.newGeocoder().geocode(targetLocation);
  if (geocoder.status !== 'OK') {
    ss.toast("Execution stopped: Invalid location.", "Error", 5);
    return;
  }

  const targetLat = geocoder.results[0].geometry.location.lat;
  const targetLng = geocoder.results[0].geometry.location.lng;

  // Format target coordinates for SkyVector and add hyperlinked Maps URL to B2
  const targetMapsUrl = `https://www.google.com/maps/search/?api=1&query=${targetLat},${targetLng}`;
  const targetSkyVector = formatToSkyVector(targetLat, targetLng);
  searchSheet.getRange("B2").setValue(`=HYPERLINK("${targetMapsUrl}", "${targetSkyVector}")`);

  // Read OurAirports database
  const data = airportSheet.getDataRange().getValues();
  let nearbyAirports = [];

  // Pass 1: Haversine distance math (Straight-line filter)
  for (let i = 1; i < data.length; i++) {
    const row = data[i];

    // Column indexes based on standard OurAirports CSV
    const ident = String(row[1]).toUpperCase();
    const type = String(row[2]);
    const name = String(row[3]);
    const lat = parseFloat(row[4]);
    const lng = parseFloat(row[5]);
    const isoCountry = String(row[8]);

    // Use our new helper function to filter out invalid/private airports
    if (!isValidPublicAirport(ident, type, name, isoCountry)) {
      continue;
    }

    const straightLineMiles = getHaversineDistance(targetLat, targetLng, lat, lng);

    if (straightLineMiles <= 180) {
      nearbyAirports.push({
        ident: ident,
        name: name,
        lat: lat,
        lng: lng,
        straightLineMiles: straightLineMiles
      });
    }
  }

  nearbyAirports.sort((a, b) => a.straightLineMiles - b.straightLineMiles);
  nearbyAirports = nearbyAirports.slice(0, 100);

  // STATUS UPDATE: Step 2
  const totalCount = nearbyAirports.length;
  ss.toast(`Found ${totalCount} candidate airports. Calculating drive times...`, "Step 2 of 3", -1);
  SpreadsheetApp.flush();

  let finalResults = [];

  // Pass 2: Calculate driving routes
  nearbyAirports.forEach((airport, index) => {
    Utilities.sleep(50);

    if (index % 10 === 0 || index === totalCount - 1) {
      ss.toast(`Calculating drive time: ${index + 1} of ${totalCount} (${airport.ident})...`, "Step 2 of 3", -1);
      SpreadsheetApp.flush();
    }

    const directions = Maps.newDirectionFinder()
      .setOrigin(`${targetLat},${targetLng}`)
      .setDestination(`${airport.lat},${airport.lng}`)
      .getDirections();

    let driveTimeSec = Infinity; // Default to infinity so failed routes sort at the bottom
    let driveTimeCell = "";      // Default to a blank cell

    if (directions.status === 'OK') {
      const route = directions.routes[0].legs[0];
      driveTimeSec = route.duration.value;
      driveTimeCell = driveTimeSec / 86400; // Convert seconds into a fraction of a 24-hour day
    }

    finalResults.push({
      ident: airport.ident,
      name: airport.name,
      lat: airport.lat,
      lng: airport.lng,
      straightLineMiles: airport.straightLineMiles,
      mapsUrl: `https://www.google.com/maps/search/?api=1&query=${airport.lat},${airport.lng}`,
      driveTimeSeconds: driveTimeSec,
      driveTimeOutput: driveTimeCell
    });
  });

  // STATUS UPDATE: Step 3
  ss.toast("Writing sorted results to sheet...", "Step 3 of 3", -1);
  SpreadsheetApp.flush();

  // Sort by drive time. Any airports with an 'Infinity' drive time will drop to the bottom.
  finalResults.sort((a, b) => a.driveTimeSeconds - b.driveTimeSeconds);

  // Set up headers on Row 4
  searchSheet.getRange("A4:E4").setValues([["Coordinates", "Identifier", "Airport Name", "Straight-Line (mi)", "Drive Time"]]);
  searchSheet.getRange("A4:H4").setFontWeight("bold");

  // Clear previous results starting from Row 5 downwards across all 5 columns
  searchSheet.getRange("A5:H104").clearContent();

  // Create the output array
  let outputData = finalResults.map(a => {
    const svFormat = formatToSkyVector(a.lat, a.lng);
    return [
      `=HYPERLINK("${a.mapsUrl}", "${svFormat}")`,
      a.ident,
      a.name,
      a.straightLineMiles,
      a.driveTimeOutput
    ];
  });

  if (outputData.length > 0) {
    // Write output starting at Row 5, Column 1, spanning 5 columns
    searchSheet.getRange(5, 1, outputData.length, 5).setValues(outputData);

    // Format Column D (Column 4) to show 1 decimal place ("0.0")
    searchSheet.getRange(5, 4, outputData.length, 1).setNumberFormat("0.0");

    // Format Column E (Column 5) as a duration [h]:mm
    searchSheet.getRange(5, 5, outputData.length, 1).setNumberFormat("[h]:mm");

    ss.toast(`Complete! Displaying the nearest ${outputData.length} airports.`, "Done", 5);
  } else {
    ss.toast("No airports found nearby.", "Done", 5);
  }
}

// ----------------------------------------------------------------------
// HELPER FUNCTIONS
// ----------------------------------------------------------------------

/**
 * Determines whether an airport should be included in the search results.
 * Filters out heliports, seaplane bases, closed airports, and private-use fields.
 */
function isValidPublicAirport(ident, type, name, isoCountry) {
  // Filter 1: Must be a standard airport type
  if (type !== 'small_airport' && type !== 'medium_airport' && type !== 'large_airport') {
    return false;
  }

  // Filter 2: Remove US Private & Unlisted Airports
  if (isoCountry === 'US') {
    // FAA private-use IDs are exactly 2 letters + 2 numbers, or 2 numbers + 2 letters
    const isFaaPrivateCode = /^([A-Z]{2}\d{2}|\d{2}[A-Z]{2})$/.test(ident);

    // OurAirports assigns "US-####" to unlisted/unofficial fields
    const isUnofficialCode = ident.startsWith("US-");

    // Fallback: check if "private" is in the name
    const hasPrivateInName = name.toLowerCase().includes("private");

    if (isFaaPrivateCode || isUnofficialCode || hasPrivateInName) {
      return false;
    }
  }

  return true;
}

/**
 * Calculates straight-line distance between two coordinates in miles
 */
function getHaversineDistance(lat1, lon1, lat2, lon2) {
  const R = 3958.8; // Radius of Earth in miles
  const dLat = (lat2 - lat1) * Math.PI / 180;
  const dLon = (lon2 - lon1) * Math.PI / 180;
  const a = Math.sin(dLat/2) * Math.sin(dLat/2) +
            Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) *
            Math.sin(dLon/2) * Math.sin(dLon/2);
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a));
  return R * c;
}

/**
 * Formats decimal degrees to SkyVector DDMMSSN/DDDMMSSW
 */
function formatToSkyVector(lat, lng) {
  function convert(dec, isLng) {
    let absDec = Math.abs(dec);
    let d = Math.floor(absDec);
    let minDec = (absDec - d) * 60;
    let m = Math.floor(minDec);
    let s = Math.round((minDec - m) * 60);

    // Handle rounding overflow (e.g. 60 seconds becomes 1 minute)
    if (s === 60) {
      s = 0;
      m += 1;
    }
    if (m === 60) {
      m = 0;
      d += 1;
    }

    // Latitude gets 2 digits for degrees, Longitude gets 3
    let padD = isLng ? 3 : 2;
    let strD = d.toString().padStart(padD, '0');
    let strM = m.toString().padStart(2, '0');
    let strS = s.toString().padStart(2, '0');

    // Determine hemisphere (N/S for Lat, E/W for Lng)
    let hemi = isLng ? (dec >= 0 ? 'E' : 'W') : (dec >= 0 ? 'N' : 'S');

    return strD + strM + strS + hemi;
  }

  return convert(lat, false) + convert(lng, true);
}
