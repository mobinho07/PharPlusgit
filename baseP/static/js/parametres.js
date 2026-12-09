const API_BASE = window.location.port === "5500" ? "http://127.0.0.1:5000" : "";

document.addEventListener("DOMContentLoaded", () => {
    loadVersion();

    const btn = document.getElementById("btnUpdate");
    if (btn) {
        btn.addEventListener("click", updateApplication);
    }
});


async function loadVersion() {
    const el = document.getElementById("currentVersion");

    try {
        const res = await fetch(`${API_BASE}/api/system/version`);
        const data = await res.json();

        el.textContent = data.success
            ? `Version: ${data.version}${data.branch ? ` (${data.branch})` : ""}`
            : "Version inconnue";

    } catch (err) {
        el.textContent = "Version inconnue";
    }
}

async function updateApplication() {
    const btn = document.getElementById("btnUpdate");
    const status = document.getElementById("updateStatus");

    if (!confirm("Installer la dernière version depuis Git ?")) {
        return;
    }

    btn.disabled = true;
    btn.textContent = "Mise à jour en cours...";
    status.textContent = "";

    try {
        const res = await fetch(`${API_BASE}/api/system/update`, {
            method: "POST"
        });

        const data = await res.json();

        if (data.success) {
            status.textContent =
                "✅ " + data.message + "\n\n" +
                "Git:\n" + data.git;
        } else {
            status.textContent =
                "❌ Erreur:\n" + data.error;
        }

    } catch (err) {
        status.textContent = "❌ Erreur JS: " + err.message;
    }

    btn.disabled = false;
    btn.textContent = "Vérifier et mettre à jour";
}