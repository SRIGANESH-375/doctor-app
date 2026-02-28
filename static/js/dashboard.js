// ── Dashboard Logic ───────────────────────────────────────────────────────────

// Auth guard
const token       = localStorage.getItem("token");
const doctorName  = localStorage.getItem("doctor_name") || "Doctor";
if (!token) { window.location.href = "/login"; }

// DOM refs
const tbody          = document.getElementById("appt-tbody");
const todayLabel     = document.getElementById("today-label");
const todayDate      = document.getElementById("today-date");
const greeting       = document.getElementById("doctor-greeting");
const logoutBtn      = document.getElementById("logout-btn");
const searchInput    = document.getElementById("search-input");
const searchBtn      = document.getElementById("search-btn");
const refreshBtn     = document.getElementById("refresh-btn");
const blockSlotBtn   = document.getElementById("block-slot-btn");

// Modals
const rescheduleModal   = document.getElementById("reschedule-modal");
const reschedulePatient = document.getElementById("reschedule-patient");
const newStartInput     = document.getElementById("new-start");
const newEndInput       = document.getElementById("new-end");
const rescheduleErr     = document.getElementById("reschedule-error");
const cancelModalBtn    = document.getElementById("cancel-modal-btn");
const confirmReschedBtn = document.getElementById("confirm-reschedule-btn");

const blockModal        = document.getElementById("block-modal");
const blockStart        = document.getElementById("block-start");
const blockEnd          = document.getElementById("block-end");
const blockReason       = document.getElementById("block-reason");
const blockErr          = document.getElementById("block-error");
const closeBlockModal   = document.getElementById("close-block-modal-btn");
const confirmBlockBtn   = document.getElementById("confirm-block-btn");

const toast             = document.getElementById("toast");

let activeRescheduleId  = null;

// ── Init ──────────────────────────────────────────────────────────────────────
greeting.textContent = `Hello, ${doctorName}`;

const now = new Date();
todayDate.textContent = now.toLocaleDateString("en-IN", { weekday:"long", year:"numeric", month:"long", day:"numeric" });

loadTodayAppointments();

// ── API Helpers ───────────────────────────────────────────────────────────────
function authHeaders() {
  return { "Content-Type": "application/json", "Authorization": `Bearer ${token}` };
}

async function apiFetch(url, options = {}) {
  const res  = await fetch(url, { headers: authHeaders(), ...options });
  const data = await res.json();
  if (res.status === 401) { logout(); return null; }
  return { ok: res.ok, status: res.status, data };
}

// ── Load Today ────────────────────────────────────────────────────────────────
async function loadTodayAppointments() {
  tbody.innerHTML = `<tr><td colspan="7" class="loading-row">Loading…</td></tr>`;
  todayLabel.textContent = "Today's Appointments";

  const result = await apiFetch("/api/appointments/today");
  if (!result) return;

  if (!result.ok) {
    tbody.innerHTML = `<tr><td colspan="7" class="loading-row">Error loading appointments.</td></tr>`;
    return;
  }

  renderTable(result.data.appointments);
}

// ── Search ────────────────────────────────────────────────────────────────────
async function searchAppointments() {
  const q = searchInput.value.trim();
  if (!q) { loadTodayAppointments(); return; }

  tbody.innerHTML = `<tr><td colspan="7" class="loading-row">Searching…</td></tr>`;
  todayLabel.textContent = `Search results for "${q}"`;

  const result = await apiFetch(`/api/appointments/search?patient_name=${encodeURIComponent(q)}`);
  if (!result) return;

  renderTable(result.data.results || []);
}

// ── Render Table ──────────────────────────────────────────────────────────────
function renderTable(appts) {
  if (!appts.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="loading-row">No appointments found.</td></tr>`;
    return;
  }

  tbody.innerHTML = appts.map(a => {
    const start     = fmtTime(a.start_time);
    const end       = fmtTime(a.end_time);
    const isActive  = !["CANCELLED","NO_SHOW","BLOCKED"].includes(a.status);
    const isBlocked = a.status === "BLOCKED";

    const actions = isBlocked
      ? `<span class="badge badge-BLOCKED">Blocked</span>`
      : `
        <div class="action-group">
          ${isActive ? `<button class="btn btn-sm btn-danger"    onclick="cancelAppt(${a.id}, '${esc(a.patient_name)}')">Cancel</button>` : ""}
          ${isActive ? `<button class="btn btn-sm btn-secondary" onclick="openReschedule(${a.id}, '${esc(a.patient_name)}')">Reschedule</button>` : ""}
          ${isActive ? `<button class="btn btn-sm btn-warning"   onclick="noShow(${a.id}, '${esc(a.patient_name)}')">No-Show</button>` : ""}
        </div>`;

    return `
      <tr>
        <td>${a.id}</td>
        <td><strong>${esc(a.patient_name)}</strong><br><small style="color:var(--muted)">${a.patient_id}</small></td>
        <td>${start} – ${end}</td>
        <td><span style="font-size:.8rem">${a.visit_type}</span></td>
        <td><span class="badge badge-${a.status}">${a.status}</span></td>
        <td style="max-width:180px;word-break:break-word;font-size:.82rem;color:var(--muted)">${esc(a.notes || "—")}</td>
        <td>${actions}</td>
      </tr>`;
  }).join("");
}

// ── Cancel ────────────────────────────────────────────────────────────────────
async function cancelAppt(id, name) {
  if (!confirm(`Cancel appointment for ${name}?`)) return;

  const result = await apiFetch("/api/appointments/cancel", {
    method: "POST",
    body: JSON.stringify({ appointment_id: id, reason: "Cancelled by doctor" }),
  });
  if (!result) return;

  if (result.ok) {
    showToast(`✅ ${name}'s appointment cancelled.`, "success");
    loadTodayAppointments();
  } else {
    showToast(`❌ ${result.data.error}`, "error");
  }
}

// ── No-Show ───────────────────────────────────────────────────────────────────
async function noShow(id, name) {
  if (!confirm(`Mark ${name} as no-show?`)) return;

  const result = await apiFetch("/api/appointments/no_show", {
    method: "POST",
    body: JSON.stringify({ appointment_id: id }),
  });
  if (!result) return;

  if (result.ok) {
    showToast(`⚠️ ${name} marked as no-show.`, "success");
    loadTodayAppointments();
  } else {
    showToast(`❌ ${result.data.error}`, "error");
  }
}

// ── Reschedule Modal ──────────────────────────────────────────────────────────
function openReschedule(id, name) {
  activeRescheduleId = id;
  reschedulePatient.textContent = `Rescheduling: ${name}`;
  newStartInput.value = "";
  newEndInput.value   = "";
  rescheduleErr.classList.add("hidden");
  rescheduleModal.classList.remove("hidden");
}

cancelModalBtn.addEventListener("click", () => rescheduleModal.classList.add("hidden"));

confirmReschedBtn.addEventListener("click", async () => {
  const ns = newStartInput.value;
  const ne = newEndInput.value;

  if (!ns || !ne) {
    rescheduleErr.textContent = "Both times are required.";
    rescheduleErr.classList.remove("hidden");
    return;
  }

  const result = await apiFetch("/api/appointments/reschedule", {
    method: "POST",
    body: JSON.stringify({
      appointment_id: activeRescheduleId,
      new_start_time: new Date(ns).toISOString(),
      new_end_time:   new Date(ne).toISOString(),
    }),
  });
  if (!result) return;

  if (result.ok) {
    rescheduleModal.classList.add("hidden");
    showToast(`✅ Appointment rescheduled.`, "success");
    loadTodayAppointments();
  } else {
    rescheduleErr.textContent = result.data.error;
    rescheduleErr.classList.remove("hidden");
  }
});

// ── Block Slot Modal ──────────────────────────────────────────────────────────
blockSlotBtn.addEventListener("click", () => {
  blockStart.value = blockEnd.value = blockReason.value = "";
  blockErr.classList.add("hidden");
  blockModal.classList.remove("hidden");
});
closeBlockModal.addEventListener("click", () => blockModal.classList.add("hidden"));

confirmBlockBtn.addEventListener("click", async () => {
  const s = blockStart.value;
  const e = blockEnd.value;
  const r = blockReason.value.trim() || "Blocked by doctor";

  if (!s || !e) {
    blockErr.textContent = "Start and end time are required.";
    blockErr.classList.remove("hidden");
    return;
  }

  const result = await apiFetch("/api/slots/block", {
    method: "POST",
    body: JSON.stringify({
      start_time: new Date(s).toISOString(),
      end_time:   new Date(e).toISOString(),
      reason:     r,
    }),
  });
  if (!result) return;

  if (result.ok) {
    blockModal.classList.add("hidden");
    showToast(`🔒 Slot blocked.`, "success");
    loadTodayAppointments();
  } else {
    blockErr.textContent = result.data.error;
    blockErr.classList.remove("hidden");
  }
});

// ── Event Listeners ───────────────────────────────────────────────────────────
searchBtn.addEventListener("click",  searchAppointments);
refreshBtn.addEventListener("click", loadTodayAppointments);
logoutBtn.addEventListener("click",  logout);

searchInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") searchAppointments();
});

function logout() {
  localStorage.clear();
  window.location.href = "/login";
}

// ── Utilities ─────────────────────────────────────────────────────────────────
function fmtTime(iso) {
  try {
    return new Date(iso).toLocaleTimeString("en-IN", { hour:"2-digit", minute:"2-digit" });
  } catch { return iso; }
}

function esc(str) {
  if (!str) return "";
  return str.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}

let toastTimer;
function showToast(msg, type = "") {
  toast.textContent = msg;
  toast.className   = `toast ${type === "success" ? "toast-success" : type === "error" ? "toast-error" : ""}`;
  toast.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.add("hidden"), 3500);
}

// Expose action functions globally (called from inline onclick handlers)
window.cancelAppt     = cancelAppt;
window.openReschedule = openReschedule;
window.noShow         = noShow;
