// Shared helper for navbar, auth check, alerts, and JSON fetch calls

let currentUser = null;

async function api(url, method = "GET", body = null) {
    const opts = { method, headers: {} };
    if (body instanceof FormData) {
        opts.body = body;
    } else if (body !== null) {
        opts.headers["Content-Type"] = "application/json";
        opts.body = JSON.stringify(body);
    }
    const res = await fetch(url, opts);
    const data = await res.json().catch(() => ({}));
    if (res.status === 401 && window.location.pathname !== "/login") {
        window.location.href = "/login";
        return null;
    }
    if (!res.ok) {
        showAlert(data.error || "Παρουσιάστηκε σφάλμα.", "danger");
        return null;
    }
    return data;
}

function showAlert(msg, type = "success") {
    const box = document.getElementById("alerts");
    if (!box) return;
    box.innerHTML = `
        <div class="alert alert-${type} alert-dismissible fade show shadow-sm no-print" role="alert">
            ${escapeHtml(msg)}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        </div>`;
}

function escapeHtml(str) {
    return String(str ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;");
}

async function initNav() {
    const me = await api("/api/me");
    if (!me) return null;
    currentUser = me;
    const nav = document.getElementById("navbar");
    if (nav) {
        const path = window.location.pathname;
        const active = (p) => (path === p ? "active" : "");
        const adminLink = me.role === "owner"
            ? `<li class="nav-item"><a class="nav-link ${active("/admin")}" href="/admin"><i class="bi bi-sliders me-1"></i>Διαχείριση</a></li>`
            : "";
        nav.innerHTML = `
        <nav class="navbar navbar-expand-lg navbar-light navbar-custom mb-4 no-print">
            <div class="container">
                <a class="navbar-brand d-flex align-items-center gap-2" href="/">
                    <span class="d-inline-flex align-items-center justify-content-center bg-dark text-white rounded-3" style="width:28px;height:28px;font-size:0.9rem;">
                        <i class="bi bi-wrench-adjustable"></i>
                    </span>
                    AutoCare
                </a>
                <button class="navbar-toggler border-0" type="button" data-bs-toggle="collapse" data-bs-target="#mainNav">
                    <span class="navbar-toggler-icon"></span>
                </button>
                <div class="collapse navbar-collapse" id="mainNav">
                    <ul class="navbar-nav me-auto gap-1 ms-lg-3 my-2 my-lg-0">
                        <li class="nav-item"><a class="nav-link ${active("/")}" href="/">Αρχική</a></li>
                        <li class="nav-item"><a class="nav-link ${active("/customers")}" href="/customers">Πελάτες &amp; Οχήματα</a></li>
                        <li class="nav-item"><a class="nav-link ${active("/search")}" href="/search">Αναζήτηση</a></li>
                        <li class="nav-item"><a class="nav-link ${active("/parts")}" href="/parts">Ανταλλακτικά</a></li>
                        <li class="nav-item"><a class="nav-link ${active("/presets")}" href="/presets">Πρότυπα</a></li>
                        ${adminLink}
                    </ul>
                    <div class="d-flex align-items-center gap-2 pb-2 pb-lg-0">
                        <span class="user-pill">${escapeHtml(me.full_name)}</span>
                        <button class="btn btn-outline-primary btn-sm" onclick="logout()"><i class="bi bi-box-arrow-right me-1"></i>Έξοδος</button>
                    </div>
                </div>
            </div>
        </nav>`;
    }
    return me;
}

async function logout() {
    await api("/api/logout", "POST");
    window.location.href = "/login";
}
