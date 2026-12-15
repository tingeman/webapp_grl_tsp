"""Texts of the phase 2 page (one place for wording, as in webapp_grl_tsp/app/texts.py).

The texts the shared modules in core/mdb/ use (API problems, info line, heading, figure rows,
profile figure, download messages, workbook; since PLAN_tsp-tabs T2 also the controls, the
banner and the profile and download forms, which the tab page shares) are in core/mdb/texts.py
and re-exported here, so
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
# the banner at the top of both pages (v2 and v3): core.mdb.texts.BANNER, then a link to the
# other layout
BANNER_LINK = "Try the V3 layout."
V0P1_NOTE = ("Note: ground temperatures of Masts 6, 7 and 9 from September–October 2026 were "
             "logged with a program version (V0.1) that put some values in the wrong column. "
             "They were corrected before being stored;")
V0P1_LINK = "see how."
FOOTER = ("Data: DTU Sustain monitoring database. Times are UTC; daily values are per UTC "
          "day.")

# ---- messages -------------------------------------------------------------------------------
NO_DATA = "No data for this logger between {start} and {end}."
NO_DATA_ALL = "No data for any logger of this mast between {start} and {end}."

# ---- ground temperature profile (T10) ------------------------------------------------------
PROFILE_TITLE = "Ground temperature profile"
PROFILE_NO_GROUND = "This logger has no ground temperature data in the chosen period, so there is no profile."

# ---- download (T12) -------------------------------------------------------------------------
DOWNLOAD_TITLE = "Download"
