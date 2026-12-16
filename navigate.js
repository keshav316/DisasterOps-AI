"use strict";
/*
 * Rescue navigation: SOS markers, the team's live position, and turn-by-turn
 * routes from OSRM through Leaflet Routing Machine.
 *
 * Routing server: the base URL comes from ROUTING_URL in the server's .env
 * (served by /api/v1/config). The default, https://router.project-osrm.org, is
 * OSRM's public DEMO server: for testing only, with no uptime guarantee and a
 * fair-use limit of about one request per second. For real use, run your own
 * OSRM (https://github.com/Project-OSRM/osrm-backend) and set ROUTING_URL to
 * it; this page needs no change. OpenRouteService uses a different API and an
 * API key, which must never reach the browser: add a small server-side proxy
 * that reads the key from an environment variable and returns OSRM-style JSON.
 */

const $ = id => document.getElementById(id);
const OFF_ROUTE_METERS = 50;       // reroute when this far from the route line
const MIN_REROUTE_MS = 15000;      // never ask the routing server more often than this
const RETRY_FALLBACK_MS = 30000;   // after a failure, try real routing again this often
const POLL_MS = 10000;             // fetch new SOS signals this often
const ARRIVED_METERS = 30;
const LOW_ACCURACY_METERS = 100;

let account = null;
let routingUrl = "https://router.project-osrm.org";
let router = null;
let map = null;
let sosLayer = null;
const sosMarkers = new Map();      // SOS report id -> marker
let sosList = [];
let me = null;                     // { lat, lng, accuracy }
let meMarker = null;
let meCircle = null;
let target = null;                 // the SOS being navigated to
let hospital = null;               // set when planning a trip: team -> SOS -> hospital
let reachedSOS = false;            // on a trip, the SOS has been visited
let hospitalMarker = null;
let routeLine = null;
let routeCoords = null;            // [L.LatLng] of the current route, for off-route checks
let lastRouteAt = 0;
let retryTimer = null;
let routing = false;
let fallback = false;
let centredOnce = false;

function setStatus(text, level = "") {
  $("status").textContent = text;
  $("status").className = level;
}

async function api(path, method = "GET") {
  const response = await fetch("/api/v1" + path, { method, cache: "no-store" });
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error((data && data.detail) || "Request failed");
    error.status = response.status;
    throw error;
  }
  return data;
}

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

// ---------- distances ----------

function metersBetween(a, b) {
  return L.latLng(a.lat, a.lng).distanceTo(L.latLng(b.lat, b.lng));
}

// Shortest distance from point p to the polyline, in meters. A flat projection
// around p is accurate enough at the scale of "am I 50 m off the road".
function distanceToRoute(p, coords) {
  const k = 111320, cos = Math.cos(p.lat * Math.PI / 180);
  const xy = c => [(c.lng - p.lng) * k * cos, (c.lat - p.lat) * k];
  let best = Infinity;
  for (let i = 1; i < coords.length; i++) {
    const [ax, ay] = xy(coords[i - 1]), [bx, by] = xy(coords[i]);
    const dx = bx - ax, dy = by - ay, len = dx * dx + dy * dy;
    const t = len ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / len)) : 0;
    best = Math.min(best, Math.hypot(ax + t * dx, ay + t * dy));
  }
  return best;
}

function formatKm(meters) {
  return meters < 1000 ? Math.round(meters) + " m" : (meters / 1000).toFixed(1) + " km";
}

function formatMinutes(seconds) {
  const minutes = Math.max(1, Math.round(seconds / 60));
  return minutes < 60 ? minutes + " min" : Math.floor(minutes / 60) + " h " + (minutes % 60) + " min";
}

// ---------- SOS markers ----------

function sosPopup(sos) {
  const box = el("div", undefined, "popup");
  box.append(
    el("p", "SOS " + sos.id.slice(0, 8)),
    el("p", "Received " + new Date(sos.receivedAt).toLocaleString()),
    el("p", sos.message || "No description"),
    el("p", sos.lat.toFixed(6) + ", " + sos.lng.toFixed(6)),
  );
  if (sos.onTheWay) box.append(el("p", "🚑 Team on the way"));
  const insight = sos.insight;
  if (insight && insight.status === "DONE") {
    const labels = { LIKELY_REAL: "Likely real event", NO_EVIDENCE: "No public evidence", UNCERTAIN: "Uncertain" };
    box.append(el("p", `🤖 AI check (advisory): ${labels[insight.verdict] || insight.verdict}, ${insight.confidence}%`));
  }
  if (sos.hospitals.length) {
    const h = sos.hospitals[0];
    box.append(el("p", `🏥 Nearest hospital: ${h.name}, ${h.distance_km} km${h.emergency ? " (ER)" : ""}`));
  }
  const go = el("button", "Navigate here", "primary");
  go.type = "button";
  go.addEventListener("click", () => { map.closePopup(); navigateTo(sos); });
  box.append(go);
  if (sos.hospitals.length) {
    const trip = el("button", "Plan rescue trip", "primary");
    trip.type = "button";
    trip.title = "Route to the SOS, then on to the best hospital by road";
    trip.addEventListener("click", () => { map.closePopup(); planTrip(sos); });
    box.append(trip);
  }
  if (sos.assignmentId && !sos.onTheWay) {
    const onWay = el("button", "On my way", "go");
    onWay.type = "button";
    onWay.addEventListener("click", () => markOnTheWay(sos, onWay));
    box.append(onWay);
  }
  return box;
}

async function loadSOS() {
  try {
    let items;
    if (account.role === "responder") {
      // Responders see only the SOS assigned to them or their team.
      items = (await api("/rescue/assignments")).map(a => ({
        report: a.report, assignmentId: a.id, onTheWay: a.status === "CONFIRMED",
      }));
    } else {
      items = (await api("/rescue/reports")).map(r => ({
        report: r, assignmentId: null, onTheWay: r.assignment?.status === "CONFIRMED",
      }));
    }
    sosList = items
      .filter(i => i.report.latitude != null && i.report.longitude != null)
      .map(i => ({
        id: i.report.id, lat: i.report.latitude, lng: i.report.longitude,
        message: i.report.message, receivedAt: i.report.received_at,
        assignmentId: i.assignmentId, onTheWay: i.onTheWay,
        insight: i.report.insight || null,
        hospitals: (i.report.insight && i.report.insight.hospitals) || [],
      }));
    drawSOS();
    $("nearestBtn").disabled = sosList.length === 0;
    if (!target) {
      setStatus(sosList.length ? sosList.length + " SOS with a location." : "No SOS with a location right now.");
    }
  } catch (error) {
    setStatus(error.status === 401 ? "Session ended. Sign in again from the dashboard."
      : "Could not refresh SOS signals. Retrying…", "err");
  }
}

function drawSOS() {
  const ids = new Set(sosList.map(s => s.id));
  for (const [id, marker] of sosMarkers) {
    if (!ids.has(id)) { marker.remove(); sosMarkers.delete(id); }
  }
  for (const sos of sosList) {
    let marker = sosMarkers.get(sos.id);
    if (!marker) {
      marker = L.circleMarker([sos.lat, sos.lng], { radius: 10, color: "#b91c1c", fillColor: "#ef4444", fillOpacity: .9 })
        .addTo(sosLayer);
      sosMarkers.set(sos.id, marker);
    }
    marker.setLatLng([sos.lat, sos.lng]);
    // Rebuild the popup each time so its status and buttons stay current.
    marker.unbindPopup().bindPopup(() => sosPopup(sos));
  }
  if (!centredOnce && !me && sosList.length) {
    map.fitBounds(L.latLngBounds(sosList.map(s => [s.lat, s.lng])).pad(0.3), { maxZoom: 15 });
  }
}

async function markOnTheWay(sos, button) {
  button.disabled = true;
  try {
    await api("/rescue/assignments/" + sos.assignmentId + "/confirm", "POST");
    sos.onTheWay = true;
    map.closePopup();
    await loadSOS();  // refresh first, so its status line does not replace the confirmation
    setStatus("Marked as on the way.");
  } catch (error) {
    button.disabled = false;
    setStatus("Could not update: " + error.message, "err");
  }
}

// ---------- the team's live position ----------

function startTracking() {
  if (!window.isSecureContext) {
    setStatus("Location needs HTTPS (or localhost). Open this page over https://.", "err");
    return;
  }
  if (!navigator.geolocation) {
    setStatus("This browser cannot read location.", "err");
    return;
  }
  navigator.geolocation.watchPosition(onPosition, onPositionError,
    { enableHighAccuracy: true, maximumAge: 5000, timeout: 20000 });
}

function onPosition(position) {
  const { latitude, longitude, accuracy } = position.coords;
  me = { lat: latitude, lng: longitude, accuracy };
  if (!meMarker) {
    meCircle = L.circle([latitude, longitude], { radius: accuracy, color: "#2563eb", weight: 1, fillOpacity: .1 }).addTo(map);
    meMarker = L.circleMarker([latitude, longitude], { radius: 8, color: "#fff", weight: 2, fillColor: "#2563eb", fillOpacity: 1 })
      .bindTooltip("You").addTo(map);
  }
  meMarker.setLatLng([latitude, longitude]);
  meCircle.setLatLng([latitude, longitude]).setRadius(accuracy);
  if (!centredOnce) { map.setView([latitude, longitude], 15); centredOnce = true; }
  if (accuracy > LOW_ACCURACY_METERS && !target) {
    setStatus(`Location is rough (±${Math.round(accuracy)} m). Move outdoors for a better GPS fix.`, "warn");
  }
  checkRoute();
}

function onPositionError(error) {
  if (error.code === 1) setStatus("Location permission denied. Allow location for this site, then reload.", "err");
  else if (error.code === 3) setStatus("Still waiting for a GPS fix…", "warn");
  else setStatus("Location unavailable. Turn on GPS/Location.", "err");
}

// ---------- routing ----------

function navigateTo(sos, viaHospital = null) {
  target = sos;
  hospital = viaHospital;
  reachedSOS = false;
  fallback = false;
  routeCoords = null;
  drawHospital();
  $("clearBtn").hidden = false;
  $("summaryTarget").textContent = "To SOS " + sos.id.slice(0, 8) + (sos.message ? " · " + sos.message : "")
    + (hospital ? ", then " + hospital.name : "");
  if (!me) {
    setStatus("Waiting for your location before routing…", "warn");
    return;
  }
  requestRoute(true);
}

// Called on every GPS update while navigating.
function checkRoute() {
  if (!target || !me) return;
  if (!reachedSOS && metersBetween(me, target) < ARRIVED_METERS) {
    if (!hospital) return setStatus("You have arrived at the SOS location.", "");
    reachedSOS = true;  // continue to the hospital from here
    setStatus("At the SOS. Continuing to " + hospital.name + ".", "");
    return requestRoute(true);
  }
  if (reachedSOS && metersBetween(me, hospital) < ARRIVED_METERS) {
    return setStatus("You have arrived at " + hospital.name + ".", "");
  }
  if (!routeCoords && !routing) return requestRoute(true);          // first route after GPS arrives
  if (fallback) {
    if (Date.now() - lastRouteAt > RETRY_FALLBACK_MS) requestRoute(false);
    drawStraightLine();
    return;
  }
  const off = distanceToRoute(me, routeCoords);
  if (off > Math.max(OFF_ROUTE_METERS, me.accuracy || 0)) {
    requestRoute(false);
    setStatus(`Off route by ${Math.round(off)} m. Recalculating…`, "warn");
  }
}

// Returns true when a request was actually sent (throttled otherwise).
function requestRoute(force) {
  if (routing || !target || !me) return false;
  const wait = MIN_REROUTE_MS - (Date.now() - lastRouteAt);
  if (!force && wait > 0) {
    // Throttled: check again once the window ends, even if GPS sends no new update.
    if (!retryTimer) retryTimer = setTimeout(() => { retryTimer = null; checkRoute(); }, wait + 100);
    return false;
  }
  clearTimeout(retryTimer);
  retryTimer = null;
  routing = true;
  lastRouteAt = Date.now();
  const goal = target;
  router.route(
    stops().map(p => L.Routing.waypoint(L.latLng(p.lat, p.lng))),
    (error, routes) => {
      routing = false;
      if (goal !== target) return;                                    // user picked another SOS meanwhile
      if (error || !routes || !routes.length) return routeFailed(error);
      showRoute(routes[0]);
    },
  );
  return true;
}

function showRoute(route) {
  fallback = false;
  routeCoords = route.coordinates;
  if (routeLine) routeLine.remove();
  routeLine = L.polyline(route.coordinates, { color: "#2563eb", weight: 6, opacity: .85 }).addTo(map);
  $("summaryMain").textContent = formatKm(route.summary.totalDistance) + " · " + formatMinutes(route.summary.totalTime);
  $("routeNote").textContent = "";
  const formatter = new L.Routing.Formatter();
  $("steps").replaceChildren(...route.instructions.map((step, i) => {
    const item = el("li");
    item.append(el("span", formatter.formatInstruction(step, i)), el("span", step.distance ? formatKm(step.distance) : ""));
    return item;
  }));
  fitRoute();  // after the steps are listed, so the sheet's real height is known
  setStatus("Route ready. Updates as you move.");
}

// Zoom to the route, keeping it clear of the bottom sheet on phones.
function fitRoute() {
  if (!routeLine) return;
  // Leaflet ignores a new zoom while a zoom animation is running (for example the
  // first "centre on me"), so wait for it to finish.
  if (map._animatingZoom) {
    map.once("zoomend", fitRoute);
    return;
  }
  const sheet = $("sheet");
  const overlay = getComputedStyle(sheet).position === "absolute";
  map.fitBounds(routeLine.getBounds(), {
    maxZoom: 17,
    paddingTopLeft: [24, 24],
    paddingBottomRight: [24, overlay ? sheet.offsetHeight + 24 : 24],
  });
}

function routeFailed(error) {
  fallback = true;
  routeCoords = null;
  $("steps").replaceChildren();
  let reason = "The routing server could not be reached.";
  if (!navigator.onLine) reason = "No internet connection.";
  else if (error && error.status === -1) reason = "The routing server timed out.";
  else if (error && /NoRoute|no route/i.test(String(error.message))) reason = "No road route was found to this point.";
  $("routeNote").textContent = reason + " Showing a straight line instead; follow roads with care.";
  setStatus(reason + " Will retry automatically.", "err");
  drawStraightLine();
}

// The remaining stops: me, the SOS (unless already visited) and the hospital on a trip.
function stops() {
  const list = [me];
  if (!reachedSOS) list.push(target);
  if (hospital) list.push({ lat: hospital.latitude, lng: hospital.longitude });
  return list;
}

function drawStraightLine() {
  if (!target || !me) return;
  const points = stops();
  if (routeLine) routeLine.remove();
  routeLine = L.polyline(points.map(p => [p.lat, p.lng]), { color: "#f59e0b", weight: 4, dashArray: "8 8" }).addTo(map);
  let meters = 0;
  for (let i = 1; i < points.length; i++) meters += metersBetween(points[i - 1], points[i]);
  $("summaryMain").textContent = formatKm(meters) + " straight-line";
}

function drawHospital() {
  if (hospitalMarker) hospitalMarker.remove();
  hospitalMarker = null;
  if (!hospital) return;
  hospitalMarker = L.circleMarker([hospital.latitude, hospital.longitude],
    { radius: 9, color: "#065f46", weight: 2, fillColor: "#10b981", fillOpacity: 1 })
    .bindTooltip("🏥 " + hospital.name).addTo(map);
}

// Pick the hospital with the shortest road distance from the SOS, then route
// team -> SOS -> hospital. Falls back to straight-line distance.
async function planTrip(sos) {
  setStatus("Choosing the best hospital by road…");
  const candidates = sos.hospitals.slice(0, 8);
  let best = null;
  let byRoad = false;
  try {
    const coords = [{ lat: sos.lat, lng: sos.lng }, ...candidates.map(h => ({ lat: h.latitude, lng: h.longitude }))]
      .map(p => p.lng.toFixed(6) + "," + p.lat.toFixed(6)).join(";");
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 10000);
    const response = await fetch(`${routingUrl}/table/v1/driving/${coords}?sources=0&annotations=distance`,
      { signal: controller.signal });
    clearTimeout(timer);
    const data = await response.json();
    if (!response.ok || data.code !== "Ok") throw new Error(data.code || "table failed");
    data.distances[0].slice(1).forEach((meters, i) => {
      // Prefer hospitals with an emergency department when within 2 km of the best.
      const score = meters == null ? null : meters - (candidates[i].emergency ? 2000 : 0);
      if (score != null && (!best || score < best.score)) best = { hospital: candidates[i], meters, score };
    });
    byRoad = Boolean(best);
  } catch {
    // No road answer: use the straight-line order from the server.
  }
  if (!best) best = { hospital: candidates[0], meters: candidates[0].distance_km * 1000 };
  navigateTo(sos, best.hospital);
  // Keep the reason for the choice visible in the summary, not just the status line.
  $("summaryTarget").textContent += ` (${formatKm(best.meters)} from the SOS ${byRoad ? "by road" : "in a straight line"})`;
}

function clearRoute() {
  clearTimeout(retryTimer);
  retryTimer = null;
  target = null;
  hospital = null;
  reachedSOS = false;
  drawHospital();
  routeCoords = null;
  fallback = false;
  if (routeLine) routeLine.remove();
  routeLine = null;
  $("steps").replaceChildren();
  $("summaryMain").textContent = "No route yet";
  $("summaryTarget").textContent = "Tap a red SOS marker, then “Navigate here”.";
  $("routeNote").textContent = "";
  $("clearBtn").hidden = true;
  setStatus(sosList.length + " SOS with a location.");
}

// ---------- nearest SOS by road ----------

async function nearestSOS() {
  if (!me) return setStatus("Waiting for your location first…", "warn");
  if (!sosList.length) return;
  const button = $("nearestBtn");
  button.disabled = true;
  setStatus("Finding the nearest SOS by road…");
  // OSRM's table service gives road distances from us to every candidate in one
  // request. Keep the list short: the closest 25 in a straight line.
  const candidates = [...sosList].sort((a, b) => metersBetween(me, a) - metersBetween(me, b)).slice(0, 25);
  let best = null;
  let byRoad = false;
  try {
    const coords = [me, ...candidates].map(p => p.lng.toFixed(6) + "," + p.lat.toFixed(6)).join(";");
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 10000);
    const response = await fetch(`${routingUrl}/table/v1/driving/${coords}?sources=0&annotations=distance`,
      { signal: controller.signal });
    clearTimeout(timer);
    const data = await response.json();
    if (!response.ok || data.code !== "Ok") throw new Error(data.code || "table failed");
    data.distances[0].slice(1).forEach((meters, i) => {
      if (meters != null && (!best || meters < best.meters)) best = { sos: candidates[i], meters };
    });
    byRoad = Boolean(best);
  } catch {
    // No road answer: fall back to straight-line distance.
  }
  if (!best) best = { sos: candidates[0], meters: metersBetween(me, candidates[0]) };
  button.disabled = false;
  setStatus(`Nearest SOS: ${formatKm(best.meters)} ${byRoad ? "by road" : "in a straight line (road distance unavailable)"}.`,
    byRoad ? "" : "warn");
  navigateTo(best.sos);
}

// ---------- start-up ----------

function setupSheet() {
  const handle = $("sheetHandle");
  handle.addEventListener("click", () => {
    const collapsed = $("sheet").classList.toggle("collapsed");
    handle.textContent = collapsed ? "▴ Show directions" : "▾ Hide directions";
    handle.setAttribute("aria-expanded", String(!collapsed));
  });
}

async function start() {
  setupSheet();
  if (!window.L || !L.Routing) {
    setStatus("Map libraries could not load. Check your internet connection and reload.", "err");
    return;
  }
  try {
    account = await api("/auth/me");
  } catch {
    setStatus("Sign in on the dashboard first, then open navigation again.", "err");
    return;
  }
  if (account.role !== "responder" && account.role !== "dispatcher") {
    setStatus("Navigation is for rescue teams and dispatchers.", "err");
    return;
  }
  try {
    const config = await api("/config");
    if (config.routing_url) routingUrl = config.routing_url;
  } catch { /* keep the default */ }

  map = L.map("map").setView([20.5937, 78.9629], 5);
  // OpenStreetMap's tiles are free for light use; the attribution must stay visible.
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "&copy; OpenStreetMap contributors", maxZoom: 19,
  }).addTo(map);
  sosLayer = L.layerGroup().addTo(map);
  router = L.Routing.osrmv1({
    serviceUrl: routingUrl + "/route/v1",
    profile: "driving",
    timeout: 15000,
    suppressDemoServerWarning: true,   // the demo server limits are documented above
  });

  $("nearestBtn").addEventListener("click", nearestSOS);
  $("centerBtn").addEventListener("click", () => me ? map.setView([me.lat, me.lng], 16) : setStatus("No location yet.", "warn"));
  $("clearBtn").addEventListener("click", clearRoute);
  window.addEventListener("online", () => { if (fallback) requestRoute(true); });

  await loadSOS();
  setInterval(loadSOS, POLL_MS);
  startTracking();
}

start();
