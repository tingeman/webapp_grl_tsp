"""Every text of tsp's pages, in one place (English): the previous version at /app/tsp/v1/
(the v1 modules) and, at the end, the tab page at /app/tsp/ (tabs_page.py: its own wording;
the rest of that page's wording is the shared tab page's, core/tabpage/texts.py and
core/mdb/texts.py). A translation is a copy of this module with the same names; nothing else
in the app holds user-facing wording.

Templates use str.format fields; the field names are part of the interface.
"""

# ---- page -------------------------------------------------------------------------------
TITLE = "Thermal state of permafrost"
# the v1 page's browser tab title, and its line to the tab page (PLAN_tsp-tabs T5): the
# text, then a link with V1_NEW_LINK to /app/tsp/
V1_PAGE_TITLE = "Thermal state of permafrost (previous version)"
V1_NEW_NOTE = "This is the previous version of this page."
V1_NEW_LINK = "Go to the new version."
SUBTITLE = "Borehole ground temperatures in Greenland · DTU Sustain"
FOOTER = ("Data: DTU Sustain monitoring database, daily aggregates of the measurements as "
          "served (UTC days). Hydrological years run from 1 August to 31 July.")

# ---- controls -----------------------------------------------------------------------------
STATION = "Borehole"
STATION_PLACEHOLDER = "Choose a borehole"
DEVICE = "Logger"
DEVICE_PLACEHOLDER = "Choose a logger"
PERIOD = "Period"
LOAD = "Load"
FULL_RECORD = "Full record"
FULL_RECORD_HELP = "Load everything from {earliest} until today"
MODE = "Trumpet values"
MODE_MEANS = "Daily means"
MODE_EXTREMES = "Daily extremes"
MODE_HELP = ("Daily means: maximum, minimum and average of the daily mean temperatures (days "
             "with at least 90 % of the usual measurements). Daily extremes: the highest daily "
             "maximum and lowest daily minimum.")
YEAR = "Year (1 August – 31 July)"
YEAR_SELECTED = "{period}"
YEAR_INCOMPLETE = "incomplete: {coverage} % of the days"
YEAR_MARK_INCOMPLETE_NOTE = "Grey years are incomplete (less than 90 % of the days at some depth)."

# ---- messages -----------------------------------------------------------------------------
CHOOSE_FIRST = "Choose a borehole and a logger first."
CHOOSE_PERIOD = "Choose a start and an end date."
PERIOD_REVERSED = "The start date is after the end date."
NO_STATIONS = "No borehole with ground temperatures was found in the database."
NO_DATA = ("No ground temperature data for {station} ({device}) between {start} and {end}. "
           "Use “Full record” to load everything since {earliest}.")
NO_DATA_FULL = "No ground temperature data for {station} ({device})."
LOADED = "Loaded {station} ({device}), {start} to {end}: {years} years with data."
UNEXPECTED = "Something went wrong while preparing the plots. Please try again."

# API problems (api_client); {detail} is the API's own message, {seconds} the timeout
API_UNREACHABLE = "The data service cannot be reached right now. Please try again later."
API_TIMEOUT = ("The data service did not answer within {seconds:g} s. Try a shorter period, "
               "or try again later.")
API_ERROR = "The data service answered with an error: {detail}"
API_INVALID = "The data service sent an answer that cannot be read. Please try again later."
# HTTP 401/403: the API refused this app's token (missing or not valid; MDB_API_TOKEN)
API_REFUSED = "The data service refused access: the app's API token is missing or not valid."
STATIONS_UNAVAILABLE = "The list of boreholes could not be loaded. {reason}"

# ---- figures ------------------------------------------------------------------------------
TS_TITLE = "Daily mean ground temperature · {station} ({device})"
TS_YAXIS = "Temperature [°C]"
TS_LEGEND = "Depth"
TS_TRACE = "{depth:g} m"
TS_HOVER = ("%{{x|%Y-%m-%d}}<br>mean %{{y:.2f}} °C<br>"
            "min %{{customdata[0]:.2f}} °C · max %{{customdata[1]:.2f}} °C<extra>{name}</extra>")
TS_TITLE_RAW = "Ground temperature · {station} ({device})"
TS_HOVER_RAW = "%{{x|%Y-%m-%d %H:%M:%S}} UTC<br>%{{y:.3f}} °C<extra>{name}</extra>"
TS_SWITCH = "Daily"
TS_SWITCH_HELP = "On: daily means. Off: every measurement, thinned to min/max per time bin when there are many."
TS_RES_DAILY = "Daily means"
TS_RES_ALL = "All measurements"
TS_RES_THINNED = "Thinned: min/max per ~{bin} (zoom in for all measurements)"
TS_ALL_ON = "All on"
TS_ALL_OFF = "All off"
TS_EMPTY = "Load a borehole to see its temperatures."

TR_XAXIS = "Temperature [°C]"
TR_YAXIS = "Depth [m]"
TR_MAX = "Maximum"
TR_MIN = "Minimum"
TR_MEAN = "Average"
TR_HOVER = "{name}: %{{x:.2f}} °C at %{{y:g}} m<extra></extra>"
TR_ACTIVE = "Active layer"
TR_PERMAFROST = "Permafrost"
TR_HOLE = "Hole: {station}"
TR_PERIOD = "Period: {period}"
TR_ALT = "ALT: {alt:.2f} m"
TR_ALT_NA = "ALT: n/a"
TR_TZAA = "T<sub>zaa</sub>: {temperature:.1f} °C @ {depth:.1f} m"
TR_T = "T: {temperature:.1f} °C @ {depth:.1f} m"
TR_COVERAGE = "Coverage: {coverage} %"
TR_MODE_EXTREMES = "Values: daily extremes"
TR_EMPTY = "No trumpet curve: no data loaded."
TR_EMPTY_YEAR = "No data in {period}."

# ---- table --------------------------------------------------------------------------------
TABLE_TITLE = "{period} · {mode}"
TABLE_DEPTH = "Depth [m]"
TABLE_MAX = "Max [°C]"
TABLE_MIN = "Min [°C]"
TABLE_MEAN = "Mean [°C]"
TABLE_DAYS = "Valid days"
TABLE_EMPTY = "No values for this year."

# ---- timing -------------------------------------------------------------------------------
TIMING_TITLE = "Load timing"
TIMING_TOTAL = "Total (click to plots drawn)"
TIMING_API_WALL = "API wall time"
TIMING_API_SUM = "Sum of request times"
TIMING_REQUESTS = "Requests"
TIMING_DAYS = "Days"
TIMING_SENSORS = "Sensors"
TIMING_PAYLOAD = "Payload"
TIMING_PROCESSING = "Server processing"
TIMING_NONE = "–"
TIMING_DETAILS = "Requests"
TIMING_REQUEST_LINE = "{start} → {end}: {seconds:.2f} s, {size}"

# ---- the tab page at /app/tsp/ (tabs_page.py, PLAN_tsp-tabs T5) -----------------------------
# title, subtitle and footer: TITLE, SUBTITLE, FOOTER above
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
