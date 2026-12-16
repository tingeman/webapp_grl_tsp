"""The texts of tsp's tab page at /app/tsp/ (tabpage.py: its own wording; the rest of that
page's wording is the shared tab page's, core/tabpage/texts.py and core/mdb/texts.py), in
English, including the texts both of tsp's pages show (title, subtitle, footer): the previous
page (the package v1/, v1/texts.py) imports those from here. Nothing here depends on v1.

A translation is a copy of this module with the same names.
"""

# ---- both pages (the tab page, and the previous page at /app/tsp/v1/) ----------------------
TITLE = "Thermal state of permafrost"
SUBTITLE = "Borehole ground temperatures in Greenland · DTU Sustain"
FOOTER = ("Data: DTU Sustain monitoring database, daily aggregates of the measurements as "
          "served (UTC days). Hydrological years run from 1 August to 31 July.")

# ---- the tab page at /app/tsp/ (tabpage.py, PLAN_tsp-tabs T5) -----------------------------
TABS_PAGE_TITLE = "GRL TSP: thermal state of permafrost"
TABS_STATION = "Station"
TABS_STATION_PLACEHOLDER = "Choose a station"
TABS_EMPTY = "Choose a station and press Load to see its installations."
# the footer's link to the previous version (/app/tsp/v1/)
TABS_V1_LINK = "Previous version"
TABS_STATIONS_UNAVAILABLE = "The list of stations could not be loaded. {reason}"
TABS_NO_STATIONS = "No station with ground temperatures was found in the database."
TABS_LOGGERS_UNAVAILABLE = "The loggers of this station could not be loaded. {reason}"
TABS_CHOOSE_STATION = "Choose a station and a logger."
# the download's workbook: its title (first row of the Info sheet) and the station row's label
TABS_XLSX_TITLE = "Thermal state of permafrost (GRL TSP): data export (DTU Sustain)"
TABS_XLSX_STATION = "Station"
