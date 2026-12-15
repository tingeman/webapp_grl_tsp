"""Texts of the phase 2 page (one place for wording, as in webapp_grl_tsp/app/texts.py).

The texts the shared modules in core/mdb/ use (API problems, info line, heading, figure rows,
profile figure, download messages, workbook) are in core/mdb/texts.py and re-exported here, so
every name is still ``v2.texts.<NAME>``; the page's own texts follow.

Templates use str.format fields; the field names are part of the interface. Plotly hover
templates double the braces of their own %{...} fields.
"""
from core.mdb.texts import *  # noqa: F401,F403  (the shared texts, see above)

# ---- page -----------------------------------------------------------------------------------
TITLE = "Structural Health Monitoring Power Line Masts Kangerluarsuk Ungalleq"
PAGE_TITLE = "Nukissiorfiit masts"
SUBTITLE = "Nukissiorfiit monitoring stations · DTU Sustain"
BADGE = "In development"
INTRO = ("This page is under development. It shows the data of the Nukissiorfiit "
         "monitoring stations.")
# the banner at the top of both pages (v2 and v3): BANNER, then a link to the other layout
BANNER = "This page is under construction. It is incomplete and may change or break at any time."
BANNER_LINK = "Try the V3 layout."
V0P1_NOTE = ("Note: ground temperatures of Masts 6, 7 and 9 from September–October 2026 were "
             "logged with a program version (V0.1) that put some values in the wrong column. "
             "They were corrected before being stored;")
V0P1_LINK = "see how."
FOOTER = ("Data: DTU Sustain monitoring database. Times are UTC; daily values are per UTC "
          "day.")

# ---- controls -------------------------------------------------------------------------------
MAST = "Mast"
MAST_PLACEHOLDER = "Choose a mast"
LOGGER = "Logger"
LOGGER_PLACEHOLDER = "Choose a logger"
PERIOD = "Period"
RESOLUTION = "Values"
RES_DAILY = "Daily"
RES_FULL = "Full"
RESOLUTION_HELP = ("Daily: the daily mean. Full: every measurement, at most one year; zoom "
                   "in for full detail. A zoom is kept when you switch.")

# ---- messages -------------------------------------------------------------------------------
CHOOSE_PERIOD = "Choose a start and an end date."
PERIOD_REVERSED = "The start date is after the end date."
NO_DATA = "No data for this logger between {start} and {end}."
NO_DATA_ALL = "No data for any logger of this mast between {start} and {end}."
UNEXPECTED = "Something went wrong while preparing the plots. Please try again."

# ---- ground temperature profile (T10) ------------------------------------------------------
PROFILE_TITLE = "Ground temperature profile"
PROFILE_DAY = "Day"
PROFILE_ENVELOPE = "Envelope"
ENV_DAY = "Day min/max"
ENV_ANNUAL = "Annual envelope"
ENV_BOTH = "Both"
ENVELOPE_HELP = ("Day min/max: the lowest and highest value of the chosen day at each depth. "
                 "Annual envelope: the lowest and highest daily mean of the 365 days up to "
                 "the chosen day.")
PROFILE_EMPTY = "The profile appears here when a logger's data is loaded."
PROFILE_NO_GROUND = "This logger has no ground temperature data in the chosen period, so there is no profile."
PROFILE_ERROR = "The data for the profile could not be loaded. {reason}"

# ---- download (T12) -------------------------------------------------------------------------
DOWNLOAD_TITLE = "Download"
DOWNLOAD_INTRO = ("An Excel workbook with every measurement (one \"full\" sheet per logger) and "
                  "the daily mean, minimum, maximum and count (one \"daily\" sheet per logger) "
                  "of the chosen loggers and calendar years (UTC). Large downloads take a while.")
DOWNLOAD_FROM = "From year"
DOWNLOAD_TO = "To year"
DOWNLOAD_LOGGERS = "Loggers"
DOWNLOAD_ALL = "Toggle all recording devices at this station"
DOWNLOAD_BUTTON = "Download Excel file"
DOWNLOAD_RUNNING = "Preparing the file..."
