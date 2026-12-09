// =============================
// PharmaPlus - Dashboard (API)
// =============================

const API_BASE = window.location.port === "5500" ? "http://127.0.0.1:5000" : "";
const API = {
    query: `${API_BASE}/api/dashboard/query`,
    summary: `${API_BASE}/api/dashboard/summary`,
    forecast: `${API_BASE}/api/forecast/sales`,
};

// ---------- helpers ----------
const $ = (id) => document.getElementById(id);
const esc = (s) => (window.escHtml ? window.escHtml(s) : String(s ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#039;"));

function money(n) {
    return `$${Number(n || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

async function postQuery(name) { 
    const res = await fetch(API.query, {
        method: "POST",
        headers: { "Content-Type": "application/json", },
        body: JSON.stringify({ name }),
    });

    const text = await res.text();
    let payload = null;
    try { payload = text ? JSON.parse(text) : null; } catch { }

    if (!res.ok) {
        const msg = payload?.error || `HTTP ${res.status}`;
        throw new Error(msg);
    }
    if (!payload || payload.success !== true) {
        throw new Error(payload?.error || "Réponse API invalide");
    }
    return payload.data || [];
}

function setStatus(ok, msg) {
    $("apiStatus").textContent = ok ? "OK" : "ERREUR";
    $("apiStatus").style.color = ok ? "#30d158" : "#ff5c77";
    if (msg) $("apiStatus").title = msg;
}

function setLastRefresh() {
    const now = new Date();
    $("lastRefresh").textContent = now.toLocaleString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

// ---------- charts (Chart.js) ----------
let chartVentes30j = null;
let chartForecast = null;
let chartCaMensuel = null;
let chartCaSemaine = null;
let chartTop5 = null;
let chartCat = null;
let chartFournisseurs = null;


function destroyIf(chart) {
    if (chart) { chart.destroy(); }
}

function toNum(v) {
    if (v === null || v === undefined) return 0;
    // support "132,44" -> 132.44
    const n = Number(String(v).replace(",", "."));
    return Number.isFinite(n) ? n : 0;
}

function toLabel(v) {
    if (v === null || v === undefined) return "—";
    return String(v);
}

function pick(row, keys, fallback = null) {
    for (const k of keys) {
        if (row && row[k] !== undefined && row[k] !== null) return row[k];
    }
    return fallback;
}

function toggleChartEmpty(canvasId, isEmpty) {
    const canvas = $(canvasId);
    if (!canvas) return;
    let emptyEl = canvas.parentElement.querySelector(`.chartEmpty[data-for="${canvasId}"]`);
    if (isEmpty) {
        canvas.style.display = "none";
        if (!emptyEl) {
            emptyEl = document.createElement("div");
            emptyEl.className = "chartEmpty";
            emptyEl.setAttribute("data-for", canvasId);
            emptyEl.textContent = "Aucune donnée sur la période";
            canvas.insertAdjacentElement("afterend", emptyEl);
        }
    } else {
        canvas.style.display = "";
        if (emptyEl) emptyEl.remove();
    }
}

function buildCharts(data) {
    // 1) ventes 30j (bar)
    destroyIf(chartVentes30j);
    chartVentes30j = null;

    const ventesLabels = (data.ventes30j || []).map(x => toLabel(pick(x, ["jour", "date", "day"])).slice(0, 10));
    const ventesValues = (data.ventes30j || []).map(x => toNum(pick(x, ["total_vente", "nb_ventes", "total", "ventes"])));
    toggleChartEmpty("chartVentes30j", ventesLabels.length === 0);
    if (ventesLabels.length > 0) {
        chartVentes30j = new Chart($("chartVentes30j"), {
            type: "bar",
            data: {
                labels: ventesLabels,
                datasets: [{ label: "Total ventes", data: ventesValues }]
            },
            options: {
                responsive: true,
                plugins: { legend: { display: false } },
                scales: { x: { ticks: { maxRotation: 0 } } }
            }
        });
    }

    // 2) forecast sma7 (line)
    destroyIf(chartForecast);
    chartForecast = null;

    const fLabels = (data.forecast || []).map(x => toLabel(pick(x, ["jour", "date"])).slice(0, 10));
    const fCA = (data.forecast || []).map(x => toNum(pick(x, ["ca", "total_ca", "montant"])));
    const fSMA7 = (data.forecast || []).map(x => toNum(pick(x, ["sma7", "moyenne_7j"])));
    toggleChartEmpty("chartForecast", fLabels.length === 0);
    if (fLabels.length > 0) {
        chartForecast = new Chart($("chartForecast"), {
            type: "line",
            data: {
                labels: fLabels,
                datasets: [
                    { label: "CA", data: fCA },
                    { label: "SMA7", data: fSMA7 },
                ]
            },
            options: {
                responsive: true,
                plugins: { legend: { position: "bottom" } },
                elements: { point: { radius: 0 } }
            }
        });
    }

    // 3) CA mensuel YTD (bar)
    destroyIf(chartCaMensuel);
    chartCaMensuel = null;

    const mLabels = (data.caMensuel || []).map(x => toLabel(pick(x, ["mois", "month"])));
    const mValues = (data.caMensuel || []).map(x => toNum(pick(x, ["ca_mois", "ca", "total"])));
    toggleChartEmpty("chartCaMensuel", mLabels.length === 0);
    if (mLabels.length > 0) {
        chartCaMensuel = new Chart($("chartCaMensuel"), {
            type: "bar",
            data: { labels: mLabels, datasets: [{ label: "CA mensuel", data: mValues }] },
            options: { responsive: true, plugins: { legend: { display: false } } }
        });
    }

    // 4) CA semaine 12 (line)
    destroyIf(chartCaSemaine);
    chartCaSemaine = null;

    const sLabels = (data.caSemaine || []).map(x => toLabel(pick(x, ["debut_semaine", "an_semaine", "semaine"])));
    const sValues = (data.caSemaine || []).map(x => toNum(pick(x, ["ca_semaine", "ca", "total"])));
    toggleChartEmpty("chartCaSemaine", sLabels.length === 0);
    if (sLabels.length > 0) {
        chartCaSemaine = new Chart($("chartCaSemaine"), {
            type: "line",
            data: { labels: sLabels, datasets: [{ label: "CA semaine", data: sValues }] },
            options: {
                responsive: true,
                plugins: { legend: { display: false } },
                elements: { point: { radius: 2 } }
            }
        });
    }

    // 5) Top 5 produits (bar horizontal)
    destroyIf(chartTop5);
    chartTop5 = null;

    const tLabels = (data.top5 || []).map(x => toLabel(pick(x, ["produit", "nom_produit", "nom"])));
    const tValues = (data.top5 || []).map(x => toNum(pick(x, ["total_vendu", "qte", "quantite", "total"])));
    toggleChartEmpty("chartTop5", tLabels.length === 0);
    if (tLabels.length > 0) {
        chartTop5 = new Chart($("chartTop5"), {
            type: "bar",
            data: { labels: tLabels, datasets: [{ label: "Qté vendue", data: tValues }] },
            options: { indexAxis: "y", responsive: true, plugins: { legend: { display: false } } }
        });
    }

    // 6) répartition catégorie (doughnut)
    destroyIf(chartCat);
    chartCat = null;

    const cLabels = (data.cat || []).map(x => toLabel(pick(x, ["category", "categorie"])) || "—");
    const cValues = (data.cat || []).map(x => toNum(pick(x, ["ca", "total_ca", "montant_total"])));
    toggleChartEmpty("chartCat", cLabels.length === 0);
    if (cLabels.length > 0) {
        chartCat = new Chart($("chartCat"), {
            type: "doughnut",
            data: { labels: cLabels, datasets: [{ label: "CA", data: cValues }] },
            options: { responsive: true, plugins: { legend: { position: "bottom" } } }
        });
    }

    // 7) Top fournisseurs (bar horizontal)
    destroyIf(chartFournisseurs);
    chartFournisseurs = null;

    const foLabels = (data.fournisseurs || []).map(x => toLabel(pick(x, ["fournisseur", "fournisseur_nom", "nom"])));
    const foValues = (data.fournisseurs || []).map(x => toNum(pick(x, ["total_achat", "achat_total", "montant"])));
    toggleChartEmpty("chartFournisseurs", foLabels.length === 0);
    if (foLabels.length > 0) {
        chartFournisseurs = new Chart($("chartFournisseurs"), {
            type: "bar",
            data: { labels: foLabels, datasets: [{ label: "Total achats", data: foValues }] },
            options: { indexAxis: "y", responsive: true, plugins: { legend: { display: false } } }
        });
    }
}


// ---------- lists ----------
function renderListExp(rows) {
    const el = $("listExp");
    if (!rows || rows.length === 0) {
        el.innerHTML = `<div class="li"><div class="meta"><b>Aucun</b><small>Pas d’expiration proche</small></div><span class="badge">OK</span></div>`;
        return;
    }

    el.innerHTML = rows.slice(0, 20).map(r => {
        const produit = esc(r.produit || "—");
        const d = esc(r.date_expiration || "—");
        const q = esc(r.quantite ?? "—");
        return `
      <div class="li">
        <div class="meta">
          <b>${produit}</b>
          <small>Expire: ${d}</small>
        </div>
        <span class="badge danger">Qté: ${q}</span>
      </div>
    `;
    }).join("");
}

function renderListStockBas(rows) {
    const el = $("listStockBas");
    if (!rows || rows.length === 0) {
        el.innerHTML = `<div class="li"><div class="meta"><b>Aucun</b><small>Stock OK</small></div><span class="badge">OK</span></div>`;
        return;
    }

    el.innerHTML = rows.slice(0, 30).map(r => {
        const p = esc(r.produit || "—");
        const stock = Number(r.total_stock || 0);
        const seuil = Number(r.seuil || 0);
        const badgeClass = stock <= 0 ? "danger" : "warn";
        return `
      <div class="li">
        <div class="meta">
          <b>${p}</b>
          <small>Seuil: ${seuil}</small>
        </div>
        <span class="badge ${badgeClass}">${stock}</span>
      </div>
    `;
    }).join("");
}

function renderListResumeStock(rows) {
    const el = $("listResumeStock");
    if (!rows || rows.length === 0) {
        el.innerHTML = `<div class="li"><div class="meta"><b>Aucun</b><small>Pas de données</small></div><span class="badge">—</span></div>`;
        return;
    }

    el.innerHTML = rows.slice(0, 20).map(r => {
        const p = esc(r.produit || "—");
        const stock = Number(r.total_stock || 0);
        return `
      <div class="li">
        <div class="meta">
          <b>${p}</b>
          <small>Total en stock</small>
        </div>
        <span class="badge">${stock}</span>
      </div>
    `;
    }).join("");
}

// ---------- KPIs ----------
function setKpi(id, value, formatMoney = false) {
    $(id).textContent = formatMoney ? money(value) : String(value ?? 0);
}

// ---------- refresh ----------
async function refreshAll() {
    try {
        setStatus(true, "");

        // 1) Chargement agrégé en 1 seule requête HTTP (au lieu de 19 POST parallèles)
        const res = await fetch(API.summary);
        const payload = await res.json();
        if (!res.ok || payload?.success !== true) {
            throw new Error(payload?.error || `HTTP ${res.status}`);
        }
        const byName = payload.data || {};

        // 3) KPIs
        setKpi("kpi_ca_jour", byName.kpi_ca_jour?.[0]?.ca_jour, true);
        setKpi("kpi_nb_ventes_jour", byName.kpi_nb_ventes_jour?.[0]?.nb_ventes_jour, false);
        setKpi("kpi_nb_alertes_stock", byName.kpi_nb_alertes_stock?.[0]?.nb_alertes_stock, false);
        setKpi("kpi_nb_produits_actifs", byName.kpi_nb_produits_actifs?.[0]?.nb_produits_actifs, false);
        setKpi("kpi_valeur_stock", byName.kpi_valeur_stock?.[0]?.valeur_stock, true);
        setKpi("kpi_ca_ytd", byName.kpi_ca_ytd?.[0]?.ca_ytd, true);

        // (tes KPIs ajoutés)
        setKpi("kpi_nb_produits_expires_en_stock", byName.kpi_nb_produits_expires_en_stock?.[0]?.nb_produits_expires_en_stock, false);
        setKpi("kpi_marge_brute_30j", byName.kpi_marge_brute_30j?.[0]?.marge_brute_30j, true);
        setKpi("kpi_nb_fournisseurs_30j", byName.kpi_nb_fournisseurs_30j?.[0]?.nb_fournisseurs_30j, false);

        // 4) Tags (optionnel)
        $("tagVentes30j").textContent = `${(byName.chart_ventes_30j || []).length} points`;
        $("tagForecast").textContent = `${(byName.forecast_sma7 || []).length} jours`;
        $("tagCA").textContent = `YTD: ${money(byName.kpi_ca_ytd?.[0]?.ca_ytd)}`;
        const totalAlertes = (byName.alertes_expiration_30j || []).length + (byName.stock_bas || []).length;
        if ($("tagAlertes")) $("tagAlertes").textContent = `${totalAlertes} alerte(s)`;

        // 5) Charts
        buildCharts({
            ventes30j: byName.chart_ventes_30j || [],
            forecast: byName.forecast_sma7 || [],
            caMensuel: byName.chart_ca_mensuel_ytd || [],
            caSemaine: byName.chart_ca_par_semaine_12 || [],
            top5: byName.top5_produits_30j || [],
            cat: byName.repartition_categorie_30j || [],
            fournisseurs: byName.chart_top_fournisseurs_30j || [],
        });

        // 6) Lists
        renderListExp(byName.alertes_expiration_30j || []);
        renderListStockBas(byName.stock_bas || []);
        renderListResumeStock(byName.resume_stock || []);

        setLastRefresh();
        setStatus(true, "");
    } catch (e) {
        console.error(e);
        setStatus(false, e.message || "Erreur");
    }
}


// ---------- auto refresh ----------
let autoOn = true;
let timer = null;

function setAuto(on) {
    autoOn = on;
    $("btnAuto").textContent = `Auto: ${autoOn ? "ON" : "OFF"}`;
    $("btnAuto").classList.toggle("primary", autoOn);

    if (timer) { clearInterval(timer); timer = null; }
    if (autoOn) {
        timer = setInterval(refreshAll, 30_000); // toutes les 30 secondes
    }
}

$("btnRefresh").addEventListener("click", refreshAll);
$("btnAuto").addEventListener("click", () => setAuto(!autoOn));

// init
(async function init() {
    setAuto(true);
    await refreshAll();
})();

async function loadSalesForecast() {
    try {
        const res = await fetch(API.forecast);
        const data = await res.json();

        if (!data.success) {
            const msg = "Données insuffisantes (< 14j)";
            document.getElementById("forecastTomorrow").textContent = msg;
            document.getElementById("forecastWeek").textContent = msg;
            document.getElementById("forecastMonth").textContent = msg;
            return;
        }

        document.getElementById("forecastTomorrow").textContent =
            `${money(data.demain.ca_prevu)} / ${data.demain.ventes_prevues} ventes`;

        document.getElementById("forecastWeek").textContent =
            `${money(data.semaine_prochaine.ca_prevu)} / ${data.semaine_prochaine.ventes_prevues} ventes`;

        document.getElementById("forecastMonth").textContent =
            `${money(data.mois_prochain.ca_prevu)} / ${data.mois_prochain.ventes_prevues} ventes`;

    } catch (err) {
        console.error("Erreur prévision:", err);
    }
}

document.addEventListener("DOMContentLoaded", () => {
    loadSalesForecast();

    // Rafraîchissement aligné avec le cache serveur (5 min)
    setInterval(() => {
        loadSalesForecast();
    }, 300_000);
});