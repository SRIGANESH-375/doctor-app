// ── Login Page Logic ──────────────────────────────────────────────────────────

const form    = document.getElementById("login-form");
const errDiv  = document.getElementById("login-error");
const loginBtn= document.getElementById("login-btn");

// Redirect if already logged in
if (localStorage.getItem("token")) {
  window.location.href = "/dashboard";
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  errDiv.classList.add("hidden");
  errDiv.textContent = "";

  const doctor_id = document.getElementById("doctor_id").value.trim();
  const pin       = document.getElementById("pin").value.trim();

  if (!doctor_id || !pin) {
    showError("Please enter your Doctor ID and PIN.");
    return;
  }

  loginBtn.textContent = "Signing in…";
  loginBtn.disabled    = true;

  try {
    const res  = await fetch("/api/auth/login", {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ doctor_id, pin }),
    });
    const data = await res.json();

    if (!res.ok) {
      showError(data.error || "Login failed. Check your credentials.");
      return;
    }

    // Persist auth data
    localStorage.setItem("token",       data.token);
    localStorage.setItem("doctor_name", data.doctor_name);
    localStorage.setItem("doctor_id",   data.doctor_id);

    window.location.href = "/dashboard";

  } catch (err) {
    showError("Network error. Is the server running?");
  } finally {
    loginBtn.textContent = "Sign In";
    loginBtn.disabled    = false;
  }
});

function showError(msg) {
  errDiv.textContent = msg;
  errDiv.classList.remove("hidden");
}
