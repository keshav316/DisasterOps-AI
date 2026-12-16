"use strict";

const $ = id => document.getElementById(id);

// Sign-in and sign-up are full pages with their own address, so Back,
// refresh and shared links work. Other panels still open in place.
const PAGE_ROUTES = { "modal-login": "/signin", "modal-register": "/signup", "modal-rescue-login": "/staff/signin" };
const ROUTE_PAGES = Object.fromEntries(Object.entries(PAGE_ROUTES).map(([id, path]) => [path, id]));

function showPage(id) {
  for (const page of Object.keys(PAGE_ROUTES)) $(page).classList.toggle("hidden", page !== id);
  document.body.classList.toggle("page-open", Boolean(id));
  if (!id) return;
  const page = $(id);
  page.classList.remove("page-enter");
  void page.offsetWidth;  // restart the entrance animation
  page.classList.add("page-enter");
  page.scrollTop = 0;
  setTimeout(() => {
    // Focus the first visible input, or the first visible choice when there is none.
    const visible = [...page.querySelectorAll("input:not([type=hidden]), .auth-card button:not([aria-label=Close])")]
      .filter(node => node.offsetParent !== null);
    (visible.find(node => node.tagName === "INPUT") || visible[0])?.focus({ preventScroll: true });
  }, 50);
}

function openModal(id) {
  if (!PAGE_ROUTES[id]) return $(id).classList.remove("hidden");
  if (location.pathname !== PAGE_ROUTES[id]) history.pushState({ page: id }, "", PAGE_ROUTES[id]);
  showPage(id);
}

function closeModal(id) {
  if (!PAGE_ROUTES[id]) return $(id).classList.add("hidden");
  showPage(null);
  if (location.pathname !== PAGE_ROUTES[id]) return;
  if (history.state && history.state.page === id) history.back();
  else history.replaceState(null, "", "/");
}

window.addEventListener("popstate", () => {
  const id = ROUTE_PAGES[location.pathname] || null;
  if (id === "modal-register") selectSignupType("choose");
  showPage(id);
});

document.addEventListener("keydown", event => {
  const open = Object.keys(PAGE_ROUTES).find(id => !$(id).classList.contains("hidden"));
  if (event.key === "Escape" && open) closeModal(open);
});
const openLoginModal = () => openModal("modal-login");
function selectSignupType(type) {
  $("regStepChoose").classList.toggle("hidden", type !== "choose");
  $("regCitizenForm").classList.toggle("hidden", type !== "citizen");
  $("regRescueForm").classList.toggle("hidden", type !== "rescue");
  for (const id of ["regError", "regNotice", "regOrgError", "regOrgNotice"]) {
    $(id).classList.add("hidden");
  }
}

const openRegisterModal = () => {
  selectSignupType("choose");
  openModal("modal-register");
};
const openRescueLoginModal = () => openModal("modal-rescue-login");
const toggleProfileDropdown = () => $("profileDropdown").classList.toggle("hidden");

let account = null;
let pendingSOS = null;
let sendingSOS = false;
let motionHandler = null;
let map = null;
let markers = null;
let queueOffset = 0;
let citizenOffset = 0;
let queueVersion = 0;
let citizenVersion = 0;
let insightTimer = null;
let liveTimer = null;
let liveVersion = 0;
let citizenMap = null;
const liveLayers = { citizen: new Map(), rescue: new Map() };
const livePollMs = 5000;
const pageSize = 50;
const gatewayStorageKey = "disasterops_gateway_number";

const HOSPITALS = [
  { name: "AIIMS Trauma Center", state: "Delhi", region: "South Delhi", dist: "3.2 km", amb: 14, maxAmb: 16, beds: 48, icu: 12, food: 450, meds: 980 },
  { name: "Safdarjung Emergency", state: "Delhi", region: "South Delhi", dist: "4.1 km", amb: 9, maxAmb: 12, beds: 64, icu: 7, food: 600, meds: 1250 },
  { name: "LNJP Central Hospital", state: "Delhi", region: "Central Delhi", dist: "6.8 km", amb: 8, maxAmb: 10, beds: 35, icu: 4, food: 320, meds: 800 },
  { name: "Medanta The Medicity", state: "Haryana", region: "Gurugram", dist: "16.4 km", amb: 15, maxAmb: 20, beds: 85, icu: 21, food: 900, meds: 2400 }
];

async function api(path, method = "GET", body) {
  let response;
  try {
    response = await fetch("/api/v1" + path, {
      method,
      cache: "no-store",
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    // The browser could not reach the server at all ("Failed to fetch").
    throw new Error(navigator.onLine
      ? "Can't reach the DisasterOps server. Check that it is running, then try again."
      : "You're offline. Connect to the internet and try again.");
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({ detail: "The server sent an unexpected reply." }));
  if (!response.ok) {
    const error = new Error(data.detail || "Request failed");
    error.status = response.status;
    throw error;
  }
  return data;
}

function setSession(next) {
  account = next;
  clearTimeout(insightTimer);
  pendingSOS = null;
  queueOffset = citizenOffset = 0;
  if (motionHandler) window.removeEventListener("devicemotion", motionHandler);
  motionHandler = null;
  $("shakeButton").textContent = "Enable shake detection";
  markers?.clearLayers();
  resetLive();
  for (const id of ["workQueue", "queuePages", "citizenReports", "citizenPages",
                    "citizenNotice", "queueNotice", "navUsername", "menuUsername", "staffRole"]) {
    $(id).textContent = "";
  }
  closeModal("profileDropdown");
  clearSMSPanel();

  const citizen = account?.role === "citizen";
  const staff = account?.role === "dispatcher" || account?.role === "responder";
  const dispatcher = account?.role === "dispatcher";
  const responder = account?.role === "responder";
  for (const [id, visible] of [
    ["view-landing", !account], ["navPublicButtons", !account],
    ["view-citizen-dashboard", citizen], ["navCitizenTabs", citizen], ["navUserProfile", citizen],
    ["view-rescue-dashboard", staff], ["navRescueBadge", staff], ["navRescueLogoutBtn", staff],
    ["rescueSettingsSection", dispatcher], ["responderLiveSection", responder],
  ]) $(id).classList.toggle("hidden", !visible);

  if (citizen) {
    // Accounts created before email signup still have only a username.
    const label = account.email || "@" + account.username;
    $("navUsername").textContent = $("menuUsername").textContent = label;
    $("navUserInitial").textContent = (account.email || account.username)[0].toUpperCase();
    $("liveLinkButton").classList.toggle("hidden", !account.email);
    renderCheckin(account.safety_status, account.safety_updated_at);
    renderHospitals();
    switchCitizenTab("sos");
    refreshCitizenReports();
    startLive();
  } else if (staff) {
    const orgLabel = account.organization ? " · " + account.organization.name : "";
    $("staffRole").textContent = account.role + " · @" + account.username + orgLabel + (account.email ? " (" + account.email + ")" : "");
    if (dispatcher && $("hqEmailInput")) {
      $("hqEmailInput").value = account.email || "";
      $("hqEmailNotice").textContent = "";
    }
    if (responder && $("teamEmailInput")) {
      $("teamEmailInput").value = account.email || "";
      $("responderLocationNotice").textContent = "";
    }
    $("workQueueTitle").textContent = dispatcher ? "SOS review queue" : "My assignments (ordered by priority)";
    renderMap([], []);
    if (dispatcher) {
      refreshTeams().then(() => { if (account === next) refreshQueue(); });
    } else {
      refreshQueue();
    }
    startLive();
  }
}

function handleBrandClick() {
  if (account?.role === "citizen") switchCitizenTab("sos");
  else window.scrollTo({ top: 0 });
}

async function handleLogin(event, identityId, passwordId, errorId, modalId) {
  event.preventDefault();
  const button = event.submitter || event.target.querySelector('button[type="submit"]');
  button.disabled = true;
  $(errorId).classList.add("hidden");
  try {
    const rawIdentity = $(identityId).value.trim();
    const identity = rawIdentity.startsWith("@") ? rawIdentity.slice(1) : rawIdentity;
    const field = identity.includes("@") ? "email" : "username";
    await api("/auth/login", "POST", { [field]: identity, password: $(passwordId).value });
    const session = await api("/auth/me");
    closeModal(modalId);
    setSession(session);
  } catch (error) {
    $(errorId).textContent = error.message;
    $(errorId).classList.remove("hidden");
  } finally {
    $(passwordId).value = "";
    button.disabled = false;
  }
}

const handleCitizenLogin = e => handleLogin(e, "loginEmail", "loginPassword", "loginError", "modal-login");
const handleRescueLogin = e => handleLogin(e, "rescueUser", "rescuePass", "rescueLoginError", "modal-rescue-login");

async function handleCitizenRegister(event) {
  event.preventDefault();
  const notice = $("regError");
  const button = event.submitter || event.target.querySelector('button[type="submit"]');
  const sent = $("regNotice");
  notice.classList.add("hidden");
  sent.classList.add("hidden");
  button.disabled = true;
  const email = $("regEmail").value.trim();
  const password = $("regPassword").value;
  try {
    if (password !== $("regConfirmPassword").value) throw new Error("Passwords do not match.");
    await api("/auth/register", "POST", { email, password, phone: $("regPhone").value.trim() || null });
    event.target.reset();
    sent.textContent = "Check your inbox and spam folder. Open the link on your phone within 30 minutes, "
      + "enter this password, then sign in here to see the live location.";
    sent.classList.remove("hidden");
  } catch (error) {
    notice.textContent = error.status === 422
      ? "Check the email, the password (8+ characters) and the phone number (+ and country code)."
      : error.message;
    notice.classList.remove("hidden");
  } finally {
    button.disabled = false;
  }
}

async function handleRescueOrgRegister(event) {
  event.preventDefault();
  const err = $("regOrgError");
  const sent = $("regOrgNotice");
  const button = event.submitter || event.target.querySelector('button[type="submit"]');
  err.classList.add("hidden");
  sent.classList.add("hidden");
  button.disabled = true;
  const password = $("regOrgPassword").value;
  try {
    if (password !== $("regOrgConfirm").value) throw new Error("Passwords do not match.");
    await api("/auth/register-rescue", "POST", {
      organization_name: $("regOrgName").value.trim(),
      org_type: $("regOrgType").value,
      email: $("regOrgEmail").value.trim().toLowerCase(),
      username: $("regOrgUsername").value.trim().toLowerCase(),
      password,
    });
    event.target.reset();
    sent.textContent = "Verification email sent (valid for 30 minutes). Open the link to activate your Rescue Organization, then sign in under Rescue Dept.";
    sent.classList.remove("hidden");
  } catch (error) {
    err.textContent = error.status === 422
      ? "Check the organization name, email, username (letters/numbers/_/-), and password (8+ characters)."
      : error.message;
    err.classList.remove("hidden");
  } finally {
    $("regOrgPassword").value = "";
    $("regOrgConfirm").value = "";
    button.disabled = false;
  }
}

async function handleLogout() {
  try {
    await api("/auth/logout", "POST");
    setSession(null);
  } catch {
    alert("Sign-out could not be confirmed. Reconnect and try again.");
  }
}

function switchCitizenTab(tab) {
  const sos = tab === "sos";
  $("tabContentSos").classList.toggle("hidden", !sos);
  $("tabContentHospital").classList.toggle("hidden", sos);
  $("tabBtnSos").setAttribute("aria-pressed", sos);
  $("tabBtnHospital").setAttribute("aria-pressed", !sos);
}

function renderHospitals() {
  const grid = $("citizenHospitalGrid");
  grid.replaceChildren();
  for (const h of HOSPITALS) {
    const card = dom("article", "", "p-3 rounded-xl bg-slate-900 border border-slate-800 space-y-1 text-xs");
    card.append(dom("h3", h.name, "font-bold"),
      dom("p", h.dist + " · Beds " + h.beds + " · ICU " + h.icu + " · Ambulances " + h.amb + "/" + h.maxAmb),
      dom("p", "Food packs " + h.food + " · Medicine units " + h.meds));
    grid.append(card);
  }
}

function getLocation() {
  return new Promise(resolve => {
    if (!navigator.geolocation) return resolve({});
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve({
        latitude: coords.latitude, longitude: coords.longitude,
        ...(coords.accuracy <= 100000 ? { accuracy_meters: coords.accuracy } : {}),
      }),
      () => resolve({}),
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 0 },
    );
  });
}

async function enableShake() {
  if (account?.role !== "citizen" || !window.DeviceMotionEvent || motionHandler) return;
  try {
    if (DeviceMotionEvent.requestPermission &&
        await DeviceMotionEvent.requestPermission() !== "granted") throw new Error();
  } catch {
    $("citizenNotice").textContent = "Motion permission is unavailable.";
    return;
  }
  if (account?.role !== "citizen") return;
  let previous = null;
  let lastPrompt = 0;
  motionHandler = event => {
    const current = event.accelerationIncludingGravity || event.acceleration;
    if (!current || ![current.x, current.y, current.z].every(Number.isFinite)) return;
    const before = previous;
    previous = current;
    if (!before || sendingSOS || Date.now() - lastPrompt < 10000) return;
    const delta = Math.abs(current.x - before.x) + Math.abs(current.y - before.y) + Math.abs(current.z - before.z);
    if (delta <= 26) return;
    lastPrompt = Date.now();
    if (confirm("Shake detected. Submit an SOS report?")) handleCitizenStatusUpdate("HELP", "SHAKE_DEVICE");
  };
  window.addEventListener("devicemotion", motionHandler);
  $("shakeButton").textContent = "Shake detection enabled";
}

function renderCheckin(status, updatedAt) {
  $("statusTitle").textContent = status === "SAFE" ? "I am safe" : (status || "No check-in recorded");
  $("statusTimestamp").textContent = updatedAt ? new Date(updatedAt).toLocaleString() : "—";
}

async function handleCitizenStatusUpdate(status, source) {
  const active = account;
  if (active?.role !== "citizen" || sendingSOS) return;
  const notice = $("citizenNotice");
  if (status === "SAFE") {
    try {
      const checkin = await api("/citizen/safety", "PUT", { status: "SAFE" });
      if (account !== active) return;
      renderCheckin(checkin.status, checkin.updated_at);
      notice.textContent = "Safety check-in recorded.";
    } catch (error) {
      if (account === active) notice.textContent = "Check-in could not be confirmed. " + error.message;
    }
    return;
  }
  sendingSOS = true;
  notice.textContent = pendingSOS ? "Retrying SOS…" : "Getting a GPS fix before sending SOS…";
  try {
    if (!pendingSOS) {
      const location = await getLocation();
      if (account !== active) return;
      pendingSOS = { request_id: crypto.randomUUID(), source, ...location };
    }
    notice.textContent = "Sending SOS…";
    const ack = await api("/citizen/sos", "POST", pendingSOS);
    if (account !== active) return;
    if (ack.status !== "acknowledged" || !ack.report_id) throw new Error("Missing acknowledgment");
    pendingSOS = null;
    notice.textContent = "SOS received by DisasterOps. Report " + ack.report_id;
    citizenOffset = 0;
    refreshCitizenReports();
  } catch {
    if (account === active) notice.textContent =
      "SOS receipt is unconfirmed. Tap NEED HELP to retry, or use the SMS option if configured.";
  } finally {
    sendingSOS = false;
  }
}

function clearSMSPanel() {
  $("smsLink").removeAttribute("href");
  $("smsLink").classList.add("hidden");
  $("smsNotice").textContent = "";
  closeModal("smsPanel");
}

async function triggerOfflineSMSFallback(kind) {
  clearSMSPanel();
  openModal("smsPanel");
  const notice = $("smsNotice");
  const number = localStorage.getItem(gatewayStorageKey);
  if (!/^\+[1-9][0-9]{6,14}$/.test(number || "")) {
    notice.textContent = "The project SMS gateway number is unavailable.";
    return;
  }
  notice.textContent = "Getting your location…";
  const fix = await getLocation();
  if ($("smsPanel").classList.contains("hidden")) return;
  const prefix = kind === "LOC" ? "DISASTEROPS LOC" : "DISASTEROPS SOS";
  const coords = fix.latitude == null ? "" : " Lat: " + fix.latitude.toFixed(6) + " Lon: " + fix.longitude.toFixed(6);
  $("smsLink").href = "sms:" + number + (/(iPad|iPhone|iPod)/.test(navigator.userAgent) ? "&" : "?")
    + "body=" + encodeURIComponent(prefix + coords);
  $("smsLink").classList.remove("hidden");
  notice.textContent = "SMS draft ready" + (coords ? " with location." : " without a GPS fix.")
    + " Open the SMS app and tap Send. DisasterOps has yet to acknowledge receipt.";
  notice.scrollIntoView({ block: "nearest" });
}

function dom(tag, text, className = "") {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

function action(text, handler) {
  const button = dom("button", text, "px-2.5 py-1.5 rounded bg-slate-700 text-white text-xs hover:bg-slate-600");
  button.type = "button";
  button.addEventListener("click", () => handler(button));
  return button;
}

function pages(target, offset, count, onPage) {
  target.replaceChildren();
  if (offset > 0) target.append(action("Previous", () => onPage(offset - pageSize)));
  if (count === pageSize) target.append(action("Next", () => onPage(offset + pageSize)));
}

const PRIORITY_LABELS = {
  1: "#1 Rescue First",
  2: "#2 High",
  3: "#3 Normal",
  4: "#4 Low",
  5: "#5 Standby",
};

let rescueTeams = [];
let rescueResponders = [];
let lastTeamLocations = [];

function reportCard(report, assignment) {
  const card = dom("article", "", "p-3 rounded-lg bg-slate-800 space-y-1 text-sm break-words");
  card.append(dom("p", report.source + " · " + new Date(report.received_at).toLocaleString(), "font-bold"),
    dom("p", "Report " + report.id),
    dom("p", report.latitude == null ? "Location unavailable" : report.latitude + ", " + report.longitude),
    dom("p", assignment?.status === "CONFIRMED" ? "Assignment confirmed" :
      assignment ? "Assignment awaiting responder confirmation" : "SOS received · Awaiting assignment"));
  if (assignment) {
    const target = assignment.team_name ? "Team: " + assignment.team_name
      : assignment.responder_username ? "Responder: @" + assignment.responder_username : "";
    const prio = PRIORITY_LABELS[assignment.priority_rank || 1] || ("#" + assignment.priority_rank);
    card.append(dom("p", prio + (target ? " · " + target : ""), "text-xs font-bold text-amber-300"));
    if (assignment.distance_km != null) {
      card.append(dom("p", "Distance from team: " + assignment.distance_km + " km", "text-xs font-bold text-blue-300"));
    }
  }
  if (report.latitude != null && report.longitude != null) {
    const links = dom("div", "", "flex flex-wrap items-center gap-3 text-xs");
    if (account && account.role !== "citizen") {
      const focusBtn = action("Focus on map", () => {
        $("rescueLeafletMap").scrollIntoView({ behavior: "smooth", block: "center" });
        if (map) map.flyTo([report.latitude, report.longitude], 17, { animate: true, duration: 0.7 });
      }, "text-amber-300 underline");
      links.append(focusBtn);
    }
    const nav = dom("a", "Navigate in Google Maps", "inline-block text-xs text-blue-300 underline");
    const origin = assignment?.team_latitude != null && assignment?.team_longitude != null
      ? "&origin=" + encodeURIComponent(assignment.team_latitude + "," + assignment.team_longitude) : "";
    nav.href = "https://www.google.com/maps/dir/?api=1" + origin + "&destination=" +
      encodeURIComponent(report.latitude + "," + report.longitude) + "&travelmode=driving";
    nav.target = "_blank";
    nav.rel = "noopener noreferrer";
    links.append(nav);
    card.append(links);
  }
  if (report.phone) card.append(dom("p", "Unverified callback: " + report.phone));
  if (report.message) card.append(dom("p", report.message, "whitespace-pre-wrap"));
  if (report.insight) card.append(insightBlock(report.insight));
  return card;
}

const VERDICTS = {
  LIKELY_REAL: ["Likely real event", "text-red-300"],
  NO_EVIDENCE: ["No public evidence found", "text-slate-300"],
  UNCERTAIN: ["Uncertain", "text-amber-300"],
};

// Advisory AI result: never hides or decides anything, the dispatcher does.
function insightBlock(insight) {
  const box = dom("div", "", "mt-2 p-3 rounded-lg border border-sky-500/30 bg-slate-900/70 space-y-1.5 text-xs");
  box.append(dom("p", "🤖 AI check · advisory", "font-bold text-sky-300"));
  if (insight.status === "PENDING") {
    box.append(dom("p", "Checking the news and nearby hospitals…", "text-slate-300"));
  } else if (insight.status === "DONE") {
    const [label, color] = VERDICTS[insight.verdict] || ["Unknown", "text-slate-300"];
    box.append(dom("p", label + " · " + insight.confidence + "% confidence"
      + (insight.event_type && insight.event_type !== "unknown" ? " · " + insight.event_type : ""), "font-bold " + color));
    if (insight.place) box.append(dom("p", "Area: " + insight.place, "text-slate-300"));
    if (insight.summary) box.append(dom("p", insight.summary, "text-slate-200"));
    if (insight.suggested_priority) {
      box.append(dom("p", "Suggested priority: " + (PRIORITY_LABELS[insight.suggested_priority] || insight.suggested_priority),
        "text-amber-300 font-semibold"));
    }
    const cited = insight.sources.filter(source => source.cited);
    if (cited.length) {
      const list = dom("ul", "", "list-disc pl-4 space-y-0.5");
      for (const source of cited) {
        const item = dom("li");
        if (/^https?:\/\//.test(source.url)) {
          const link = dom("a", source.title || source.url, "text-sky-300 underline break-words");
          link.href = source.url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          item.append(link);
        } else {
          item.textContent = source.title;
        }
        if (source.published) item.append(" · " + source.published);
        list.append(item);
      }
      box.append(dom("p", "Sources:", "text-slate-400"), list);
    }
  } else {
    box.append(dom("p", insight.status === "SKIPPED" ? "AI check is not configured on this server."
      : "AI check unavailable (" + (insight.error || "error") + ").", "text-slate-400"));
  }
  if (insight.hospitals && insight.hospitals.length) {
    box.append(dom("p", "Nearest hospitals: " + insight.hospitals.slice(0, 3).map(h =>
      h.name + " " + h.distance_km + " km" + (h.emergency ? " (ER)" : "")).join(" · "), "text-slate-300"));
  }
  box.append(dom("p", "AI can be wrong. Verify before acting.", "text-[10px] text-slate-500"));
  return box;
}

async function refreshCitizenReports() {
  const active = account;
  const version = ++citizenVersion;
  try {
    const reports = await api("/citizen/sos?offset=" + citizenOffset);
    if (account !== active || version !== citizenVersion) return;
    $("citizenReports").replaceChildren(...reports.map(report => reportCard(report, report.assignment)));
    if (reports.length === 0) $("citizenReports").textContent = "No reports on this page.";
    pages($("citizenPages"), citizenOffset, reports.length, offset => {
      citizenOffset = offset;
      refreshCitizenReports();
    });
  } catch {
    if (account === active && version === citizenVersion) $("citizenReports").textContent = "Could not load your reports.";
  }
}

function renderMap(reports, teamLocations = lastTeamLocations) {
  if (!window.L) {
    $("rescueLeafletMap").textContent = "Map unavailable. Coordinates are shown in each report.";
    return;
  }
  if (!map) {
    map = L.map("rescueLeafletMap").setView([28.6139, 77.2090], 11);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);
    markers = L.layerGroup().addTo(map);
  }
  markers.clearLayers();
  for (const r of reports) {
    if (r.latitude != null && r.longitude != null) {
      const accText = r.accuracy_meters != null ? " (±" + Math.round(r.accuracy_meters) + " m)" : "";
      const popup = dom("div", "", "text-xs space-y-1");
      popup.append(
        dom("p", "SOS " + r.id, "font-bold"),
        dom("p", r.latitude.toFixed(5) + ", " + r.longitude.toFixed(5) + accText)
      );
      L.circleMarker([r.latitude, r.longitude], { color: "#dc2626", fillColor: "#dc2626", fillOpacity: 0.85, radius: 9 })
        .bindPopup(popup)
        .on("click", () => map.flyTo([r.latitude, r.longitude], 17, { animate: true, duration: 0.7 }))
        .addTo(markers);
    }
    if (r.team_latitude != null && r.team_longitude != null && r.latitude != null && r.longitude != null) {
      L.polyline([[r.team_latitude, r.team_longitude], [r.latitude, r.longitude]], {
        color: "#3b82f6", weight: 3, dashArray: "6, 6",
      }).addTo(markers);
    }
  }
  for (const t of teamLocations || []) {
    if (t.latitude != null && t.longitude != null) {
      L.circleMarker([t.latitude, t.longitude], {
        color: "#1d4ed8", fillColor: "#3b82f6", fillOpacity: 0.95, radius: 10, weight: 3,
      }).bindPopup(dom("span", "Rescue Team: " + t.team_name + " (" + t.unit_type + ") · " + t.status))
        .on("click", () => map.flyTo([t.latitude, t.longitude], 17, { animate: true, duration: 0.7 }))
        .addTo(markers);
    }
  }
  map.invalidateSize();
}

function queueAction(label, run, refresh = true) {
  return action(label, async button => {
    const active = account;
    button.disabled = true;
    try {
      const message = await run();
      if (account !== active) return;
      $("queueNotice").textContent = message;
      if (refresh) await refreshQueue();
    } catch (error) {
      if (account === active) $("queueNotice").textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
}

function toggleTeamsPanel() {
  const panel = $("rescueTeamsPanel");
  const hidden = panel.classList.toggle("hidden");
  $("toggleTeamsBtn").textContent = hidden ? "Show Teams" : "Hide Teams";
}

function renderTeams() {
  const list = $("rescueTeamsList");
  if (!list) return;
  if (rescueTeams.length === 0) {
    list.replaceChildren(dom("p", "No rescue teams created yet.", "text-xs text-slate-400"));
    return;
  }
  list.replaceChildren(...rescueTeams.map(team => {
    const row = dom("div", "", "p-3 rounded-lg bg-slate-800 border border-slate-700 space-y-2 text-xs");
    const header = dom("div", "", "flex flex-wrap items-center justify-between gap-2");
    header.append(dom("span", team.name + " (" + team.unit_type + ") · " + team.assignment_count + " assigned", "font-bold text-white"));
    const statusSel = dom("select", "", "input-box rounded px-2 py-1 text-xs");
    for (const st of ["AVAILABLE", "DEPLOYED", "OFF_DUTY"]) {
      const opt = dom("option", st);
      opt.value = st;
      opt.selected = team.status === st;
      statusSel.append(opt);
    }
    statusSel.addEventListener("change", async () => {
      try {
        await api("/rescue/teams/" + team.id, "PATCH", { status: statusSel.value });
        $("teamNotice").textContent = team.name + " status set to " + statusSel.value + ".";
        await refreshTeams();
      } catch (e) {
        $("teamNotice").textContent = e.message;
      }
    });
    header.append(statusSel);

    const membersLine = dom("p", "Members: " + (team.members.length ? team.members.map(m => "@" + m).join(", ") : "None") +
      (team.email ? " · Email: " + team.email : ""), "text-slate-300");
    const addBar = dom("div", "", "flex flex-wrap gap-2");
    const memberInput = dom("input", "", "input-box rounded px-2 py-1 text-xs");
    memberInput.placeholder = "Add responder username";
    const addBtn = dom("button", "Add member", "px-2.5 py-1 rounded bg-slate-700 text-white text-xs");
    addBtn.type = "button";
    addBtn.addEventListener("click", async () => {
      const u = memberInput.value.trim();
      if (!u) return;
      try {
        await api("/rescue/teams/" + team.id + "/members", "POST", { username: u });
        $("teamNotice").textContent = "Added @" + u + " to " + team.name + ".";
        await refreshTeams();
      } catch (e) {
        $("teamNotice").textContent = e.message;
      }
    });
    addBar.append(memberInput, addBtn);
    row.append(header, membersLine, addBar);
    return row;
  }));
}

async function refreshTeams() {
  if (account?.role !== "dispatcher") return;
  try {
    const [teams, responders] = await Promise.all([
      api("/rescue/teams"),
      api("/rescue/responders"),
    ]);
    rescueTeams = teams;
    rescueResponders = responders;
    renderTeams();
  } catch {
    $("teamNotice").textContent = "Could not load rescue teams.";
  }
}

async function handleSaveHqEmail(event) {
  event.preventDefault();
  const email = $("hqEmailInput").value.trim().toLowerCase();
  $("hqEmailNotice").textContent = "";
  try {
    const res = await api("/rescue/account/email", "PUT", { email });
    account.email = res.email;
    $("staffRole").textContent = account.role + " · @" + account.username + " (" + res.email + ")";
    $("hqEmailNotice").textContent = "Saved! You can now sign in with " + res.email;
  } catch (e) {
    $("hqEmailNotice").textContent = e.message;
  }
}

async function handleCreateTeam(event) {
  event.preventDefault();
  const name = $("newTeamName").value.trim();
  const unit_type = $("newTeamUnitType").value;
  const team_email = $("newTeamEmail").value.trim();
  const team_username = $("newTeamUsername").value.trim().toLowerCase();
  const team_password = $("newTeamPassword").value;
  $("teamNotice").textContent = "";
  try {
    const team = await api("/rescue/teams", "POST", {
      name,
      unit_type,
      team_email,
      team_username,
      team_password,
    });
    $("newTeamName").value = "";
    $("newTeamEmail").value = "";
    $("newTeamUsername").value = "";
    $("teamNotice").textContent = "Team '" + team.name + "' created. Login username: " + team_username;
    await refreshTeams();
    await refreshQueue();
  } catch (e) {
    $("teamNotice").textContent = e.message;
  } finally {
    $("newTeamPassword").value = "";
  }
}

async function requestTeamLiveLink() {
  $("responderLocationNotice").textContent = "";
  try {
    await api("/rescue/team/live-link", "POST");
    $("responderLocationNotice").textContent = "Location link sent to your team email. Open it on your phone to share your blue dot.";
  } catch (e) {
    $("responderLocationNotice").textContent = e.message;
  }
}

async function handleSaveTeamEmail(event) {
  event.preventDefault();
  const email = $("teamEmailInput").value.trim().toLowerCase();
  $("responderLocationNotice").textContent = "";
  try {
    const res = await api("/rescue/team/email", "PUT", { email });
    account.email = res.email;
    $("staffRole").textContent = account.role + " · @" + account.username + " (" + res.email + ")";
    $("responderLocationNotice").textContent = "Team login & location email updated to " + res.email;
  } catch (e) {
    $("responderLocationNotice").textContent = e.message;
  }
}

function prioritySelect(selected) {
  const sel = dom("select", "", "input-box rounded px-2 text-xs");
  sel.setAttribute("aria-label", "Rescue priority");
  for (const [rank, label] of Object.entries(PRIORITY_LABELS)) {
    const opt = dom("option", label);
    opt.value = rank;
    opt.selected = Number(rank) === Number(selected || 1);
    sel.append(opt);
  }
  return sel;
}

function renderQueueCard(row, dispatcher) {
  const report = dispatcher ? row : row.report;
  const assignment = dispatcher ? row.assignment : row;
  const card = reportCard(report, assignment);
  const controls = dom("div", "", "flex flex-wrap gap-2 mt-2");
  if (!dispatcher && assignment.status === "PENDING") {
    controls.append(queueAction("Confirm assignment", async () => {
      await api("/rescue/assignments/" + assignment.id + "/confirm", "POST");
      return "Assignment confirmed.";
    }));
  }
  if (dispatcher && !report.incident_id) {
    controls.append(queueAction("Open incident", async () => {
      await api("/rescue/incidents", "POST", { report_id: report.id });
      return "Incident opened.";
    }));
  }
  if (dispatcher && report.incident_id && !assignment) {
    const targetSel = dom("select", "", "input-box rounded px-2 text-xs");
    targetSel.setAttribute("aria-label", "Assign to team or responder");
    const placeholder = dom("option", "Select team or responder...");
    placeholder.value = "";
    targetSel.append(placeholder);
    for (const t of rescueTeams) {
      const opt = dom("option", "Team: " + t.name + " [" + t.status + "]");
      opt.value = "team:" + t.id;
      targetSel.append(opt);
    }
    for (const r of rescueResponders) {
      const opt = dom("option", "Responder: @" + r.username);
      opt.value = "responder:" + r.username;
      targetSel.append(opt);
    }
    const prioSel = prioritySelect(1);
    controls.append(targetSel, prioSel, queueAction("Assign", async () => {
      const val = targetSel.value;
      if (!val) throw new Error("Select a rescue team or responder.");
      const priority_rank = Number(prioSel.value);
      const body = val.startsWith("team:")
        ? { team_id: val.slice(5), priority_rank }
        : { responder_username: val.slice(10), priority_rank };
      await api("/rescue/incidents/" + report.incident_id + "/assignments", "POST", body);
      await refreshTeams();
      return "Assigned with priority " + PRIORITY_LABELS[priority_rank] + ".";
    }));
  }
  if (dispatcher && assignment) {
    const prioSel = prioritySelect(assignment.priority_rank);
    controls.append(prioSel, queueAction("Update priority", async () => {
      const priority_rank = Number(prioSel.value);
      await api("/rescue/assignments/" + assignment.id + "/priority", "PATCH", { priority_rank });
      return "Priority updated to " + PRIORITY_LABELS[priority_rank] + ".";
    }));
  }
  if (dispatcher && report.insight && report.insight.status !== "PENDING") {
    controls.append(queueAction("Re-run AI check", async () => {
      await api("/rescue/reports/" + report.id + "/analyse", "POST");
      return "AI check started. Results appear in about a minute.";
    }));
  }
  if (dispatcher && report.phone) {
    controls.append(queueAction("Request location by SMS", async () => {
      const result = await api("/locate/request", "POST", { report_id: report.id });
      return result.status === "accepted_by_gateway" ? "Gateway accepted the request. Awaiting consent."
        : "SMS delivery could not be confirmed.";
    }));
    const requestId = report.location_request_id;
    if (requestId) controls.append(queueAction("Check location request", async () => {
      const result = await api("/locate/status/" + requestId);
      if (result.status === "LOCATED") return "Location shared by consent: " + result.latitude + ", " + result.longitude;
      return result.status === "EXPIRED" ? "Location request expired." : "Awaiting location consent.";
    }, false));
  }
  card.append(controls);
  return card;
}

async function refreshQueue() {
  const active = account;
  if (!active || active.role === "citizen") return;
  const version = ++queueVersion;
  const dispatcher = active.role === "dispatcher";
  try {
    const path = dispatcher ? "/rescue/reports" : "/rescue/assignments";
    const [rows, teamLocs] = await Promise.all([
      api(path + "?offset=" + queueOffset),
      api("/rescue/teams/locations").catch(() => []),
    ]);
    if (account !== active || version !== queueVersion) return;
    lastTeamLocations = teamLocs;
    $("workQueue").replaceChildren(...rows.map(row => renderQueueCard(row, dispatcher)));
    if (rows.length === 0) $("workQueue").textContent = "No items on this page.";
    // While an AI check is running, refresh on our own so its result appears.
    clearTimeout(insightTimer);
    const pending = rows.some(row => (dispatcher ? row : row.report).insight?.status === "PENDING");
    if (pending) insightTimer = setTimeout(() => { if (account === active) refreshQueue(); }, 15000);
    const mapReports = dispatcher ? rows : rows.map(row => ({
      ...row.report,
      team_latitude: row.team_latitude,
      team_longitude: row.team_longitude,
    }));
    renderMap(mapReports, teamLocs);
    pages($("queuePages"), queueOffset, rows.length, offset => {
      queueOffset = offset;
      refreshQueue();
    });
  } catch {
    if (account !== active || version !== queueVersion) return;
    $("workQueue").textContent = "The queue could not be loaded.";
    $("queuePages").replaceChildren();
    renderMap([], []);
  }
}

function resetLive() {
  clearInterval(liveTimer);
  liveTimer = null;
  liveVersion++;
  for (const layers of Object.values(liveLayers)) {
    for (const marker of layers.values()) marker.remove();
    layers.clear();
  }
  for (const id of ["liveStatus", "liveNotice", "rescueLiveStatus", "rescueLiveList"]) $(id).textContent = "";
  $("citizenLiveMap").classList.add("hidden");
  $("liveStopButton").classList.add("hidden");
}

function startLive() {
  refreshLive();
  liveTimer = setInterval(refreshLive, livePollMs);
}

function liveText(row) {
  if (row.status === "OFF") return "Not sharing.";
  if (row.status === "WAITING") return "Link opened. Waiting for the phone's location.";
  const age = row.age_seconds < 60 ? row.age_seconds + " s ago" : Math.floor(row.age_seconds / 60) + " min ago";
  const accuracy = row.accuracy_meters == null ? "" : " ±" + Math.round(row.accuracy_meters) + " m";
  const state = row.status === "LIVE" ? "Live" : "Last known, phone is not sending";
  return state + " · " + row.latitude.toFixed(6) + ", " + row.longitude.toFixed(6) + accuracy + " · " + age;
}

function drawLive(target, layers, rows) {
  const located = rows.filter(row => row.latitude != null);
  for (const [id, marker] of layers) {
    if (located.some(row => row.id === id)) continue;
    marker.remove();
    layers.delete(id);
  }
  for (const row of located) {
    const point = [row.latitude, row.longitude];
    let marker = layers.get(row.id);
    if (!marker) {
      marker = L.circleMarker(point, { radius: 9 }).bindPopup("").addTo(target);
      layers.set(row.id, marker);
      if (layers.size === 1) target.setView(point, 16);
    } else if (!marker.getLatLng().equals(point)) {
      marker.setLatLng(point);
      if (target === citizenMap) target.panTo(point);
    }
    marker.setStyle({ color: row.status === "LIVE" ? "#2563eb" : "#f59e0b" });
    marker.setPopupContent(dom("span", (row.email ? row.email + " · " : "") + liveText(row)));
  }
}

function showCitizenLive(row) {
  $("liveStatus").textContent = liveText(row);
  $("liveStopButton").classList.toggle("hidden", row.status === "OFF");
  const located = row.latitude != null;
  $("citizenLiveMap").classList.toggle("hidden", !located);
  if (!window.L) {
    if (located) $("citizenLiveMap").textContent = "Map unavailable. Coordinates are shown above.";
    return;
  }
  if (located) {
    if (!citizenMap) {
      citizenMap = L.map("citizenLiveMap").setView([row.latitude, row.longitude], 16);
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
        maxZoom: 19,
      }).addTo(citizenMap);
    }
    citizenMap.invalidateSize();
  }
  if (citizenMap) drawLive(citizenMap, liveLayers.citizen, [{ ...row, id: "self" }]);
}

function showRescueLive(rows) {
  $("rescueLiveStatus").textContent = rows.length
    ? "People sharing live location: " + rows.length : "Nobody is sharing live location.";
  $("rescueLiveList").replaceChildren(...rows.map(row =>
    dom("p", row.email + " · " + liveText(row), "text-sm break-words")));
  if (map) drawLive(map, liveLayers.rescue, rows);
}

async function refreshLive() {
  const active = account;
  if (!active) return;
  const version = ++liveVersion;
  const citizen = active.role === "citizen";
  const responder = active.role === "responder";
  if (responder) {
    try {
      const teamLocs = await api("/rescue/teams/locations");
      if (account !== active || version !== liveVersion) return;
      lastTeamLocations = teamLocs;
      const mine = teamLocs[0];
      if (!mine) {
        $("responderLocationStatus").textContent = "Not assigned to a rescue team yet.";
      } else if (mine.status === "OFF") {
        $("responderLocationStatus").textContent = mine.location_link_sent
          ? "Location link sent to your team email. Open it to share your blue dot."
          : "Location not shared yet. Click below to email a location link.";
      } else {
        $("responderLocationStatus").textContent = mine.team_name + ": " + liveText(mine);
      }
      if (liveTimer) refreshQueue();
    } catch {
      if (account === active && version === liveVersion) {
        $("responderLocationStatus").textContent = "Could not refresh team location.";
      }
    }
    return;
  }
  try {
    const [data, teamLocs] = await Promise.all([
      api(citizen ? "/citizen/live" : "/rescue/live"),
      citizen ? Promise.resolve([]) : api("/rescue/teams/locations").catch(() => []),
    ]);
    if (account !== active || version !== liveVersion) return;
    if (citizen) {
      showCitizenLive(data);
    } else {
      lastTeamLocations = teamLocs;
      showRescueLive(data);
    }
  } catch (error) {
    if (account !== active || version !== liveVersion) return;
    if (error.status === 401 || error.status === 403) {
      resetLive();
    } else {
      // Do not leave an old position labelled as live.
      for (const marker of liveLayers[citizen ? "citizen" : "rescue"].values()) marker.setStyle({ color: "#f59e0b" });
      $("rescueLiveList").textContent = "";
    }
    $(citizen ? "liveStatus" : "rescueLiveStatus").textContent =
      error.status === 403 ? error.message
        : error.status === 401 ? "Session ended. Sign in again."
          : "Live location cannot be refreshed. Any position shown may be out of date.";
  }
}

async function requestLiveLink() {
  const active = account;
  const button = $("liveLinkButton");
  button.disabled = true;
  try {
    await api("/citizen/live-link", "POST");
    if (account === active) $("liveNotice").textContent = "Link sent. Open it on your phone within 30 minutes.";
  } catch (error) {
    if (account === active) $("liveNotice").textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

async function stopLiveShare() {
  const active = account;
  try {
    await api("/citizen/live", "DELETE");
    if (account !== active) return;
    $("liveNotice").textContent = "Sharing stopped.";
    refreshLive();
  } catch (error) {
    if (account === active) $("liveNotice").textContent = "Stop could not be confirmed. " + error.message;
  }
}

const googleMessages = {
  cancelled: "Google sign-in was cancelled.",
  failed: "Google sign-in could not be completed. Try again or use email.",
  disabled: "Google sign-in is not set up on this server.",
  staff: "This email belongs to a rescue account. Use Rescue Dept sign-in with your password.",
};

function showGoogleResult() {
  const result = new URLSearchParams(location.hash.slice(1)).get("google");
  if (!result) return;
  history.replaceState(null, "", location.pathname);
  if (!googleMessages[result]) return;
  openLoginModal();
  $("loginError").textContent = googleMessages[result];
  $("loginError").classList.remove("hidden");
}

// Offline support. When a new version of the app is installed, switch to it
// at once instead of keeping the old cached copy until every tab is closed.
function registerServiceWorker() {
  if (!("serviceWorker" in navigator)) return;
  const hadController = Boolean(navigator.serviceWorker.controller);
  let reloaded = false;
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (!hadController || reloaded) return;  // first install: the page is already current
    reloaded = true;
    location.reload();
  });
  navigator.serviceWorker.register("/sw.js", { updateViaCache: "none" })
    .then(registration => registration.update())
    .catch(() => {});
}

window.addEventListener("DOMContentLoaded", async () => {
  for (const key of ["disasterops_session_role", "disasterops_active_citizen",
                     "disasterops_map_markers_v2", "disasterops_last_fix"]) localStorage.removeItem(key);
  if (location.hash === "#register") {
    history.replaceState(null, "", "/signup");
  }
  if (ROUTE_PAGES[location.pathname] === "modal-register") selectSignupType("choose");
  showPage(ROUTE_PAGES[location.pathname] || null);
  registerServiceWorker();
  showGoogleResult();
  api("/config").then(data => {
    for (const node of document.querySelectorAll("[data-google-button]")) {
      node.classList.toggle("hidden", !data.google_sign_in);
    }
    if (data.gateway_number) localStorage.setItem(gatewayStorageKey, data.gateway_number);
    else localStorage.removeItem(gatewayStorageKey);
  }).catch(() => {});
  const versionAtLoad = account;
  try {
    const session = await api("/auth/me");
    if (account === versionAtLoad) setSession(session);
  } catch {
    // The public shell and SMS composer can still be used offline.
  }
});
