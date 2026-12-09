(function () {
  const API_BASE = window.location.port === "5500" ? "http://127.0.0.1:5000" : "";

  // Helper global anti-XSS réutilisable par tous les modules
  window.escHtml = function escHtml(s) {
    return String(s ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  };

  function clearAuth() {
    localStorage.removeItem("auth_token");
    localStorage.removeItem("auth_user");
    localStorage.removeItem("user_id");
    localStorage.removeItem("user_name");
    localStorage.removeItem("user_role");
  }

  function currentPageName() {
    const aliasMap = {
      "": "login.html",
      login: "login.html",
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
    const raw = (window.location.pathname.split("/").pop() || "").toLowerCase();
    return aliasMap[raw] || raw;
  }

  const page = currentPageName();
  const isLoginPage = page === "login.html";

  // Injecte automatiquement Authorization: Bearer <token> sur tous les appels /api/*
  const rawFetch = window.fetch.bind(window);
  window.fetch = async function (input, init = {}) {
    const urlStr = typeof input === "string" ? input : (input?.url || "");
    const isApiCall = urlStr.includes("/api/");
    const token = localStorage.getItem("auth_token");

    if (isApiCall && token) {
      const headers = new Headers(init.headers || (typeof input !== "string" ? input.headers : undefined) || {});
      if (!headers.has("Authorization")) {
        headers.set("Authorization", `Bearer ${token}`);
      }
      init = { ...init, headers };
    }

    const resp = await rawFetch(input, init);

    if (
      isApiCall &&
      resp.status === 401 &&
      !isLoginPage &&
      !urlStr.includes("/api/auth/login") &&
      !urlStr.includes("/api/auth/verify-admin")
    ) {
      clearAuth();
      window.location.href = "/login.html";
    }
    return resp;
  };

  if (isLoginPage) return;

  const token = localStorage.getItem("auth_token");
  if (!token) {
    clearAuth();
    window.location.href = "/login.html";
    return;
  }

  const ADMIN_ONLY_PAGES = new Set([
    "dashboard.html",
    "products_admin.html",
    "suppliers_admin.html",
    "reporting.html",
    "reapprov.html",
    "users_admin.html",
    "settings.html",
  ]);

  // Vérification serveur du jeton et des permissions de page
  (async function verifySession() {
    try {
      const res = await rawFetch(`${API_BASE}/api/auth/me`, {
        headers: { Authorization: `Bearer ${token}` },
      });

      if (!res.ok) {
        clearAuth();
        window.location.href = "/login.html";
        return;
      }

      const data = await res.json();
      const user = data?.user;
      if (!user) {
        clearAuth();
        window.location.href = "/login.html";
        return;
      }

      localStorage.setItem("auth_user", JSON.stringify(user));
      localStorage.setItem("user_id", String(user.id_utilisateur ?? ""));
      localStorage.setItem("user_name", String(user.nom ?? ""));
      localStorage.setItem("user_role", String(user.role ?? ""));

      // Un Vendeur n'accède pas aux pages d'administration -> redirection vers POS
      if (ADMIN_ONLY_PAGES.has(page) && user.role !== "Admin" && user.role !== "SuperAdmin") {
        window.location.href = "/index.html";
      }
    } catch (e) {
      clearAuth();
      window.location.href = "/login.html";
    }
  })();
})();
