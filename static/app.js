// static/app.js (limpio y funcional)
// Guarda este archivo en: static/app.js
const API_URL = "http://127.0.0.1:5000";

/* ----------------- Utilidades ----------------- */
function showMessage(text, color = "#28a745") {
  const el = document.getElementById("message");
  if (!el) return;
  el.style.display = "block";
  el.style.background = color;
  el.style.color = "#fff";
  el.innerText = text;
  setTimeout(() => (el.style.display = "none"), 3500);
}

function logout() {
  localStorage.removeItem("token");
  localStorage.removeItem("user");
  window.location.href = "/";
}

/* ----------------- Autenticación ----------------- */
async function login() {
  const email = document.getElementById("loginEmail").value;
  const password = document.getElementById("loginPassword").value;
  if (!email || !password) { showMessage("Introduce correo y contraseña", "#dc3545"); return; }

  try {
    const res = await fetch(`${API_URL}/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password })
    });
    const data = await res.json();

    if (!res.ok) {
      showMessage(data.msg || "Error al iniciar sesión", "#dc3545");
      return;
    }

    // Guardar token y usuario (incluye role)
    localStorage.setItem("token", data.access_token);
    if (data.user) localStorage.setItem("user", JSON.stringify(data.user));

    // Redirigir según role
    if (data.user && data.user.role === "admin") {
      window.location.href = "/admin";
    } else {
      window.location.href = "/dashboard";
    }
  } catch (err) {
    console.error(err);
    showMessage("Error de conexión", "#dc3545");
  }
}

async function registerUser() {
  const name = document.getElementById("reg-name").value;
  const email = document.getElementById("reg-email").value;
  const pass = document.getElementById("reg-pass").value;
  if (!name || !email || !pass) { showMessage("Completa todos los campos", "#dc3545"); return; }

  try {
    const res = await fetch(`${API_URL}/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, email, password: pass })
    });
    const data = await res.json();
    if (res.ok) showMessage(data.msg || "Registrado");
    else showMessage(data.msg || "Error al registrar", "#dc3545");
  } catch (err) {
    console.error(err);
    showMessage("Error de conexión", "#dc3545");
  }
}

/* ----------------- Usuario (UI) ----------------- */
function setUserInfo(user) {
  if (!user) return;
  const el = document.getElementById("userInfo");
  if (el) el.innerText = user.name || user.email || "Usuario";
  loadReservationsCount();
}

/* ----------------- Flights (cards) ----------------- */
async function loadFlights() {
  try {
    const res = await fetch(`${API_URL}/flights`);
    const data = await res.json();
    const container = document.getElementById("flights-list");
    const statV = document.getElementById("stat-vuelos");
    if (!container) return;

    container.innerHTML = "";
    statV && (statV.innerText = data.length || 0);

    data.forEach((f) => {
      const div = document.createElement("div");
      div.className = "flight-card";
      div.innerHTML = `
        <div>
          <div class="flight-head">
            <div class="flight-route">${escapeHtml(f.origin)} → ${escapeHtml(f.destination)}</div>
            <div class="flight-seats">${f.available_seats} libres</div>
          </div>
          <div class="flight-meta">Vuelo: ${escapeHtml(f.flight_number)} · Aerolínea: ${escapeHtml(f.airline)}</div>
          <div class="flight-meta">Salida: ${new Date(f.departure_time).toLocaleString()}</div>
        </div>
        <div style="margin-top:12px; display:flex; gap:8px;">
          <button class="btn" onclick="promptReserve(${f.id})">Reservar</button>
          <button class="btn small" onclick="viewFlight(${f.id})">Detalles</button>
        </div>
      `;
      container.appendChild(div);
    });
  } catch (err) {
    console.error(err);
    showMessage("No se pudieron cargar vuelos", "#dc3545");
  }
}

/* small helper to avoid XSS in injected HTML */
function escapeHtml(str) {
  if (!str && str !== 0) return "";
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

/* ----------------- Reservas ----------------- */
async function loadReservations() {
  const token = localStorage.getItem("token");
  if (!token) { showMessage("Inicia sesión", "#ffc107"); return; }

  try {
    const res = await fetch(`${API_URL}/my_reservations`, {
      headers: { Authorization: "Bearer " + token }
    });
    const data = await res.json();
    const tbody = document.querySelector("#reservations-table tbody");
    if (!tbody) return;
    tbody.innerHTML = "";

    data.forEach((r) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${escapeHtml(r.pnr)}</td>
        <td>${escapeHtml(r.flight_number)}</td>
        <td>${escapeHtml(r.seat || "—")}</td>
        <td>${escapeHtml(r.status)}</td>
        <td>
          <button class="btn small" onclick="doCheckin('${r.pnr}')">Check-in</button>
          <button class="btn small" onclick="cancelReservation(${r.id})">Cancelar</button>
        </td>
      `;
      tbody.appendChild(tr);
    });

    document.getElementById("stat-reservas") && (document.getElementById("stat-reservas").innerText = data.length || 0);
    document.getElementById("resCount") && (document.getElementById("resCount").innerText = data.length || 0);
  } catch (err) {
    console.error(err);
    showMessage("Error al cargar reservas", "#dc3545");
  }
}

async function loadReservationsCount() {
  const token = localStorage.getItem("token");
  if (!token) return;
  try {
    const res = await fetch(`${API_URL}/my_reservations`, { headers: { Authorization: "Bearer " + token }});
    if (!res.ok) return;
    const data = await res.json();
    document.getElementById("resCount") && (document.getElementById("resCount").innerText = data.length || 0);
    document.getElementById("stat-reservas") && (document.getElementById("stat-reservas").innerText = data.length || 0);
  } catch (err) { console.error(err); }
}

/* ----------------- Crear Reserva ----------------- */
function promptReserve(flightId) {
  if (!localStorage.getItem("token")) { showMessage("Inicia sesión", "#ffc107"); return; }
  const seat = prompt("Ingresa el asiento (ej: 12A) — opcional:");
  reserve(flightId, seat);
}

async function reserve(flightId, seat) {
  const token = localStorage.getItem("token");
  try {
    const res = await fetch(`${API_URL}/reservations`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
      body: JSON.stringify({ flight_id: flightId, seat })
    });
    const data = await res.json();
    if (res.ok) {
      showMessage("Reserva creada: " + (data.pnr || ""));
      loadReservations();
    } else showMessage(data.msg || "Error al reservar", "#dc3545");
  } catch (err) {
    console.error(err);
    showMessage("Error al reservar", "#dc3545");
  }
}

/* ----------------- Cancelar reserva ----------------- */
async function cancelReservation(resId) {
  if (!confirm("Confirmar cancelación")) return;
  const token = localStorage.getItem("token");
  try {
    const res = await fetch(`${API_URL}/reservations/${resId}`, {
      method: "DELETE",
      headers: { Authorization: "Bearer " + token }
    });
    const data = await res.json();
    if (res.ok) {
      showMessage("Reserva cancelada");
      loadReservations();
    } else showMessage(data.msg || "Error", "#dc3545");
  } catch (err) {
    console.error(err);
    showMessage("Error", "#dc3545");
  }
}

/* ----------------- Check-in ----------------- */
async function doCheckin(pnr) {
  const token = localStorage.getItem("token");
  if (!token) { showMessage("Inicia sesión", "#ffc107"); return; }
  const seat = prompt("Asiento para check-in (opcional):");
  try {
    const res = await fetch(`${API_URL}/checkin`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
      body: JSON.stringify({ pnr, seat })
    });
    const data = await res.json();
    if (!res.ok) { showMessage(data.msg || "Error", "#dc3545"); return; }

    // Boarding pass
    const bp = document.getElementById("boarding-pass");
    const bc = document.getElementById("boarding-card");
    if (bc && bp) {
      bc.innerHTML = `
        <div style="flex:1">
          <div><strong>PASAJERO:</strong> ${escapeHtml(data.name)}</div>
          <div><strong>Vuelo:</strong> ${escapeHtml(data.flight_number)}</div>
          <div><strong>PNR:</strong> ${escapeHtml(data.pnr)}</div>
          <div><strong>Asiento:</strong> ${escapeHtml(data.seat || "—")}</div>
          <div><strong>Salida:</strong> ${new Date(data.departure).toLocaleString()}</div>
        </div>
        <div><img src="data:image/png;base64,${data.qr_png_base64}" alt="QR" /></div>
      `;
      bp.style.display = "block";
    }
    showMessage("Check-in realizado");
    loadReservations();
  } catch (err) {
    console.error(err);
    showMessage("Error en check-in", "#dc3545");
  }
}

/* ----------------- Admin functions ----------------- */
async function loadAdmin() {
  try {
    const res = await fetch(`${API_URL}/admin/flights`);
    const data = await res.json();
    const tb = document.querySelector("#admin-table tbody");
    if (!tb) return;
    tb.innerHTML = "";
    data.forEach(f => {
      tb.innerHTML += `
        <tr>
          <td>${f.id}</td>
          <td>${escapeHtml(f.origin)}</td>
          <td>${escapeHtml(f.destination)}</td>
          <td>${new Date(f.departure).toLocaleString()}</td>
          <td>${f.occupied}</td>
          <td>${f.available}</td>
        </tr>
      `;
    });
  } catch (err) { console.error(err); showMessage("Error cargando admin", "#dc3545"); }
}

async function createFlight() {
  const token = localStorage.getItem("token");
  const data = {
    airline_name: document.getElementById("airline_name").value,
    flight_number: document.getElementById("flight_number").value,
    origin: document.getElementById("origin").value,
    destination: document.getElementById("destination").value,
    departure: document.getElementById("departure").value,
    arrival: document.getElementById("arrival").value,
    gate: document.getElementById("gate").value,
    capacity: document.getElementById("capacity").value
  };
  try {
    const res = await fetch(`${API_URL}/admin/flights`, {
      method: "POST",
      headers: { "Content-Type":"application/json", Authorization: "Bearer " + token },
      body: JSON.stringify(data)
    });
    const out = await res.json();
    showMessage(out.msg || "OK");
  } catch (err) { console.error(err); showMessage("Error crear vuelo", "#dc3545"); }
}

/* ----------------- Helpers UI ----------------- */
function viewFlight(id) { alert("Ver detalles del vuelo ID: " + id); }
function promptReserve(flightId) { const seat = prompt("Asiento"); reserve(flightId, seat); }

/* ----------------- Init ----------------- */
document.addEventListener("DOMContentLoaded", () => {
  // if login saved user, set info
  const userJSON = localStorage.getItem("user");
  if (userJSON) {
    try {
      setUserInfo(JSON.parse(userJSON));
    } catch(e) { console.error(e); }
  }
  loadFlights();
  loadReservationsCount();
});
