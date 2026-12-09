// =============================
// PharmaPlus - Reporting
// =============================

const API_BASE = window.location.port === "5500" ? "http://127.0.0.1:5000" : "";
const API = { query: `${API_BASE}/api/reporting/query` };

const $ = (id) => document.getElementById(id);

const REPORT_LABELS = {
  sales_by_day: "Ventes par jour",
  sales_by_month: "Ventes par mois",
  top_products: "Top produits",
  gross_margin_by_month: "Marge brute par mois",
  purchases_by_supplier: "Approvisionnements par fournisseur",
  stock_movements: "Mouvements de stock",
  declassements_ajustements: "Déclassements / ajustements",
  expiring_stock: "Lots à expiration"
};

function todayISO() {
  return new Date().toISOString().slice(0, 10);
}

function startOfYearISO() {
  const d = new Date();
  return `${d.getFullYear()}-01-01`;
}

function money(n) {
  return `$${Number(n || 0).toFixed(2)}`;
}

function esc(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function fetchJson(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts
  });
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch {}
  if (!res.ok || data?.success === false) {
    throw new Error(data?.error || `HTTP ${res.status}`);
  }
  return data;
}

const COL_LABELS = {
  periode: "Période",
  produit: "Produit",
  fournisseur: "Fournisseur",
  id_lot: "Lot #",
  type_mouvement: "Type mouvement",
  raison: "Raison",
  date_expiration: "Expiration",
  nb_ventes: "Nb ventes",
  nb_lots: "Nb lots",
  nb_mouvements: "Nb mouvements",
  quantite: "Quantité",
  quantite_vendue: "Qté vendue",
  quantite_approvisionnee: "Qté approvisionnée",
  chiffre_affaires: "Chiffre d'affaires",
  ventes: "Ventes",
  cout_achat: "Coût d'achat",
  marge_brute: "Marge brute",
  valeur_achat: "Valeur d'achat",
  prix_achat: "Prix d'achat",
};

const COL_ORDER = [
  "periode", "produit", "fournisseur", "id_lot", "type_mouvement", "date_expiration",
  "nb_ventes", "nb_lots", "nb_mouvements", "quantite", "quantite_vendue", "quantite_approvisionnee",
  "prix_achat", "ventes", "cout_achat", "marge_brute", "chiffre_affaires", "valeur_achat", "raison"
];

const MONEY_COLS = new Set(["chiffre_affaires", "ventes", "cout_achat", "marge_brute", "valeur_achat", "prix_achat"]);
const NUM_COLS = new Set(["nb_ventes", "nb_lots", "nb_mouvements", "quantite", "quantite_vendue", "quantite_approvisionnee", ...MONEY_COLS]);

function renderTable(rows) {
  const host = $("reportTable");
  const count = $("rowCount");
  count.textContent = String(rows.length);

  if (!rows.length) {
    host.innerHTML = `<div class="muted" style="padding:14px;">Aucune donnée pour cette période.</div>`;
    return;
  }

  const rawCols = Object.keys(rows[0]);
  const cols = rawCols.sort((a, b) => {
    const ia = COL_ORDER.indexOf(a);
    const ib = COL_ORDER.indexOf(b);
    return (ia === -1 ? 999 : ia) - (ib === -1 ? 999 : ib);
  });

  const thead = `<thead><tr>${cols.map(c =>
    `<th class="${NUM_COLS.has(c) ? "right" : ""}">${esc(COL_LABELS[c] || c)}</th>`
  ).join("")}</tr></thead>`;

  const tbody = `<tbody>${rows.map(r => `
    <tr>${cols.map(c => {
      const val = MONEY_COLS.has(c) ? money(r[c]) : esc(r[c]);
      return `<td class="${NUM_COLS.has(c) ? "right" : ""}">${val}</td>`;
    }).join("")}</tr>
  `).join("")}</tbody>`;

  host.innerHTML = `<table>${thead}${tbody}</table>`;
}

function downloadCsv(rows) {
  if (!rows.length) return;

  const cols = Object.keys(rows[0]);
  const csv = [
    cols.join(";"),
    ...rows.map(r => cols.map(c => `"${String(r[c] ?? "").replaceAll('"', '""')}"`).join(";"))
  ].join("\n");

  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `pharmaplus_${$("reportName").value}_${$("dateFrom").value}_${$("dateTo").value}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

let currentRows = [];

async function runReport() {
  const name = $("reportName").value;
  const date_from = $("dateFrom").value;
  const date_to = $("dateTo").value;

  $("status").textContent = "Chargement...";
  $("status").style.color = "";

  try {
    const payload = await fetchJson(API.query, {
      method: "POST",
      body: JSON.stringify({ name, date_from, date_to })
    });

    currentRows = payload.data || [];
    $("reportTitle").textContent = REPORT_LABELS[name] || name;
    renderTable(currentRows);
    $("status").textContent = "OK";
    $("status").style.color = "#30d158";
  } catch (e) {
    console.error(e);
    currentRows = [];
    renderTable([]);
    $("status").textContent = `Erreur: ${e.message}`;
    $("status").style.color = "#ff5c77";
  }
}

document.addEventListener("DOMContentLoaded", () => {
  $("dateFrom").value = startOfYearISO();
  $("dateTo").value = todayISO();
  $("btnRun").addEventListener("click", runReport);
  $("btnCsv").addEventListener("click", () => downloadCsv(currentRows));
  runReport();
});
