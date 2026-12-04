const $ = (id) => document.getElementById(id);
const TOKEN_KEY = "sneakflip.adminToken";
const money = (n) => `${Number(n || 0).toLocaleString("fr-FR", { minimumFractionDigits: 0, maximumFractionDigits: 0 })} €`;
const moneyExact = (n) => `${Number(n || 0).toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} €`;

let garmentFile = null;
let labelFile = null;
let garmentUrl = "";
let labelUrl = "";
let condition = "bon";
let adminConfigured = false;
let estimateTimer = 0;
let historyItems = [];
let openScan = null;
const photoCache = new Map();

function token() {
  return localStorage.getItem(TOKEN_KEY) || "";
}

function authHeaders() {
  const value = token();
  return value ? { Authorization: `Bearer ${value}` } : {};
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[ch]));
}

function show(screen) {
  for (const id of ["screen-scan", "screen-history", "screen-detail"]) {
    $(id).hidden = id !== screen;
  }
  $("tab-scan").classList.toggle("on", screen === "screen-scan");
  $("tab-history").classList.toggle("on", screen !== "screen-scan");
  if (screen !== "screen-detail") openScan = null;
  window.scrollTo(0, 0);
}

function setPreview(file, img, slot, previousUrl) {
  if (previousUrl) URL.revokeObjectURL(previousUrl);
  if (!file) {
    img.hidden = true;
    img.removeAttribute("src");
    slot.classList.remove("filled");
    return "";
  }
  const url = URL.createObjectURL(file);
  img.src = url;
  img.hidden = false;
  slot.classList.add("filled");
  return url;
}

function pairStatus() {
  const status = $("pair-status");
  const card = $("price-card");
  const both = Boolean(garmentFile && labelFile);
  if (both) {
    status.textContent = "Vêtement et étiquette ajoutés.";
    status.classList.add("ready");
    card.classList.add("lit");
    return;
  }
  status.classList.remove("ready");
  const parts = [];
  if (!garmentFile) parts.push("la photo du vêtement");
  if (!labelFile) parts.push("la photo de l’étiquette");
  status.textContent = `Ajoute encore ${parts.join(" et ")}.`;
  const described = Boolean($("brand").value.trim() || $("category").value || $("label-text").value.trim());
  card.classList.toggle("lit", described);
}

function payload() {
  return {
    title: $("title").value.trim(),
    brand: $("brand").value.trim(),
    category: $("category").value,
    condition,
    label_text: $("label-text").value.trim(),
    buy_price: Math.max(0, Number($("buy").value) || 0),
  };
}

function canEstimate() {
  const data = payload();
  return Boolean((garmentFile && labelFile) || data.brand || data.category || data.label_text || data.title);
}

async function refreshEstimate() {
  if (!canEstimate()) {
    $("price-mid").textContent = "—";
    $("price-range").textContent = "La fourchette apparaît dès que la pièce et l’étiquette sont renseignées.";
    $("price-basis").textContent = "";
    $("price-profit").hidden = true;
    return;
  }
  try {
    const response = await fetch("/api/estimate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload()),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Estimation impossible");
    $("price-mid").textContent = money(data.resale_mid);
    $("price-range").textContent = `Fourchette ${money(data.resale_low)} – ${money(data.resale_high)} · confiance ${data.confidence}`;
    $("price-basis").textContent = data.basis;
    const profit = $("price-profit");
    if (data.buy_price > 0 && data.net_profit !== null) {
      const sign = data.net_profit >= 0 ? "+" : "";
      profit.hidden = false;
      profit.textContent = `Marge estimée ${sign}${moneyExact(data.net_profit)} après achat`;
    } else {
      profit.hidden = true;
    }
  } catch (error) {
    $("price-range").textContent = error.message;
  }
}

function scheduleEstimate() {
  pairStatus();
  clearTimeout(estimateTimer);
  estimateTimer = setTimeout(refreshEstimate, 160);
}

async function photoObjectUrl(path) {
  if (!path) return "";
  if (photoCache.has(path)) return photoCache.get(path);
  const response = await fetch(path, { headers: authHeaders() });
  if (!response.ok) return "";
  const url = URL.createObjectURL(await response.blob());
  photoCache.set(path, url);
  return url;
}

async function loadHistory() {
  const root = $("history-list");
  root.innerHTML = '<div class="empty">Chargement…</div>';
  const q = $("history-search").value.trim();
  try {
    const response = await fetch(`/api/scans?q=${encodeURIComponent(q)}`, { headers: authHeaders() });
    const data = await response.json();
    if (response.status === 401) {
      root.innerHTML = '<div class="empty">Entre ton jeton pour voir l’historique.</div>';
      return;
    }
    if (!response.ok) throw new Error(data.detail || "Historique indisponible");
    historyItems = data.items || [];
    $("history-count").textContent = historyItems.length ? String(historyItems.length) : "";
    if (!historyItems.length) {
      root.innerHTML = '<div class="empty">Aucun objet scanné pour le moment.</div>';
      return;
    }
    root.innerHTML = historyItems.map((item) => `
      <button type="button" class="history-item" data-id="${item.id}">
        ${item.garment_url ? `<img alt="" data-photo="${escapeHtml(item.garment_url)}">` : '<span class="ph">Sans photo</span>'}
        <span><b>${escapeHtml(item.title)}</b><small>${escapeHtml([item.brand, item.size].filter(Boolean).join(" · ") || item.basis || "")}</small></span>
        <span class="amount">${money(item.resale_mid)}</span>
      </button>`).join("");
    for (const img of root.querySelectorAll("img[data-photo]")) {
      photoObjectUrl(img.dataset.photo).then((url) => { if (url) img.src = url; });
    }
  } catch (error) {
    root.innerHTML = `<div class="empty">${escapeHtml(error.message)}</div>`;
  }
}

async function openDetail(id) {
  const item = historyItems.find((entry) => entry.id === id);
  if (!item) return;
  openScan = item;
  $("detail-title").textContent = item.title;
  $("detail-price").textContent = money(item.resale_mid);
  const when = new Date(item.created_at).toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "short" });
  const profit = item.net_profit === null ? "" : ` · marge ${item.net_profit >= 0 ? "+" : ""}${moneyExact(item.net_profit)}`;
  $("detail-meta").textContent = `${item.basis || ""} · fourchette ${money(item.resale_low)} – ${money(item.resale_high)} · ${when}${profit}`;
  $("detail-label-text").textContent = item.label_text ? `Étiquette : ${item.label_text}` : "Aucun texte d’étiquette enregistré.";
  const garment = $("detail-garment");
  const label = $("detail-label");
  garment.hidden = !item.garment_url;
  label.hidden = !item.label_url;
  garment.src = item.garment_url ? await photoObjectUrl(item.garment_url) : "";
  label.src = item.label_url ? await photoObjectUrl(item.label_url) : "";
  show("screen-detail");
}

function resetForm() {
  $("scan-form").reset();
  condition = "bon";
  for (const button of $("conditions").querySelectorAll("button")) {
    button.classList.toggle("on", button.dataset.condition === "bon");
  }
  for (const button of $("chips").querySelectorAll("button")) button.classList.remove("on");
  garmentFile = null;
  labelFile = null;
  garmentUrl = setPreview(null, $("garment-preview"), $("shot-garment"), garmentUrl);
  labelUrl = setPreview(null, $("label-preview"), $("shot-label"), labelUrl);
  $("garment").value = "";
  $("label").value = "";
  scheduleEstimate();
}

$("garment").addEventListener("change", () => {
  garmentFile = $("garment").files[0] || null;
  garmentUrl = setPreview(garmentFile, $("garment-preview"), $("shot-garment"), garmentUrl);
  scheduleEstimate();
  if (garmentFile && labelFile) $("price-card").scrollIntoView({ behavior: "smooth", block: "center" });
});

$("label").addEventListener("change", () => {
  labelFile = $("label").files[0] || null;
  labelUrl = setPreview(labelFile, $("label-preview"), $("shot-label"), labelUrl);
  scheduleEstimate();
  if (garmentFile && labelFile) $("price-card").scrollIntoView({ behavior: "smooth", block: "center" });
});

for (const id of ["brand", "category", "size", "buy", "label-text", "title"]) {
  $(id).addEventListener("input", scheduleEstimate);
}
$("category").addEventListener("change", () => {
  for (const button of $("chips").querySelectorAll("button")) {
    button.classList.toggle("on", button.dataset.category === $("category").value);
  }
  scheduleEstimate();
});

$("chips").addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  $("category").value = button.dataset.category;
  for (const chip of $("chips").querySelectorAll("button")) chip.classList.toggle("on", chip === button);
  scheduleEstimate();
});

$("conditions").addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  condition = button.dataset.condition;
  for (const chip of $("conditions").querySelectorAll("button")) chip.classList.toggle("on", chip === button);
  scheduleEstimate();
});

$("scan-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (adminConfigured && !token()) {
    $("save-status").textContent = "Ajoute ton jeton pour enregistrer l’historique.";
    $("sheet").hidden = false;
    return;
  }
  const body = new FormData();
  const data = payload();
  for (const [key, value] of Object.entries(data)) body.set(key, value);
  if (garmentFile) body.set("garment", garmentFile);
  if (labelFile) body.set("label", labelFile);
  const button = $("save-btn");
  button.disabled = true;
  $("save-status").textContent = "Enregistrement…";
  try {
    const response = await fetch("/api/scans", { method: "POST", headers: authHeaders(), body });
    const saved = await response.json();
    if (response.status === 401) {
      $("save-status").textContent = "Jeton refusé.";
      $("sheet").hidden = false;
      return;
    }
    if (!response.ok) throw new Error(saved.detail || "Enregistrement impossible");
    $("save-status").textContent = `${saved.title} enregistré · ${money(saved.resale_mid)}`;
    resetForm();
    $("save-status").textContent = `${saved.title} enregistré · ${money(saved.resale_mid)}`;
    await loadHistory();
  } catch (error) {
    $("save-status").textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

$("tab-scan").addEventListener("click", () => show("screen-scan"));
$("tab-history").addEventListener("click", async () => {
  show("screen-history");
  await loadHistory();
});
$("history-search").addEventListener("input", () => {
  clearTimeout($("history-search")._timer);
  $("history-search")._timer = setTimeout(loadHistory, 180);
});
$("history-list").addEventListener("click", (event) => {
  const button = event.target.closest("[data-id]");
  if (button) openDetail(Number(button.dataset.id));
});
$("detail-back").addEventListener("click", () => show("screen-history"));
$("detail-delete").addEventListener("click", async () => {
  if (!openScan) return;
  if (!window.confirm("Supprimer ce scan de l’historique ?")) return;
  const response = await fetch(`/api/scans/${openScan.id}`, { method: "DELETE", headers: authHeaders() });
  if (response.status === 401) {
    $("sheet").hidden = false;
    return;
  }
  if (!response.ok) return;
  show("screen-history");
  await loadHistory();
});

$("token-btn").addEventListener("click", () => {
  $("token-input").value = token();
  $("sheet").hidden = false;
  $("token-input").focus();
});
$("token-cancel").addEventListener("click", () => { $("sheet").hidden = true; });
$("token-save").addEventListener("click", () => {
  const value = $("token-input").value.trim();
  if (value) localStorage.setItem(TOKEN_KEY, value);
  else localStorage.removeItem(TOKEN_KEY);
  $("sheet").hidden = true;
  if (!$("screen-history").hidden) loadHistory();
});

fetch("/api/config").then((response) => response.json()).then((config) => {
  adminConfigured = Boolean(config.admin_configured);
}).catch(() => {});

scheduleEstimate();
loadHistory();
