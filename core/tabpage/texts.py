"""Texts of the tab page (core/tabpage/; nuki's v3 page, docs/archive/PLAN_v3-layout_COMPLETE.md):
one place for its wording. Moved word for word from core/tabpage/texts.py in PLAN_tsp-tabs T2.
The controls (station, logger, period, Daily/Full) are the shared ones (``core.mdb.layout.controls``)
and keep their texts (core/mdb/texts.py); the API problems too (``str(ApiError)``).

The page's own wording (title, subtitle, badge, footer, the banner's link, the station label,
TABS_EMPTY) comes from the app's ``PageConfig`` (core/tabpage/__init__.py); the defaults of the
config fields are here or in core/mdb/texts.py.

Templates use str.format fields; the field names are part of the interface.
"""
from core.mdb import texts as _mdb

# ---- page -----------------------------------------------------------------------------------
# the banner at the top (PageConfig.banner): BANNER (shared), then a link to the other layout
BANNER = _mdb.BANNER

# ---- messages -------------------------------------------------------------------------------
MODEL_UNAVAILABLE = "The installations of this station could not be loaded. {reason}"

# ---- Load button and the page's query (PageConfig.load_button, PLAN_tsp-tabs T3) -------------
# above the tabs while the controls differ from what the tabs show (the last Load)
SETTINGS_CHANGED = "Settings changed: press Load to show them."

# ---- links into the page (?st=, ?in=, ?n=; core/tabpage/links.py, PLAN_tsp-tabs T4) ---------
# above the controls (the "link-note" div); {name} as the link gives it, {installation} and
# {station} the current identifiers, {asked} the link's st
LINK_NOT_FOUND = "No station or installation '{name}'."
LINK_NOT_ON_PAGE = "'{name}' is not shown on this page."
LINK_MISMATCH = ("The installation '{installation}' is at station '{station}', not '{asked}': "
                 "showing {station}.")

# ---- station header (PageConfig.station_header, PLAN_station-map T3, T4) ---------------------
# the coordinates line under the station name: {lat} and {lon} COORD_LAT / COORD_LON (decimal
# degrees, 5 decimals), then COORDS_ELEVATION when the elevation is known ({elevation} metres,
# whole), then COORDS_APPROXIMATE when the position quality is in APPROXIMATE_QUALITIES
COORD_LAT = "{value:.5f}° {hemisphere}"
COORD_LON = "{value:.5f}° {hemisphere}"
HEMISPHERES_LAT = ("N", "S")
HEMISPHERES_LON = ("E", "W")
COORDS = "{lat}, {lon} (WGS84)"
COORDS_ELEVATION = ", {elevation} m a.s.l."
COORDS_APPROXIMATE = " (approximate position)"
APPROXIMATE_QUALITIES = ("Approximate", "Unknown")
# the permanent label of a marker of the loaded station: {station} the station, {installations}
# the names of the installations at that location joined by MAP_LABEL_SEP (MAP_LABEL_STATION
# without installation names)
MAP_LABEL = "{station} / {installations}"
MAP_LABEL_SEP = ", "
MAP_LABEL_STATION = "{station}"
# the map's attribution (as find_artek's)
MAP_ATTRIBUTION = "&copy; Styrelsen for Dataforsyning og Infrastruktur / Klimadatastyrelsen"

# ---- installation tabs ----------------------------------------------------------------------
TABS_EMPTY = "Choose a mast to see its installations."
# the tab label: {label} the installation's name or identifier, {kind} KIND_LABELS[kind]
TAB_LABEL = "{label} · {kind}"
KIND_LABELS = {"borehole": "Borehole", "mast": "Mast"}
KIND_OTHER = "{kind}"            # a kind not in KIND_LABELS ({kind} capitalized)
KIND_UNKNOWN = "Installation"    # no kind at all
TAB_DEVICES = "Recording devices"
# under the tabs while some are disabled (a single logger is selected)
TABS_DISABLED = ("Greyed-out tabs: the selected logger recorded nothing there. Choose "
                 "\"All loggers\" to see them.")
# the header of a tab's content
TAB_COMMISSIONED = "Installed {start}."
TAB_DECOMMISSIONED = "Decommissioned: in use {start} to {end}."
TAB_DATE_UNKNOWN = "?"
TAB_NOT_RECORDED = "The selected logger recorded nothing at this installation."
TAB_DEVICES_INTRO = ("The loggers of this station: their health (battery, ...) and the sensors "
                     "that belong to no installation.")

# ---- cards ----------------------------------------------------------------------------------
# the title of each card (by card name, see core/tabpage/cards/__init__.py)
CARD_TITLES = {
    "gt_timeseries": "Ground temperature",
    "gt_profile": "Ground temperature profile",
    "trumpet": "Annual trumpet plot",
    "generic_lines": "Time series",
    "devices": "Recording devices",
    "download": "Download",
}
CARD_PLACEHOLDER = "This card is under construction."
CARD_LOADING = "Loading the data…"      # a card while its tab's data is being loaded
# the fold under the profile and the trumpet plots (core/tabpage/cards/values.py), closed by default
VALUES_SHOW = "Show values"

# ---- tab data (core/tabpage/cards/data.py) -----------------------------------------------------------------
TAB_NO_DATA = "No data at this installation between {start} and {end}."
# Full: the kind of the extra /daily request in the info line (v2: INFO_KIND_PROFILE)
INFO_KIND_DAILY = "daily, for the profile"
# Full: the info line's note when the window follows the tab's own data (PLAN_v3-trumpet.md T9)
# instead of the last year of the chosen period: {place} FULL_PLACES[the installation's kind,
# or "devices" for the Recording devices tab] (else FULL_PLACE_OTHER), {start} and {end} the
# days loaded (YYYY-MM-DD). FULL_LAST_YEAR: a year or more of data; FULL_SHORT: less (the x
# axis then still spans a year, from the first day with data)
FULL_PLACES = {"borehole": "at this borehole", "mast": "at this mast", "devices": "from this device"}
FULL_PLACE_OTHER = "at this installation"
FULL_LAST_YEAR = "Full: the last year with data {place} ({start} to {end})."
FULL_SHORT = "Full: data from {start} to {end} (less than a year {place} in the chosen period)."

# ---- borehole cards (T5) ----------------------------------------------------------------------
GT_NO_DATA = "No ground temperature data at this installation in the chosen period."
PROFILE_NO_GROUND = ("No ground temperature data at this installation in the chosen period, so "
                     "there is no profile.")
# the profile's axis titles (PLAN_v3-trumpet.md T7: square brackets, as the trumpet's; v2 keeps
# its PROFILE_XAXIS, PROFILE_YAXIS) and the depth in its hover text ({depth} m, positive down:
# "0.10 m"; v2 shows the series label, "-0.10 m")
PROFILE_XAXIS = "Temperature [°C]"
PROFILE_YAXIS = "Depth [m]"
PROFILE_DEPTH_LABEL = "{depth:.2f} m"
# the profile's table ("Show values"): the day shown ({day} YYYY-MM-DD), per depth; the annual
# columns only while the envelope choice shows the annual envelope
PROFILE_TABLE_TITLE = "{day} · daily values"
PROFILE_TABLE_DEPTH = "Depth [m]"
PROFILE_TABLE_MEAN = "Mean [°C]"
PROFILE_TABLE_MIN = "Min [°C]"
PROFILE_TABLE_MAX = "Max [°C]"
PROFILE_TABLE_ANNUAL_MIN = "Annual min [°C]"
PROFILE_TABLE_ANNUAL_MAX = "Annual max [°C]"
PROFILE_TABLE_EMPTY = "No values on this day."
# the day steps around the profile's day slider (PLAN_v3-trumpet.md T6): part -> (label, title);
# the labels: minus sign, single angle quotation marks, a no-break space before "d"
PROFILE_STEPS = {"back30": ("\u221230\u00a0d", "30 days back"), "back1": ("\u2039", "1 day back"),
                 "fwd1": ("\u203a", "1 day forward"), "fwd30": ("+30\u00a0d", "30 days forward")}
TRUMPET_YEAR = "Hydrological year (1 August to 31 July)"
# the info line under the trumpet plot (T6; webapp_grl_tsp texts YEAR_SELECTED, YEAR_INCOMPLETE),
# its parts joined by " · " (v2 HEADING_SEP), as the profile's: the data used (the installation,
# the logger or v2's HEADING_ALL, with TRUMPET_JOINED for more than one logger), TRUMPET_RECORD
# ({start}, {end}: the record's first and last day with data), TRUMPET_INFO ({period}
# "2023–2024", {mode} TRUMPET_INFO_MODES of the mode shown) and, when the year is incomplete in
# that mode, TRUMPET_INCOMPLETE ({coverage}: "86" or a range over the depths, "5–37",
# core.tabpage.plots.trumpet.coverage_text)
TRUMPET_JOINED = "{who} (joined by depth)"
TRUMPET_RECORD = "daily data {start} to {end}"
TRUMPET_INFO = "hydrological year {period} (1 August to 31 July), {mode}"
TRUMPET_INFO_MODES = {"means": "daily means", "extremes": "daily extremes"}
TRUMPET_INCOMPLETE = "incomplete: {coverage} % of the days"
# the mode switch (webapp_grl_tsp MODE, MODE_MEANS, MODE_EXTREMES, MODE_HELP)
TRUMPET_MODE = "Trumpet values"
TRUMPET_MODE_MEANS = "Daily means"
TRUMPET_MODE_EXTREMES = "Daily extremes"
TRUMPET_MODE_HELP = ("Daily means: maximum, minimum and average of the daily mean temperatures (days "
                     "with at least 90 % of the usual measurements). Daily extremes: the highest daily "
                     "maximum and lowest daily minimum.")
# the trumpet's table (webapp_grl_tsp TABLE_*): {period} "2023–2024", {mode} the mode's name above
TRUMPET_TABLE_TITLE = "{period} · {mode}"
TRUMPET_TABLE_DEPTH = "Depth [m]"
TRUMPET_TABLE_MAX = "Max [°C]"
TRUMPET_TABLE_MIN = "Min [°C]"
TRUMPET_TABLE_MEAN = "Mean [°C]"
TRUMPET_TABLE_DAYS = "Valid days"
TRUMPET_TABLE_EMPTY = "No values for this year."
TRUMPET_NO_DATA =("No ground temperature data at this installation from the selected logger(s), so "
                   "there is no trumpet plot.")
TRUMPET_ERROR = "The daily data for the trumpet plot could not be loaded. {reason}"

# ---- generic line card (T6: mast and any other installation kind) -----------------------------
GENERIC_NO_DATA = "No data at this installation in the chosen period."

# ---- download card (station level, below the tabs) -------------------------------------------
# the v2 page's wording (core/mdb/texts.py): the same form, and core.mdb.download / core.mdb.controls.download_file write the messages
DOWNLOAD_INTRO = _mdb.DOWNLOAD_INTRO
DOWNLOAD_FROM = _mdb.DOWNLOAD_FROM
DOWNLOAD_TO = _mdb.DOWNLOAD_TO
DOWNLOAD_LOGGERS = _mdb.DOWNLOAD_LOGGERS
DOWNLOAD_ALL = _mdb.DOWNLOAD_ALL
DOWNLOAD_BUTTON = _mdb.DOWNLOAD_BUTTON
DOWNLOAD_RUNNING = _mdb.DOWNLOAD_RUNNING

# ---- Recording devices card (T7) --------------------------------------------------------------
DEVICES_PICK = "Recording device"
DEVICES_NONE = "This station has no recording device with measurements."
# the tab's note for a device whose sensors all belong to installations ({device} its name)
DEVICE_NO_SENSORS = ("{device} has no sensors outside the installations (such as its battery), "
                     "so there is nothing to show here. Its other series are in the installation tabs.")
# the tab's alert: {device} the device's name, {start}, {end} the period
DEVICE_NO_DATA = "No data from {device} between {start} and {end}."
DEVICE_NO_SERIES = "No series of this device in the chosen period."

# ---- comparison axis ("Compare with…", T8: the time series cards) ------------------------------
COMPARE_LABEL = "Compare with…"
COMPARE_PLACEHOLDER = "Add a series from this station"
# the info line: the kind of a comparison request ({label} the picked series' label)
INFO_KIND_COMPARE = "compared: {label}"
COMPARE_ERROR = "The series to compare with could not be loaded. {reason}"
COMPARE_NO_DATA = "The series picked to compare with have no data in the period shown."
# a series whose sensor name a filtered request cannot carry (a comma; normally not offered)
FILTER_UNSUPPORTED = "The sensor name of this series cannot be used in a filtered request."
