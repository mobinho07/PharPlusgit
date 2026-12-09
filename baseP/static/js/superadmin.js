// Console SuperAdmin Multi-Pharmacie
const API_BASE = window.location.port === "5500" ? "http://127.0.0.1:5000" : "";
const $ = (id) => document.getElementById(id);
const esc = (s) => (window.escHtml ? window.escHtml(s) : String(s ?? ""));

let pharmacies = [];
let managingPharmacyId = null;

async function fetchJson(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok || data.success === false) {
    throw new Error(data.error || `HTTP ${res.status}`);
  }
  return data;
}

function provBadge(st) {
  const map = {
    READY: ["ok", "READY"],
    CONFIGURING: ["info", "CONFIGURING"],
    PENDING: ["warn", "PENDING"],
    PROVISIONING: ["info", "PROVISIONING"],
    PROVISIONING_FAILED: ["danger", "ÉCHEC"],
  };
  const [cls, label] = map[st] || ["muted", st || "—"];
  return `<span class="badge ${cls}">${esc(label)}</span>`;
}

function statusBadge(st) {
  if (st === "ACTIVE") return `<span class="badge ok">ACTIVE</span>`;
  if (st === "SUSPENDED") return `<span class="badge warn">SUSPENDUE</span>`;
  return `<span class="badge danger">ARCHIVÉE</span>`;
}

async function loadAll() {
  try {
    const inc = $("chkArchived").checked ? "1" : "0";
    const q = encodeURIComponent(($("qPh").value || "").trim());

    const [ov, phRes, audRes] = await Promise.all([
      fetchJson(`${API_BASE}/api/superadmin/overview`),
      fetchJson(`${API_BASE}/api/superadmin/pharmacies?include_archived=${inc}&q=${q}`),
      fetchJson(`${API_BASE}/api/superadmin/audit?limit=40`),
    ]);

    const d = ov.data || {};
    $("kpiTotalPh").textContent = String(d.total_pharmacies ?? 0);
    $("kpiReadyPh").textContent = String(d.ready_count ?? 0);
    $("kpiPendingPh").textContent = String(d.pending_count ?? 0);
    $("kpiUsers").textContent = String((d.active_admins || 0) + (d.active_vendeurs || 0));
    $("kpiUsersHint").textContent = `${d.active_admins || 0} Admin(s) · ${d.active_vendeurs || 0} Vendeur(s)`;

    pharmacies = phRes.data || [];
    renderPharmacies();
    renderAudit(audRes.data || []);
  } catch (e) {
    console.error(e);
    $("phTbody").innerHTML = `<tr><td colspan="7" class="neg">Erreur : ${esc(e.message)}</td></tr>`;
  }
}

function renderPharmacies() {
  const tb = $("phTbody");
  if (!pharmacies.length) {
    tb.innerHTML = `<tr><td colspan="7" class="muted">Aucune pharmacie trouvée.</td></tr>`;
    return;
  }

  tb.innerHTML = pharmacies.map(p => {
    const canOpen = p.status === "ACTIVE" && (p.provisioning_status === "READY" || p.provisioning_status === "CONFIGURING");
    const canProv = p.status === "ACTIVE" && (p.provisioning_status === "PENDING" || p.provisioning_status === "PROVISIONING_FAILED");
    const isArchived = p.status === "ARCHIVED" || p.deleted_at;
    const isSuspended = p.status === "SUSPENDED";

    return `
      <tr>
        <td><b>${esc(p.code)}</b>${p.is_legacy ? ` <span class="tag">LEGACY</span>` : ""}</td>
        <td>
          <div><b>${esc(p.nom)}</b></div>
          <div class="muted">${esc(p.ville || "—")} ${p.email ? `• ${esc(p.email)}` : ""}</div>
        </td>
        <td><code>${esc(p.database_name)}</code></td>
        <td>${provBadge(p.provisioning_status)}</td>
        <td>${statusBadge(p.status)}</td>
        <td class="right">${Number(p.nb_admins || 0)} Admin / ${Number(p.nb_vendeurs || 0)} Vend.</td>
        <td class="right" style="white-space:nowrap">
          ${canOpen ? `<button class="tinybtn primary" data-act="open" data-id="${p.id_pharmacy}">Ouvrir</button>` : ""}
          ${canProv ? `<button class="tinybtn warn" data-act="provision" data-id="${p.id_pharmacy}">Provisionner</button>` : ""}
          ${!isArchived ? `<button class="tinybtn" data-act="admins" data-id="${p.id_pharmacy}">Admins</button>` : ""}
          ${!isArchived && !p.is_legacy ? `
            <button class="tinybtn warn" data-act="${isSuspended ? "activate" : "suspend"}" data-id="${p.id_pharmacy}">
              ${isSuspended ? "Réactiver" : "Suspendre"}
            </button>
            <button class="tinybtn danger" data-act="archive" data-id="${p.id_pharmacy}">Archiver</button>
          ` : ""}
          ${isArchived ? `<button class="tinybtn primary" data-act="restore" data-id="${p.id_pharmacy}">Restaurer</button>` : ""}
        </td>
      </tr>
    `;
  }).join("");

  tb.querySelectorAll("button[data-act]").forEach(btn => {
    btn.addEventListener("click", () => handleAction(btn.getAttribute("data-act"), Number(btn.getAttribute("data-id"))));
  });
}

function renderAudit(rows) {
  $("auditCount").textContent = `${rows.length} événement(s)`;
  const tb = $("auditTbody");
  if (!rows.length) {
    tb.innerHTML = `<tr><td colspan="6" class="muted">Aucun événement enregistré.</td></tr>`;
    return;
  }
  tb.innerHTML = rows.map(r => `
    <tr>
      <td style="white-space:nowrap">${esc(r.created_at)}</td>
      <td>${esc(r.actor_username || "—")}</td>
      <td>${esc(r.actor_role || "—")}</td>
      <td>${esc(r.pharmacy_code || "MASTER")}</td>
      <td><code>${esc(r.action)}</code></td>
      <td>${esc(r.details || "")}</td>
    </tr>
  `).join("");
}

async function handleAction(act, id) {
  const ph = pharmacies.find(x => Number(x.id_pharmacy) === id);
  if (!ph) return;

  try {
    if (act === "open") {
      localStorage.setItem("active_pharmacy_id", String(ph.id_pharmacy));
      localStorage.setItem("pharmacy_name", ph.nom || "");
      localStorage.setItem("pharmacy_code", ph.code || "");
      window.location.href = "/dashboard.html";
      return;
    }
    if (act === "provision") {
      await fetchJson(`${API_BASE}/api/superadmin/pharmacies/${id}/provision`, { method: "POST" });
      await loadAll();
      return;
    }
    if (act === "suspend" || act === "activate") {
      const target = act === "suspend" ? "SUSPENDED" : "ACTIVE";
      await fetchJson(`${API_BASE}/api/superadmin/pharmacies/${id}`, {
        method: "PUT",
        body: JSON.stringify({ status: target }),
      });
      await loadAll();
      return;
    }
    if (act === "archive") {
      if (!confirm(`Archiver la pharmacie "${ph.nom}" et désactiver ses utilisateurs ?`)) return;
      await fetchJson(`${API_BASE}/api/superadmin/pharmacies/${id}`, { method: "DELETE" });
      await loadAll();
      return;
    }
    if (act === "restore") {
      await fetchJson(`${API_BASE}/api/superadmin/pharmacies/${id}/restore`, { method: "POST" });
      await loadAll();
      return;
    }
    if (act === "admins") {
      openAdminsModal(ph);
    }
  } catch (e) {
    alert(`Erreur : ${e.message}`);
  }
}

async function openAdminsModal(ph) {
  managingPharmacyId = ph.id_pharmacy;
  $("adminsModalTitle").textContent = `Comptes — ${ph.nom} (${ph.code})`;
  $("adminsMsg").textContent = "";
  $("newAdmNom").value = "";
  $("newAdmUser").value = "";
  $("newAdmPwd").value = "";
  $("modalAdmins").style.display = "flex";
  await refreshPharmacyAdmins();
}

async function refreshPharmacyAdmins() {
  if (!managingPharmacyId) return;
  const res = await fetchJson(`${API_BASE}/api/superadmin/pharmacies/${managingPharmacyId}/admins`);
  const rows = res.data || [];
  $("adminsTbody").innerHTML = rows.length
    ? rows.map(u => `
        <tr>
          <td>${esc(u.nom)}</td>
          <td><code>${esc(u.username)}</code></td>
          <td>${esc(u.role)}</td>
          <td>${u.actif ? (u.must_change_password ? "Actif (MDP temp.)" : "Actif") : "Inactif"}</td>
        </tr>
      `).join("")
    : `<tr><td colspan="4" class="muted">Aucun compte.</td></tr>`;
}

document.addEventListener("DOMContentLoaded", () => {
  $("btnRefresh").addEventListener("click", loadAll);
  $("chkArchived").addEventListener("change", loadAll);
  $("qPh").addEventListener("input", () => {
    clearTimeout(window.__saT);
    window.__saT = setTimeout(loadAll, 250);
  });

  $("btnNewPharmacy").addEventListener("click", () => {
    $("createPhMsg").textContent = "";
    ["ph_code", "ph_nom", "ph_ville", "ph_tel", "ph_email", "adm_nom", "adm_username", "adm_email", "adm_password"]
      .forEach(id => { $(id).value = ""; });
    $("ph_provision_now").checked = true;
    $("modalCreatePh").style.display = "flex";
    $("ph_code").focus();
  });

  $("btnCancelCreatePh").addEventListener("click", () => { $("modalCreatePh").style.display = "none"; });

  $("btnSubmitCreatePh").addEventListener("click", async () => {
    try {
      $("createPhMsg").textContent = "Création en cours...";
      await fetchJson(`${API_BASE}/api/superadmin/pharmacies`, {
        method: "POST",
        body: JSON.stringify({
          code: $("ph_code").value.trim(),
          nom: $("ph_nom").value.trim(),
          ville: $("ph_ville").value.trim(),
          telephone: $("ph_tel").value.trim(),
          email: $("ph_email").value.trim(),
          admin_nom: $("adm_nom").value.trim(),
          admin_username: $("adm_username").value.trim(),
          admin_email: $("adm_email").value.trim(),
          admin_password: $("adm_password").value,
          provision_now: $("ph_provision_now").checked,
        }),
      });
      $("modalCreatePh").style.display = "none";
      await loadAll();
    } catch (e) {
      $("createPhMsg").textContent = `Erreur : ${e.message}`;
    }
  });

  $("btnCloseAdmins").addEventListener("click", () => {
    $("modalAdmins").style.display = "none";
    managingPharmacyId = null;
  });

  $("btnAddAdmin").addEventListener("click", async () => {
    if (!managingPharmacyId) return;
    try {
      $("adminsMsg").textContent = "Ajout en cours...";
      await fetchJson(`${API_BASE}/api/superadmin/pharmacies/${managingPharmacyId}/admins`, {
        method: "POST",
        body: JSON.stringify({
          nom: $("newAdmNom").value.trim(),
          username: $("newAdmUser").value.trim(),
          password: $("newAdmPwd").value,
        }),
      });
      $("newAdmNom").value = "";
      $("newAdmUser").value = "";
      $("newAdmPwd").value = "";
      $("adminsMsg").textContent = "Administrateur créé avec succès.";
      await refreshPharmacyAdmins();
      await loadAll();
    } catch (e) {
      $("adminsMsg").textContent = `Erreur : ${e.message}`;
    }
  });

  loadAll();
});
