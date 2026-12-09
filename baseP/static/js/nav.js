(function () {
  const esc = window.escHtml || ((s) => String(s ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;"));
  const API_BASE = window.location.port === "5500" ? "http://127.0.0.1:5000" : "";
  const aliasMap = {
    pos: "index.html",
    vente: "index.html",
    dashboard: "dashboard.html",
    produits: "products_admin.html",
    fournisseurs: "suppliers_admin.html",
    reporting: "reporting.html",
    rapports: "reporting.html",
    reapprov: "reapprov.html",
    reapprovisionnement: "reapprov.html",
    parametres: "settings.html",
    settings: "settings.html",
    utilisateurs: "users_admin.html",
  };
  const raw = location.pathname.split("/").pop() || "index.html";
  const path = aliasMap[raw.toLowerCase()] || raw;
  const role = localStorage.getItem("user_role") || "";

  document.querySelectorAll(".navLink").forEach(a => {
    const href = a.getAttribute("href");
    if (href === path) a.classList.add("active");
    // Masquer les modules d'administration pour un Vendeur
    if (role === "Vendeur" && href !== "index.html") {
      a.style.display = "none";
    }
  });
  if (role === "Vendeur") {
    document.querySelectorAll(".navSep").forEach(sep => { sep.style.display = "none"; });
  }

  const name = localStorage.getItem("user_name") || "—";
  const roleDisplay = role || "—";

  const host = document.querySelector("header .left");
  if (host) {
    const pill = document.createElement("div");
    pill.className = "pill";
    pill.innerHTML = `Utilisateur: <b>${esc(name)}</b> (${esc(roleDisplay)})`;
    host.appendChild(pill);
  }

  const actions = document.querySelector("header .actions");
  if (actions) {
    const btn = document.createElement("button");
    btn.className = "danger";
    btn.textContent = "Déconnexion";
    btn.addEventListener("click", async () => {
      try {
        const token = localStorage.getItem("auth_token");
        if (token) {
          await fetch(`${API_BASE}/api/auth/logout`, {
            method: "POST",
            headers: { Authorization: `Bearer ${token}` },
          });
        }
      } catch { /* ignore */ }
      localStorage.removeItem("auth_token");
      localStorage.removeItem("auth_user");
      localStorage.removeItem("user_id");
      localStorage.removeItem("user_name");
      localStorage.removeItem("user_role");
      location.href = "/login.html";
    });
    actions.appendChild(btn);
  }
})();
