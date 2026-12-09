const API_BASE = window.location.port === "5500" ? "http://127.0.0.1:5000" : "";
const API = { login: `${API_BASE}/api/auth/login` };

const $ = (id) => document.getElementById(id);

async function fetchJson(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { }
  if (!res.ok) throw new Error(data?.error || `HTTP ${res.status}`);
  return data;
}

$("btnLogin").addEventListener("click", async () => {
  $("msg").textContent = "";

  const username = $("username").value.trim();
  const password = $("password").value;

  try {
    const resp = await fetchJson(API.login, {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });

    // Après login OK
    if (resp.token) localStorage.setItem("auth_token", resp.token);
    localStorage.setItem("auth_user", JSON.stringify(resp.user));
    localStorage.setItem("user_id", resp.user.id_utilisateur ?? resp.user.id_user ?? "");
    localStorage.setItem("user_master_id", resp.user.id_user ?? "");
    localStorage.setItem("user_name", resp.user.nom ?? resp.user.name ?? "");
    localStorage.setItem("user_role", resp.user.role ?? "");

    if (resp.pharmacy) {
      localStorage.setItem("active_pharmacy_id", String(resp.pharmacy.id_pharmacy ?? ""));
      localStorage.setItem("pharmacy_name", resp.pharmacy.nom ?? "");
      localStorage.setItem("pharmacy_code", resp.pharmacy.code ?? "");
    } else {
      localStorage.removeItem("active_pharmacy_id");
      localStorage.removeItem("pharmacy_name");
      localStorage.removeItem("pharmacy_code");
    }

    // Redirection selon statut mot de passe et rôle
    if (resp.user?.must_change_password) {
      window.location.href = "/change_password.html";
      return;
    }
    const role = (resp.user?.role || "").trim();
    if (role === "SuperAdmin") {
      window.location.href = "/superadmin.html";
    } else if (role === "Admin") {
      window.location.href = "/dashboard.html";
    } else {
      window.location.href = "/index.html";
    }
  } catch (e) {

    let message = "";

    if (e.message === "Failed to fetch") {
      message = "Impossible de joindre le serveur.";
    }

    else if (e.message.includes("Identifiants")) {
      message = "Identifiants incorrects.";
    }

    else if (e.message.includes("username et password requis")) {
      message = "Nom d'utilisateur et mot de passe requis.";
    }

    else {
      message = "Erreur inattendue."+` (${e.message})`;
    }

    $("msg").textContent = message;

    // $("msg").textContent = `Erreur: ${e.message}`;
  }
});

// Enter = login
document.addEventListener("keydown", (e) => {
  if (e.key === "Enter") $("btnLogin").click();
});
