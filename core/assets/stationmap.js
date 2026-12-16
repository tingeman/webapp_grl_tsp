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
   "current": [{lat, lon, label, installations}], "others": [{lat, lon, label, station}]} or null; ``config``: {"token",
   "attribution"}. The map is made once, on the first call with data (the element
   #station-map stays in the page; Dash never re-renders it), and kept: a new Load replaces
   its two marker groups and moves the view, it does not remake the map. If Dash ever replaced
   the element, the map is made again on it. Markers: L.circleMarker; the loaded station's a
   red dot with a thin black outline, with a permanent label of the station's name that lists
   the installations at that marker below the name on hover; the other stations smaller light
   grey dots with a black outline, their label on hover. The button under the zoom buttons
   sets the loaded station's view again. A click on another station opens it:
   the page's link ``?st=<station>`` into the dcc.Location "url" (dash_clientside.set_props:
   history.pushState, no reload; the page loads a station from its query, with or without a
   Load button, core/tabpage/callbacks.py load_masts). The view: centred on the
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
  var CURRENT_STYLE = {radius: 7, color: '#000000', weight: 1.5, opacity: 1,
                       fillColor: '#d7191c', fillOpacity: 1};
  var OTHER_STYLE = {radius: 5, color: '#000000', weight: 1.5, opacity: 1,
                     fillColor: '#d3d3d3', fillOpacity: 1};

  var crs = null;
  var state = {map: null, el: null, current: null, others: null, pending: null, observer: null,
               data: null};
  var CENTER_TITLE = 'Centre on the station';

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

  // the button under the zoom buttons: back to the loaded station's view (as after its Load)
  function centerControl() {
    var Control = L.Control.extend({
      options: {position: 'topleft'},
      onAdd: function () {
        var bar = L.DomUtil.create('div', 'leaflet-bar station-map-center');
        var link = L.DomUtil.create('a', '', bar);
        link.href = '#';
        link.title = CENTER_TITLE;
        link.setAttribute('role', 'button');
        link.setAttribute('aria-label', CENTER_TITLE);
        link.innerHTML = '&#8982;';     // ⌖ position indicator
        L.DomEvent.disableClickPropagation(bar);
        L.DomEvent.on(link, 'click', function (e) {
          L.DomEvent.preventDefault(e);
          if (state.data) {
            state.pending = state.data;
            applyView();
          }
        });
        return bar;
      },
    });
    return new Control();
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
    centerControl().addTo(map);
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

  // the label of a loaded station's marker: the name, and on hover the installations below it
  function currentLabel(m, open) {
    var html = escapeHtml(m.label);
    if (open && m.installations && m.installations.length) {
      html += '<div class="station-map-installations">' +
        m.installations.map(escapeHtml).join('<br>') + '</div>';
    }
    return html;
  }

  // a click on another station: the page's link to it, as if followed (no reload)
  function openStation(station) {
    var dc = window.dash_clientside;
    var search = '?st=' + encodeURIComponent(station);
    if (dc && dc.set_props) {
      dc.set_props('url', {search: search});
    } else {
      window.location.search = search;
    }
  }

  function drawMarkers(data) {
    state.others.clearLayers();
    state.current.clearLayers();
    (data.others || []).forEach(function (m) {
      var marker = L.circleMarker([m.lat, m.lon], OTHER_STYLE)
        .bindTooltip(escapeHtml(m.label), {direction: 'top', offset: [0, -6]});
      if (m.station) {
        marker.on('click', function () { openStation(m.station); });
      }
      marker.addTo(state.others);
    });
    (data.current || []).forEach(function (m) {
      var marker = L.circleMarker([m.lat, m.lon], CURRENT_STYLE)
        .bindTooltip(currentLabel(m, false), {permanent: true, direction: 'right', offset: [8, 0],
                                              className: 'station-map-current-label'});
      marker.on('mouseover', function () { marker.setTooltipContent(currentLabel(m, true)); });
      marker.on('mouseout', function () { marker.setTooltipContent(currentLabel(m, false)); });
      marker.addTo(state.current);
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
      drawMarkers(data);
      state.data = data;
      state.pending = data;
      applyView();
      // the element may become visible only after this call (the header's `hidden` and the
      // column's class come in the same response): try again on the next frame
      window.requestAnimationFrame(function () { applyView(); });
      return data.station || null;
    },
  });
})();
