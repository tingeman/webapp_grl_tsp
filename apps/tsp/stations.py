"""tsp's station rules: which stations are boreholes, and their loggers, from the API v1
metadata (``/api/v1/metadata``). Pure functions on metadata already fetched: nothing here
makes a request.

    stations(metadata)  -> boreholes and their loggers, sorted by identifier

Used by the tab page (tabpage.py: the station list, from ``core.mdb.api_client.Client.
metadata_v1()``) and by the previous page (v1/api_client.py, from its own client's metadata).
A top-level module, so that the tab page does not depend on the package v1 (PLAN_settings-
layout T4b): v1 imports from here, never the other way round.
"""
from __future__ import annotations

import logging

from core.mdb import api_client as mdb_api
from core.mdb import texts as mdb_texts

logger = logging.getLogger("tsp.api")      # as before the move (v1's client logger)

GROUND_TEMPERATURE = "GroundTemperature"


def stations(metadata: dict) -> list[dict]:
    """The boreholes for the selectors: stations with at least one logger that has ground
    temperature sensors at or below the surface (a GroundTemperature time series and
    relative_z <= 0). Sorted by identifier:

        [{"identifier", "label", "devices": [{"value", "label"}, ...]}, ...]

    Station label: the identifier, or "<identifier> · <name>" when the name differs.
    A device's value selects it in the API (v1's ``device_params``): ``serial:<serial>``, or
    ``deveui:<deveui>`` for a logger without a serial (the API cannot combine a deveui with
    a station). A logger with neither is left out. Label: ``<serial> — <display name>``.
    Raises core.mdb.api_client.ApiError (texts API_INVALID; one WARNING logged) if the metadata
    does not have the expected shape.
    """
    try:
        ground_sensors = {t["sensor_id"] for t in metadata.get("timeseries") or []
                          if t.get("name") == GROUND_TEMPERATURE}
        device_ids = {s["recording_device_id"] for s in metadata.get("sensors") or []
                      if s["id"] in ground_sensors and s.get("relative_z") is not None
                      and float(s["relative_z"]) <= 0}
        by_station: dict = {}
        for d in metadata.get("recording_devices") or []:
            if d["id"] not in device_ids:
                continue
            serial, deveui = (d.get("serial") or "").strip(), (d.get("deveui") or "").strip()
            if serial:
                value, ident = f"serial:{serial}", serial
            elif deveui:
                value, ident = f"deveui:{deveui}", deveui
            else:
                continue
            name = (d.get("display_name") or "").strip()
            label = f"{ident} — {name}" if name else ident
            by_station.setdefault(d["station_id"], []).append({"value": value, "label": label})
        out = []
        for s in metadata.get("stations") or []:
            devices = by_station.get(s["id"])
            if not devices:
                continue
            ident, name = s["identifier"], (s.get("name") or "").strip()
            label = ident if not name or name == ident else f"{ident} · {name}"
            out.append({"identifier": ident, "label": label,
                        "devices": sorted(devices, key=lambda x: x["label"])})
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        logger.warning("API metadata has an unexpected shape: %s: %s", type(e).__name__, e)
        raise mdb_api.ApiError(mdb_texts.API_INVALID, f"metadata shape: {e}") from None
    return sorted(out, key=lambda x: x["identifier"])
