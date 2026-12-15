"""The monitoring_db read API and what the apps draw from it (imported as core.mdb.<module>).

Moved from nuki's apps/nuki/v2/ in PLAN_tsp-tabs T1, so that nuki and tsp share one client:

- api_client: the client (v1/v2 metadata, chunked /daily and /raw, the v3 station model);
  it takes plain arguments, each app maps its own settings (nuki: config.client_args).
- rawseries, join, profile: pure computation on the client's series (thinning, joining
  loggers, the ground temperature profile store).
- figures: the Plotly figures (time series rows, the profile template).
- download: the Excel export.
- controls: the plain helpers of the controls, info line, heading, zoom and download
  callbacks (no callback registration).
- layout: the layout pieces shared by the pages (the controls card, the banner, the graphs'
  config; PLAN_tsp-tabs T2).
- texts: the wording these modules use.

Nothing here imports an app's code (apps/, or an app's top-level modules config, v2, v3).
"""
