/* The station map of the tab page's station header (core/tabpage/cards/header.py;
   PLAN_station-map T4). Linked only on a page with a map token, after Leaflet 1.9.4, proj4 and
   proj4leaflet (core/assets/vendor/, as find_artek vendors them).

   The map as find_artek's (find_artek publications/static/publications/js/map/): CRS EPSG:3574
   (North Pole LAEA Atlantic) on the Arctic SDI tile grid, Dataforsyningen's satellite photo
   WMS gl_satellitfoto (layer "ortofoto") in 512 px tiles, the token in the query string
   (browsers can't set headers on tile requests). Satellite only: no layer switcher, overlays,
   underlay or coverage clip.

   dash_clientside.nuki.stationMap(data, config): the clientside callback (Input
   station-map-data, State station-map-config). ``data`` (header.markers): {"station",
   "current": [{lat, lon, label}], "others": [{lat, lon, label}]} or null; ``config``: {"token",
   "attribution"}. The map is made once, on the first call with data (the element
   #station-map stays in the page; Dash never re-renders it), and kept: a new Load replaces
   its two marker groups and moves the view, it does not remake the map. If Dash ever replaced
   the element, the map is made again on it. Markers: L.circleMarker; the loaded station's in
   the page's accent colour (--nuki-accent) with a permanent label, the other stations grey and
   half transparent with a label on hover. Clicking does nothing. The view: centred on the
   loaded station, its markers fitted (at most FIT_MAX_ZOOM; one marker: SITE_ZOOM).

   The element is hidden (display: none) until the first station is loaded, so the map often
   starts without a size. A ResizeObserver calls invalidateSize when the element's size
   changes (shown, or the window resized) and sets a view that waited for a size. The scroll
   wheel zooms only after a click on the map (it has the focus), so the page scrolls past it. */
(function () {
  'use strict';

  var CRS_CODE = 'EPSG:3574';
  var PROJ4_DEF = '+proj=laea +lat_0=90 +lon_0=-40 +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs';
  var GRID_EXTENT = 4889334.802955;
  var TILE_SIZE = 256;
  var MAX_ZOOM = 18;
  var WMS_TILE_SIZE = 512;
  var SATELLITE_WMS = 'https://api.dataforsyningen.dk/wms/gl_satellitfoto';
  var SATELLITE_LAYER = 'ortofoto';
  var SITE_ZOOM = 13;           // one marker: about 4.7 m per pixel, a few km across
  var FIT_MAX_ZOOM = 15;
  var FIT_PADDING = [30, 30];
  var START_VIEW = {lat: 70.0, lng: -44.0, zoom: 4};   // Greenland, until a station is shown
  var ACCENT_FALLBACK = '#1d4f91';
  var OTHER_COLOR = '#5f6b76';

  var crs = null;
  var state = {map: null, el: null, current: null, others: null, pending: null, observer: null};

  function polarCrs() {
    if (!crs) {
      var resolutions = [];
      for (var z = 0; z <= MAX_ZOOM; z++) {
        resolutions.push(2 * GRID_EXTENT / TILE_SIZE / Math.pow(2, z));
      }
      crs = new L.Proj.CRS(CRS_CODE, PROJ4_DEF, {
        origin: [-GRID_EXTENT, GRID_EXTENT],
        resolutions: resolutions,
      });
    }
    return crs;
  }

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function accent(el) {
    var value = window.getComputedStyle(el).getPropertyValue('--nuki-accent');
    return (value && value.trim()) || ACCENT_FALLBACK;
  }

  function hasSize(el) {
    return el.clientWidth > 0 && el.clientHeight > 0;
  }

  function applyView() {
    var map = state.map, data = state.pending;
    if (!map || !data || !hasSize(state.el)) { return; }
    state.pending = null;
    map.invalidateSize(false);
    var points = (data.current || []).map(function (m) { return [m.lat, m.lon]; });
    if (points.length === 1) {
      map.setView(points[0], SITE_ZOOM, {animate: false});
    } else if (points.length > 1) {
      map.fitBounds(L.latLngBounds(points), {padding: FIT_PADDING, maxZoom: FIT_MAX_ZOOM, animate: false});
    }
  }

  function makeMap(el, config) {
    if (state.map) {            // the element was replaced: start again on the new one
      if (state.observer) { state.observer.disconnect(); }
      state.map.remove();
    }
    var map = L.map(el, {crs: polarCrs(), maxZoom: MAX_ZOOM, scrollWheelZoom: false})
      .setView([START_VIEW.lat, START_VIEW.lng], START_VIEW.zoom);
    L.tileLayer.wms(SATELLITE_WMS, {
      layers: SATELLITE_LAYER,
      styles: '',
      format: 'image/png',
      transparent: true,
      version: '1.3.0',
      // No `crs`: Leaflet requests the map CRS (EPSG:3574).
      tileSize: WMS_TILE_SIZE,
      maxZoom: MAX_ZOOM,
      attribution: config.attribution || '',
      // Unknown options become WMS query parameters: `token=<value>`.
      token: config.token,
    }).addTo(map);
    map.on('focus', function () { map.scrollWheelZoom.enable(); });
    map.on('blur', function () { map.scrollWheelZoom.disable(); });
    state.map = map;
    state.el = el;
    state.others = L.layerGroup().addTo(map);
    state.current = L.layerGroup().addTo(map);
    state.observer = null;
    if (window.ResizeObserver) {
      state.observer = new ResizeObserver(function () {
        if (hasSize(el)) {
          map.invalidateSize(false);
          applyView();
        }
      });
      state.observer.observe(el);
    }
    return map;
  }

  function drawMarkers(data, el) {
    var color = accent(el);
    state.others.clearLayers();
    state.current.clearLayers();
    (data.others || []).forEach(function (m) {
      L.circleMarker([m.lat, m.lon], {
        radius: 5, color: OTHER_COLOR, weight: 1, opacity: 0.7,
        fillColor: OTHER_COLOR, fillOpacity: 0.45,
      }).bindTooltip(escapeHtml(m.label), {direction: 'top', offset: [0, -4]})
        .addTo(state.others);
    });
    (data.current || []).forEach(function (m) {
      L.circleMarker([m.lat, m.lon], {
        radius: 7, color: '#ffffff', weight: 2, opacity: 1,
        fillColor: color, fillOpacity: 0.95,
      }).bindTooltip(escapeHtml(m.label), {permanent: true, direction: 'right', offset: [8, 0]})
        .addTo(state.current);
    });
  }

  window.dash_clientside = window.dash_clientside || {};
  window.dash_clientside.nuki = Object.assign(window.dash_clientside.nuki || {}, {
    stationMap: function (data, config) {
      var dc = window.dash_clientside;
      if (!data || !config || !config.token || !window.L || !L.Proj) {
        return dc.no_update;
      }
      var el = document.getElementById('station-map');
      if (!el) { return dc.no_update; }
      if (!state.map || state.el !== el) {
        makeMap(el, config);
      }
      drawMarkers(data, el);
      state.pending = data;
      applyView();
      // the element may become visible only after this call (the header's `hidden` and the
      // column's class come in the same response): try again on the next frame
      window.requestAnimationFrame(function () { applyView(); });
      return data.station || null;
    },
  });
})();
