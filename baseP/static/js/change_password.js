const API_BASE = window.location.port === "5500" ? "http://127.0.0.1:5000" : "";
const $ = (id) => document.getElementById(id);

$("btnLogout").addEventListener("click", async () => {
  try { await fetch(`${API_BASE}/api/auth/logout`, { method: "POST" }); } catch {}
  localStorage.clear();
  window.location.href = "/login.html";
});

$("btnChangePwd").addEventListener("click", async () => {
  const current_password = $("currentPwd").value;
  const new_password = $("newPwd").value.trim();
  const confirm_password = $("confirmPwd").value.trim();

  $("pwdMsg").textContent = "";
  if (!current_password || !new_password) {
    $("pwdMsg").textContent = "Tous les champs sont requis.";
    return;
  }
  if (new_password.length < 8) {
    $("pwdMsg").textContent = "Le nouveau mot de passe doit contenir au moins 8 caractères.";
    return;
  }
  if (new_password !== confirm_password) {
    $("pwdMsg").textContent = "La confirmation ne correspond pas.";
    return;
  }

  try {
    $("pwdMsg").textContent = "Mise à jour...";
    const res = await fetch(`${API_BASE}/api/auth/change-password`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ current_password, new_password }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.success) {
      throw new Error(data.error || `HTTP ${res.status}`);
    }

    const role = localStorage.getItem("user_role") || "";
    if (role === "SuperAdmin") window.location.href = "/superadmin.html";
    else if (role === "Admin") window.location.href = "/dashboard.html";
    else window.location.href = "/index.html";
  } catch (e) {
    $("pwdMsg").textContent = `Erreur : ${e.message}`;
  }
});
