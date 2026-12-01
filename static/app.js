/**
 * CarTruth — Frontend Application Controller
 * Connects all 10 pages to FastAPI REST endpoints with clean error handling.
 */

const API = window.location.origin.startsWith("http") ? window.location.origin : "http://127.0.0.1:8000";

let CATALOG = {};
let MODEL_METRICS = null;
let CURRENT_PAGE = "home";
let CURRENT_LANG = "en";
let USER_ROLE = "BUYER";
let CURRENT_ANALYSIS = null; // { car, result }
let CURRENT_RESULT_TAB = "overview";
let UPLOADED_PHOTOS = [];
let COMPARE_QUEUE = [];

const PAGES = [
  "home",
  "analyze",
  "explore",
  "compare",
  "maintenance",
  "assistant",
  "checklist",
  "reports",
  "about",
  "how-ai-works",
];

// ── Utility Helpers ──────────────────────────────────────────────────────────
function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function fmtINR(n) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return "N/A";
  return "₹" + Number(n).toLocaleString("en-IN");
}

function readStore(k, fallback) {
  try {
    const raw = localStorage.getItem(k);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function writeStore(k, val) {
  try {
    localStorage.setItem(k, JSON.stringify(val));
  } catch {}
}

function showToast(msg, type = "info") {
  const c = document.getElementById("toast-container");
  if (!c) return;
  const styles = {
    success: "bg-emerald-950/95 border-emerald-500/60 text-emerald-100",
    error: "bg-red-950/95 border-red-500/70 text-red-100",
    warning: "bg-amber-950/95 border-amber-500/60 text-amber-100",
    info: "bg-slate-900/95 border-slate-600 text-slate-100",
  };
  const el = document.createElement("div");
  el.className = `toast-enter pointer-events-auto border rounded-xl px-4 py-3 text-xs shadow-xl ${styles[type] || styles.info}`;
  el.textContent = msg;
  c.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

function openModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove("hidden");
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.add("hidden");
}

// ── Navigation, Theme & Language ─────────────────────────────────────────────
function navigateTo(page) {
  if (!PAGES.includes(page)) page = "home";
  CURRENT_PAGE = page;
  PAGES.forEach((p) => {
    const sec = document.getElementById(`page-${p}`);
    if (sec) sec.classList.toggle("hidden", p !== page);
  });
  document.querySelectorAll("[data-page]").forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-page") === page);
  });
  window.scrollTo({ top: 0, behavior: "smooth" });

  if (page === "home") {
    setTimeout(() => {
      if (window.CarTruth3D) {
        window.CarTruth3D.mount("home-3d-viewer", {
          bodyType: "SUV",
          modelLabel: "CarTruth 3D Reality Check Studio",
        });
      }
    }, 60);
  } else if (page === "explore") {
    renderCatalogGrid();
    loadVerifiedGarage();
  } else if (page === "compare") {
    renderCompareSetup();
  } else if (page === "maintenance") {
    runStandaloneMaintenance();
  } else if (page === "checklist") {
    renderChecklist();
  } else if (page === "reports") {
    loadSavedReports();
  } else if (page === "how-ai-works") {
    renderHowAiWorks();
  }
}

function toggleMobileNav(forceClose = false) {
  const el = document.getElementById("mobile-nav");
  if (!el) return;
  if (forceClose) el.classList.add("hidden");
  else el.classList.toggle("hidden");
}

function toggleTheme() {
  const html = document.documentElement;
  const isLight = html.classList.toggle("light");
  html.classList.toggle("dark", !isLight);
  document.getElementById("theme-toggle-btn").textContent = isLight ? "🌙 Dark" : "☀️ Light";
  writeStore("cartruth_theme", isLight ? "light" : "dark");
}

function toggleLanguage() {
  CURRENT_LANG = CURRENT_LANG === "en" ? "hi" : "en";
  document.getElementById("lang-toggle-btn").textContent = CURRENT_LANG === "hi" ? "हिं (Active)" : "EN | हिं";
  showToast(CURRENT_LANG === "hi" ? "Hindi explanation mode enabled" : "English explanation mode enabled", "info");
  if (CURRENT_ANALYSIS) {
    renderAnalysisResults(CURRENT_ANALYSIS.car, CURRENT_ANALYSIS.result);
  }
}

function toggleUserRole() {
  USER_ROLE = USER_ROLE === "BUYER" ? "SELLER" : "BUYER";
  document.getElementById("role-toggle-btn").textContent = `Mode: ${USER_ROLE}`;
  const badge = document.getElementById("form-mode-badge");
  if (badge) badge.textContent = USER_ROLE === "SELLER" ? "SELLER DISCLOSURE" : "BUYER AUDIT";
  showToast(`Switched to ${USER_ROLE} Mode`, "info");
  if (CURRENT_PAGE === "explore") loadVerifiedGarage();
}

// ── Initialization ───────────────────────────────────────────────────────────
async function initApp() {
  const savedTheme = readStore("cartruth_theme", "dark");
  if (savedTheme === "light") {
    document.documentElement.classList.add("light");
    document.documentElement.classList.remove("dark");
    document.getElementById("theme-toggle-btn").textContent = "🌙 Dark";
  }

  try {
    const [catRes, metricsRes] = await Promise.all([
      fetch(`${API}/api/catalog`),
      fetch(`${API}/api/model-metrics`),
    ]);
    if (catRes.ok) CATALOG = await catRes.json();
    if (metricsRes.ok) MODEL_METRICS = await metricsRes.json();
  } catch (err) {
    showToast("Backend unreachable — start server with uvicorn main:app", "error");
  }

  populateAnalyzeDropdowns();
  populateFilterDropdowns();
  populateMaintenanceCalculatorModels();
  updateBookingsCounter();

  if (MODEL_METRICS && MODEL_METRICS.model_comparison && MODEL_METRICS.model_comparison.length) {
    const best = MODEL_METRICS.model_comparison[0];
    const r2El = document.getElementById("home-stat-r2");
    if (r2El) r2El.textContent = best.test_r2.toFixed(3);
  }
  const mCountEl = document.getElementById("home-stat-models");
  if (mCountEl) mCountEl.textContent = Object.keys(CATALOG).length;

  // Initialize default compare queue with 2 sensible presets
  COMPARE_QUEUE = [
    { model: "Maruti Swift", variant: "ZXi", year: 2021, registration_year: 2021, fuel: "Petrol", transmission: "Manual", odometer_km: 35000, owners: 1, city: "Chandigarh", asking_price: 460000, exterior_condition: "Good", interior_condition: "Good", accidents: 0, service_history_status: "Full", insurance_status: "Valid", seller_type: "Individual", reg_number: "PB08AB1234" },
    { model: "Tata Nexon", variant: "Creative", year: 2021, registration_year: 2021, fuel: "Petrol", transmission: "Manual", odometer_km: 29000, owners: 1, city: "Chandigarh", asking_price: 690000, exterior_condition: "Good", interior_condition: "Good", accidents: 0, service_history_status: "Full", insurance_status: "Valid", seller_type: "Individual", reg_number: "CH01AB4521" },
  ];

  // Mount Home 3D Studio
  setTimeout(() => {
    if (window.CarTruth3D) {
      window.CarTruth3D.mount("home-3d-viewer", {
        bodyType: "SUV",
        modelLabel: "CarTruth 3D Reality Check Studio",
      });
    }
  }, 150);

  // Pre-run Clean Swift analysis silently so tabs are populated if user navigates directly
  await loadPresetAndAnalyze("clean_swift", true);
}

// ── Dependent Dropdowns: Manufacturer -> Model -> Year -> Variant -> Fuel -> Transmission ──
function populateAnalyzeDropdowns() {
  const mfgSel = document.getElementById("inp-manufacturer");
  if (!mfgSel) return;
  const mfgs = Array.from(new Set(Object.values(CATALOG).map((c) => c.manufacturer))).sort();
  mfgSel.innerHTML =
    mfgs.map((m) => `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`).join("") +
    `<option value="__UNSUPPORTED__">Other / Unsupported Brand</option>`;
  mfgSel.value = "Maruti Suzuki";
  onManufacturerChange();
}

function onManufacturerChange() {
  const mfg = document.getElementById("inp-manufacturer").value;
  const modelSel = document.getElementById("inp-model");
  if (mfg === "__UNSUPPORTED__") {
    modelSel.innerHTML = `<option value="Vintage Import Custom">Vintage Import Custom (Unsupported)</option>`;
    document.getElementById("inp-year").innerHTML = `<option value="2018">2018</option>`;
    document.getElementById("inp-variant").innerHTML = `<option value="Custom">Custom</option>`;
    document.getElementById("inp-fuel").innerHTML = `<option value="Petrol">Petrol</option>`;
    document.getElementById("inp-transmission").innerHTML = `<option value="Manual">Manual</option>`;
    return;
  }

  const models = Object.keys(CATALOG).filter((k) => CATALOG[k].manufacturer === mfg);
  modelSel.innerHTML = models
    .map((k) => `<option value="${escapeHtml(k)}">${escapeHtml(CATALOG[k].model)}</option>`)
    .join("");
  onModelChange();
}

function onModelChange() {
  const modelKey = document.getElementById("inp-model").value;
  const entry = CATALOG[modelKey];
  if (!entry) return;

  const ySel = document.getElementById("inp-year");
  const years = [];
  for (let y = entry.year_max; y >= entry.year_min; y--) years.push(y);
  ySel.innerHTML = years.map((y) => `<option value="${y}">${y}</option>`).join("");
  document.getElementById("inp-reg-year").value = years[0];
  onYearChange();
}

function onYearChange() {
  const modelKey = document.getElementById("inp-model").value;
  const year = parseInt(document.getElementById("inp-year").value);
  const regEl = document.getElementById("inp-reg-year");
  if (regEl && (!regEl.value || parseInt(regEl.value) < year)) regEl.value = year;

  const entry = CATALOG[modelKey];
  if (!entry) return;

  const matchingVariants = (entry.variants || []).filter((v) => year >= v.year_min && year <= v.year_max);
  const list = matchingVariants.length ? matchingVariants : entry.variants || [];
  const varSel = document.getElementById("inp-variant");
  varSel.innerHTML = list.map((v) => `<option value="${escapeHtml(v.name)}">${escapeHtml(v.name)} (${v.fuel} ${v.transmission})</option>`).join("");
  onVariantChange();
}

function onVariantChange() {
  const modelKey = document.getElementById("inp-model").value;
  const varName = document.getElementById("inp-variant").value;
  const entry = CATALOG[modelKey];
  if (!entry) return;

  const variantObj = (entry.variants || []).find((v) => v.name === varName);
  const fuelSel = document.getElementById("inp-fuel");
  const transSel = document.getElementById("inp-transmission");

  fuelSel.innerHTML = entry.allowed_fuels.map((f) => `<option value="${escapeHtml(f)}">${escapeHtml(f)}</option>`).join("");
  transSel.innerHTML = entry.allowed_transmissions.map((t) => `<option value="${escapeHtml(t)}">${escapeHtml(t)}</option>`).join("");

  if (variantObj) {
    fuelSel.value = variantObj.fuel;
    transSel.value = variantObj.transmission;
    document.getElementById("inp-cc").value = variantObj.engine_cc;
  } else {
    document.getElementById("inp-cc").value = entry.engine_cc;
  }
}

// ── Photo Compression ────────────────────────────────────────────────────────
function handlePhotoUpload(event) {
  const files = Array.from(event.target.files || []).slice(0, 4);
  if (!files.length) return;
  UPLOADED_PHOTOS = [];
  let loaded = 0;
  files.forEach((file) => {
    const reader = new FileReader();
    reader.onload = (e) => {
      const img = new Image();
      img.onload = () => {
        const canvas = document.createElement("canvas");
        const scale = Math.min(1, 1000 / img.width);
        canvas.width = Math.round(img.width * scale);
        canvas.height = Math.round(img.height * scale);
        canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
        UPLOADED_PHOTOS.push(canvas.toDataURL("image/jpeg", 0.84));
        loaded++;
        if (loaded === files.length) {
          document.getElementById("photo-count-label").textContent = `${UPLOADED_PHOTOS.length} photo(s) attached`;
          showToast(`${UPLOADED_PHOTOS.length} photo(s) attached`, "success");
        }
      };
      img.src = e.target.result;
    };
    reader.readAsDataURL(file);
  });
}

// ── 1-Click Judge Demo Scenarios ─────────────────────────────────────────────
async function loadPresetAndAnalyze(key, silent = false) {
  const presets = {
    clean_swift: {
      mfg: "Maruti Suzuki", model: "Maruti Swift", year: 2021, regYear: 2021, variant: "ZXi",
      fuel: "Petrol", trans: "Manual", cc: 1197, km: 35000, owners: 1, city: "Chandigarh",
      ext: "Good", int: "Good", acc: "0", svc: "Full", ins: "Valid", seller: "Individual",
      price: 460000, reg: "PB08AB1234", desc: "Single owner, clean city driven car with authorized service records",
    },
    fake_swift: {
      mfg: "Maruti Suzuki", model: "Maruti Swift", year: 2019, regYear: 2019, variant: "VXi",
      fuel: "Petrol", trans: "Manual", cc: 1197, km: 40000, owners: 1, city: "Delhi",
      ext: "Good", int: "Good", acc: "0", svc: "Full", ins: "Valid", seller: "Dealer",
      price: 360000, reg: "PB08AB1234", desc: "Sports edition with V8 engine and panoramic Sunroof",
    },
    stolen_i20: {
      mfg: "Hyundai", model: "Hyundai i20", year: 2020, regYear: 2020, variant: "Sportz",
      fuel: "Petrol", trans: "Manual", cc: 1197, km: 32000, owners: 1, city: "Delhi",
      ext: "Good", int: "Good", acc: "0", svc: "Missing", ins: "Expired", seller: "Individual",
      price: 480000, reg: "DL01XY9999", desc: "Urgent sale, cash only deal",
    },
    risky_ford: {
      mfg: "Ford", model: "Ford EcoSport", year: 2017, regYear: 2017, variant: "Titanium Diesel",
      fuel: "Diesel", trans: "Manual", cc: 1498, km: 58000, owners: 3, city: "Pune",
      ext: "Fair", int: "Good", acc: "1", svc: "Partial", ins: "Valid", seller: "Dealer",
      price: 290000, reg: "MH12CD5678", desc: "Good condition family compact SUV",
    },
    luxury_bmw: {
      mfg: "BMW", model: "BMW 3 Series", year: 2016, regYear: 2016, variant: "320d Luxury Line",
      fuel: "Diesel", trans: "Automatic", cc: 1995, km: 82000, owners: 2, city: "Delhi",
      ext: "Good", int: "Good", acc: "0", svc: "Partial", ins: "Valid", seller: "Dealer",
      price: 950000, reg: "HR26DK8888", desc: "Executive luxury sedan at budget price",
    },
    cheap_creta: {
      mfg: "Hyundai", model: "Hyundai Creta", year: 2018, regYear: 2018, variant: "SX CRDi",
      fuel: "Diesel", trans: "Manual", cc: 1493, km: 22000, owners: 3, city: "Delhi",
      ext: "Fair", int: "Fair", acc: "1", svc: "Missing", ins: "Expired", seller: "Dealer",
      price: 420000, reg: "DL3CAB5678", desc: "Very low running doctor driven car urgent sale",
    },
    unsupported_test: {
      mfg: "__UNSUPPORTED__", model: "Vintage Import Custom", year: 2018, regYear: 2018, variant: "Custom",
      fuel: "Petrol", trans: "Manual", cc: 1800, km: 45000, owners: 2, city: "Mumbai",
      ext: "Good", int: "Good", acc: "unknown", svc: "Unknown", ins: "Unknown", seller: "Unknown",
      price: 750000, reg: "MH01ZZ0001", desc: "Rare import model outside standard Indian catalog",
    },
  };

  const p = presets[key];
  if (!p) return;

  if (!silent) navigateTo("analyze");

  document.getElementById("inp-manufacturer").value = p.mfg;
  onManufacturerChange();
  document.getElementById("inp-model").value = p.model;
  if (p.mfg !== "__UNSUPPORTED__") {
    onModelChange();
    document.getElementById("inp-year").value = p.year;
    onYearChange();
    if (Array.from(document.getElementById("inp-variant").options).some((o) => o.value === p.variant)) {
      document.getElementById("inp-variant").value = p.variant;
      onVariantChange();
    }
  }
  document.getElementById("inp-reg-year").value = p.regYear;
  document.getElementById("inp-fuel").value = p.fuel;
  document.getElementById("inp-transmission").value = p.trans;
  document.getElementById("inp-cc").value = p.cc;
  document.getElementById("inp-km").value = p.km;
  document.getElementById("inp-owners").value = p.owners;
  document.getElementById("inp-city").value = p.city;
  document.getElementById("inp-ext").value = p.ext;
  document.getElementById("inp-int").value = p.int;
  document.getElementById("inp-accidents").value = p.acc;
  document.getElementById("inp-service").value = p.svc;
  document.getElementById("inp-insurance").value = p.ins;
  document.getElementById("inp-seller").value = p.seller;
  document.getElementById("inp-price").value = p.price;
  document.getElementById("inp-reg").value = p.reg;
  document.getElementById("inp-desc").value = p.desc;

  await submitAnalysis(false, silent);
}

function collectAnalysisPayload() {
  const accVal = document.getElementById("inp-accidents").value;
  return {
    reg_number: document.getElementById("inp-reg").value.trim().toUpperCase(),
    model: document.getElementById("inp-model").value,
    variant: document.getElementById("inp-variant").value,
    year: parseInt(document.getElementById("inp-year").value),
    registration_year: parseInt(document.getElementById("inp-reg-year").value),
    fuel: document.getElementById("inp-fuel").value,
    transmission: document.getElementById("inp-transmission").value,
    engine_cc: parseInt(document.getElementById("inp-cc").value) || null,
    odometer_km: parseInt(document.getElementById("inp-km").value),
    owners: parseInt(document.getElementById("inp-owners").value),
    city: document.getElementById("inp-city").value,
    exterior_condition: document.getElementById("inp-ext").value,
    interior_condition: document.getElementById("inp-int").value,
    accidents: accVal === "unknown" ? null : parseInt(accVal),
    service_history_status: document.getElementById("inp-service").value,
    insurance_status: document.getElementById("inp-insurance").value,
    seller_type: document.getElementById("inp-seller").value,
    asking_price: parseInt(document.getElementById("inp-price").value),
    annual_km: 12000,
    description: document.getElementById("inp-desc").value.trim(),
    service_history: [],
  };
}

async function submitAnalysis(publishToGarage, silent = false) {
  const payload = collectAnalysisPayload();
  const container = document.getElementById("analysis-results-container");
  if (!silent && container) {
    container.innerHTML = `<div class="ct-surface rounded-3xl p-10 text-center text-sm ct-text-muted">Running ML valuation, 13-rule risk detector & 5-year TCO projection...</div>`;
  }

  try {
    const endpoint = publishToGarage ? `${API}/api/cars` : `${API}/api/analyze`;
    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      const msg = err.detail ? JSON.stringify(err.detail) : "Validation failed";
      if (!silent) showToast(msg, "error");
      return;
    }

    const data = await res.json();
    const result = publishToGarage ? data.report : data;
    CURRENT_ANALYSIS = { car: payload, result };
    if (UPLOADED_PHOTOS.length && payload.reg_number) {
      const map = readStore("cartruth_car_photos", {});
      map[payload.reg_number] = UPLOADED_PHOTOS;
      writeStore("cartruth_car_photos", map);
    }

    if (publishToGarage) {
      if (data.published) {
        showToast("Vehicle verified & published to Verified Garage!", "success");
        loadVerifiedGarage();
      } else {
        showToast("Publication blocked due to spec or legal violation.", "error");
      }
    }

    const badge = document.getElementById("assistant-context-badge");
    if (badge) badge.textContent = `Loaded: ${payload.year} ${payload.model} (${fmtINR(payload.asking_price)})`;

    renderAnalysisResults(payload, result);
  } catch (err) {
    if (!silent) showToast("Error connecting to CarTruth backend.", "error");
  }
}

// ── Render Analysis Results (Progressive Disclosure) ─────────────────────────
function switchResultTab(tab) {
  CURRENT_RESULT_TAB = tab;
  if (CURRENT_ANALYSIS) renderAnalysisResults(CURRENT_ANALYSIS.car, CURRENT_ANALYSIS.result);
}

function renderAnalysisResults(car, res) {
  const container = document.getElementById("analysis-results-container");
  if (!container) return;

  if (res.blocked) {
    container.innerHTML = `
      <div class="ct-surface rounded-3xl p-6 sm:p-8 border-2 border-red-500/70 space-y-4">
        <div class="flex items-center justify-between gap-2">
          <span class="px-3 py-1 rounded-full bg-red-600 text-white text-xs font-mono-code font-bold">BLOCKED — CRITICAL VALIDATION ALERT</span>
          <span class="text-xs font-mono-code text-red-400">${escapeHtml(car.reg_number || "NO RC")}</span>
        </div>
        <h3 class="font-display text-2xl font-bold">${car.year} ${escapeHtml(car.model)}</h3>
        <ul class="space-y-2 text-sm text-red-300">
          ${(res.block_reasons || []).map((r) => `<li>✕ ${escapeHtml(r)}</li>`).join("")}
        </ul>
        <div class="ct-surface-alt rounded-xl p-4 text-xs ct-text-secondary">
          CarTruth halted this transaction check because of impossible OEM specifications or a critical NCRB stolen vehicle alert in our demo registry. Do not pay any deposit.
        </div>
      </div>`;
    return;
  }

  const val = res.valuation || {};
  const risk = res.risk_assessment || {};
  const maint = res.maintenance || {};
  const neg = res.negotiation || {};
  const cmp = res.market_comparisons || {};
  const h1 = (maint.horizons && maint.horizons["1_year"]) || { total_maintenance_range: [0, 0] };
  const isHi = CURRENT_LANG === "hi";

  const score = risk.risk_score ?? 75;
  const scoreColor = score >= 85 ? "text-emerald-400" : score >= 70 ? "ct-accent-text" : score >= 50 ? "text-amber-400" : "text-red-400";
  const summaryText = isHi && res.human_summary_hi ? res.human_summary_hi : res.human_summary;

  // Primary Executive Summary Cards
  const headerHtml = `
    <div class="ct-surface rounded-3xl p-5 sm:p-6 space-y-5">
      <div class="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800/40 pb-4">
        <div>
          <span class="text-[11px] font-mono-code ct-accent-text font-bold">${escapeHtml(res.verdict)}</span>
          <h3 class="font-display text-2xl font-bold mt-0.5">${car.year} ${escapeHtml(car.model)} <span class="text-sm font-normal ct-text-muted">• ${escapeHtml(car.variant || "")} • ${escapeHtml(car.fuel)} • ${escapeHtml(car.transmission)}</span></h3>
          <p class="text-xs ct-text-muted mt-0.5">${Number(car.odometer_km).toLocaleString("en-IN")} km • ${car.owners} owner(s) • ${escapeHtml(car.city)}</p>
        </div>
        <div class="flex flex-wrap gap-2 no-print">
          <button onclick="saveCurrentReport()" class="ct-btn-secondary px-3 py-1.5 rounded-lg text-xs">Save Report</button>
          <button onclick="addCurrentToCompare()" class="ct-btn-secondary px-3 py-1.5 rounded-lg text-xs">+ Compare</button>
          <button onclick="window.print()" class="ct-btn-secondary px-3 py-1.5 rounded-lg text-xs">Print PDF</button>
        </div>
      </div>

      <!-- 4 Mandatory Headline Metrics -->
      <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div class="ct-surface-alt rounded-2xl p-3.5">
          <span class="text-[10px] font-mono-code ct-text-muted uppercase block">Fair Market Value</span>
          <span class="font-display text-lg font-bold ct-accent-text">${val.supported ? fmtINR(val.estimated_fair_price) : "Insufficient Data"}</span>
          <span class="block text-[11px] ct-text-muted mt-0.5">${val.supported ? `${fmtINR(val.fair_range_low)} – ${fmtINR(val.fair_range_high)}` : escapeHtml(val.confidence)}</span>
        </div>
        <div class="ct-surface-alt rounded-2xl p-3.5">
          <span class="text-[10px] font-mono-code ct-text-muted uppercase block">Asking Assessment</span>
          <span class="font-display text-lg font-bold">${fmtINR(car.asking_price)}</span>
          <span class="block text-[11px] ct-text-muted mt-0.5">${val.supported ? `${val.price_diff_pct > 0 ? "+" : ""}${val.price_diff_pct}% vs ML mid` : "Unverified"}</span>
        </div>
        <div class="ct-surface-alt rounded-2xl p-3.5">
          <span class="text-[10px] font-mono-code ct-text-muted uppercase block">Risk Score (Heuristic)</span>
          <span class="font-display text-lg font-bold ${scoreColor}">${score}/100</span>
          <span class="block text-[11px] ct-text-muted mt-0.5">${escapeHtml(risk.risk_category)}</span>
        </div>
        <div class="ct-surface-alt rounded-2xl p-3.5">
          <span class="text-[10px] font-mono-code ct-text-muted uppercase block">Est. Year-1 Upkeep</span>
          <span class="font-display text-lg font-bold text-amber-400">${fmtINR(h1.total_maintenance_range[0])}–${fmtINR(h1.total_maintenance_range[1])}</span>
          <span class="block text-[11px] ct-text-muted mt-0.5">${risk.flags.length} flag(s) • ${risk.unknown_factors.length} unknown(s)</span>
        </div>
      </div>

      <!-- Plain-Language Recommendation -->
      <div class="ct-surface-alt rounded-2xl p-4 space-y-2">
        <div class="flex items-center justify-between text-xs">
          <span class="font-mono-code font-bold ct-accent-text uppercase">Plain-Language Reality Check (${isHi ? "हिन्दी" : "English"})</span>
          <button onclick="navigateTo('assistant')" class="ct-accent-text hover:underline text-xs font-semibold no-print">Ask AI Assistant →</button>
        </div>
        <p class="text-sm leading-relaxed ct-text-secondary">${escapeHtml(summaryText)}</p>
      </div>

      <!-- Progressive Disclosure Tabs -->
      <div class="flex flex-wrap gap-2 pt-1 no-print">
        <button onclick="switchResultTab('overview')" class="${CURRENT_RESULT_TAB === 'overview' ? 'ct-btn-primary' : 'ct-btn-secondary'} px-3.5 py-2 rounded-xl text-xs">Overview & Price Drivers</button>
        <button onclick="switchResultTab('risk')" class="${CURRENT_RESULT_TAB === 'risk' ? 'ct-btn-primary' : 'ct-btn-secondary'} px-3.5 py-2 rounded-xl text-xs">Red Flags (${risk.flags.length}) & Score Breakdown</button>
        <button onclick="switchResultTab('maintenance')" class="${CURRENT_RESULT_TAB === 'maintenance' ? 'ct-btn-primary' : 'ct-btn-secondary'} px-3.5 py-2 rounded-xl text-xs">1/3/5-Yr Maintenance & TCO</button>
        <button onclick="switchResultTab('negotiation')" class="${CURRENT_RESULT_TAB === 'negotiation' ? 'ct-btn-primary' : 'ct-btn-secondary'} px-3.5 py-2 rounded-xl text-xs">Market & Negotiation</button>
      </div>
    </div>`;

  let tabBody = "";

  if (CURRENT_RESULT_TAB === "overview") {
    const photos = (readStore("cartruth_car_photos", {})[car.reg_number] || UPLOADED_PHOTOS || []);
    const visualHtml = photos.length
      ? `<img src="${photos[0]}" alt="Uploaded vehicle" class="w-full h-56 object-cover rounded-2xl border border-slate-700/50" />`
      : `<div id="result-3d-viewer"></div>`;

    const driversHtml = (val.price_drivers || []).length
      ? val.price_drivers
          .map(
            (d) => `
          <div class="ct-surface-alt rounded-xl p-3 flex items-start justify-between gap-3 text-xs">
            <div>
              <span class="font-bold block">${escapeHtml(d.factor)}</span>
              <span class="ct-text-muted">${escapeHtml(d.explanation)}</span>
            </div>
            <span class="font-mono-code font-bold shrink-0 ${d.impact_inr >= 0 ? "text-emerald-400" : "text-amber-400"}">
              ${d.impact_inr >= 0 ? "+" : ""}${fmtINR(d.impact_inr)}
            </span>
          </div>`
          )
          .join("")
      : `<p class="text-xs ct-text-muted">No ML price drivers available (vehicle outside trained coverage).</p>`;

    // SVG Price Comparison Chart
    let chartHtml = "";
    if (val.supported) {
      const maxVal = Math.max(car.asking_price, val.fair_range_high, val.estimated_fair_price) * 1.15;
      const wAsk = Math.round((car.asking_price / maxVal) * 100);
      const wFair = Math.round((val.estimated_fair_price / maxVal) * 100);
      const wNeg = neg.available ? Math.round((neg.suggested_range_inr[1] / maxVal) * 100) : wFair;
      chartHtml = `
        <div class="ct-surface-alt rounded-2xl p-4 space-y-3 text-xs">
          <div class="flex justify-between items-center">
            <span class="font-mono-code font-bold uppercase">Price Comparison Chart</span>
            <span class="ct-text-muted">Confidence: <b>${escapeHtml(val.confidence)}</b> (±${val.uncertainty_pct}%)</span>
          </div>
          <div class="space-y-2.5">
            <div>
              <div class="flex justify-between mb-1"><span>Seller Asking Price</span><b class="font-mono-code">${fmtINR(car.asking_price)}</b></div>
              <div class="w-full h-2.5 rounded-full bg-slate-800"><div class="h-full rounded-full bg-amber-400" style="width:${wAsk}%"></div></div>
            </div>
            <div>
              <div class="flex justify-between mb-1"><span>ML Estimated Fair Market Value</span><b class="font-mono-code ct-accent-text">${fmtINR(val.estimated_fair_price)}</b></div>
              <div class="w-full h-2.5 rounded-full bg-slate-800"><div class="h-full rounded-full" style="background:var(--accent); width:${wFair}%"></div></div>
            </div>
            <div>
              <div class="flex justify-between mb-1"><span>Target Negotiation Ceiling</span><b class="font-mono-code text-emerald-400">${neg.available ? fmtINR(neg.suggested_range_inr[1]) : "N/A"}</b></div>
              <div class="w-full h-2.5 rounded-full bg-slate-800"><div class="h-full rounded-full bg-emerald-400" style="width:${wNeg}%"></div></div>
            </div>
          </div>
          <p class="text-[11px] ct-text-muted">${escapeHtml(val.confidence_reason)} Dataset freshness: ${escapeHtml(val.dataset_freshness)}.</p>
        </div>`;
    } else {
      chartHtml = `
        <div class="ct-surface-alt rounded-2xl p-4 border border-amber-500/40 text-xs text-amber-300">
          <strong>Insufficient Data Notice:</strong> ${escapeHtml(val.confidence_reason)}
        </div>`;
    }

    tabBody = `
      <div class="ct-surface rounded-3xl p-5 sm:p-6 space-y-5">
        ${visualHtml}
        ${chartHtml}
        <div class="space-y-2">
          <h4 class="font-display font-bold text-sm">Factors Influencing Price Prediction</h4>
          <div class="space-y-2">${driversHtml}</div>
        </div>
        <div class="ct-surface-alt rounded-2xl p-4 text-xs space-y-1">
          <span class="font-mono-code font-bold uppercase ct-text-muted block">Data Provenance & Transparency</span>
          <p class="ct-text-secondary"><strong>ML Model:</strong> ${escapeHtml(res.data_provenance.ml_prediction)}</p>
          <p class="ct-text-secondary"><strong>VAHAN / NCRB Check:</strong> ${escapeHtml(res.vahan_sandbox.disclaimer)}</p>
        </div>
      </div>`;
  } else if (CURRENT_RESULT_TAB === "risk") {
    const breakdownHtml = (risk.factor_breakdown || [])
      .map((b) => {
        const pct = Math.round((b.score / b.max_score) * 100);
        return `
          <div class="space-y-1 text-xs">
            <div class="flex justify-between">
              <span class="font-semibold">${escapeHtml(b.factor)}</span>
              <span class="font-mono-code font-bold">${b.score} / ${b.max_score}</span>
            </div>
            <div class="w-full h-2 rounded-full bg-slate-800 overflow-hidden">
              <div class="h-full rounded-full" style="background:var(--accent); width:${pct}%"></div>
            </div>
            <p class="text-[11px] ct-text-muted">${escapeHtml(b.note)}</p>
          </div>`;
      })
      .join("");

    const flagsHtml = risk.flags.length
      ? risk.flags
          .map((f) => {
            const sevColors = {
              CRITICAL: "border-red-500 bg-red-500/10 text-red-300",
              HIGH: "border-orange-500/60 bg-orange-500/10 text-orange-300",
              MODERATE: "border-amber-500/50 bg-amber-500/10 text-amber-300",
              LOW: "border-sky-500/40 bg-sky-500/10 text-sky-300",
            };
            return `
              <div class="rounded-2xl border p-4 space-y-2 text-xs ${sevColors[f.severity_level] || sevColors.MODERATE}">
                <div class="flex items-center justify-between gap-2">
                  <span class="font-bold text-sm">${escapeHtml(isHi && f.title_hi ? f.title_hi : f.title)}</span>
                  <span class="px-2 py-0.5 rounded font-mono-code text-[10px] font-bold border border-current">${escapeHtml(f.severity_level)} RISK</span>
                </div>
                <p class="ct-text-secondary"><strong>1. What appears unusual:</strong> ${escapeHtml(isHi && f.what_unusual_hi ? f.what_unusual_hi : f.what_unusual)}</p>
                <p class="ct-text-secondary"><strong>2. Why it matters:</strong> ${escapeHtml(f.why_matters)}</p>
                <p class="ct-text-muted"><strong>3. Supporting info:</strong> ${escapeHtml(f.supporting_evidence)}</p>
                <p class="ct-text-secondary"><strong>4. What to verify:</strong> ${escapeHtml(f.what_to_verify)}</p>
                <p class="ct-text-primary"><strong>5. Recommended action:</strong> ${escapeHtml(f.recommended_action)}</p>
              </div>`;
          })
          .join("")
      : `<div class="rounded-2xl p-4 bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300">No rule-based red flags detected from the provided inputs. Continue with standard physical & Parivahan verification.</div>`;

    const unknownHtml = risk.unknown_factors.length
      ? `<div class="ct-surface-alt rounded-2xl p-4 border border-slate-700/60 text-xs space-y-1">
           <span class="font-mono-code font-bold text-amber-300 uppercase">Unknown / Unverified Information (Treated as Uncertainty, Not Fraud)</span>
           <ul class="list-disc list-inside ct-text-secondary">${risk.unknown_factors.map((u) => `<li>${escapeHtml(u)}</li>`).join("")}</ul>
         </div>`
      : "";

    tabBody = `
      <div class="ct-surface rounded-3xl p-5 sm:p-6 space-y-5">
        <div class="space-y-3">
          <div class="flex items-center justify-between">
            <h4 class="font-display font-bold text-base">CarTruth Risk Score Breakdown (${score}/100)</h4>
            <span class="text-xs font-mono-code ct-text-muted">${escapeHtml(risk.risk_category)}</span>
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">${breakdownHtml}</div>
          <p class="text-[11px] ct-text-muted">${escapeHtml(risk.methodology_disclaimer)}</p>
        </div>
        ${unknownHtml}
        <div class="space-y-3">
          <h4 class="font-display font-bold text-base">Explainable Red Flags (${risk.flags.length})</h4>
          ${flagsHtml}
        </div>
      </div>`;
  } else if (CURRENT_RESULT_TAB === "maintenance") {
    tabBody = renderMaintenancePanelHTML(maint, "result-annual-km-slider", "recalcResultMaintenance()");
  } else if (CURRENT_RESULT_TAB === "negotiation") {
    const listingsHtml = (cmp.listings || []).length
      ? cmp.listings
          .map(
            (m) => `
            <div class="ct-surface-alt rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3 text-xs">
              <div>
                <span class="text-[10px] font-mono-code ct-text-muted">${escapeHtml(m.source_platform)} • Collected ${escapeHtml(m.collected_date)}</span>
                <h5 class="font-bold text-sm">${m.manufacturing_year} ${escapeHtml(m.manufacturer)} ${escapeHtml(m.model)} ${escapeHtml(m.variant)}</h5>
                <p class="ct-text-muted">${Number(m.km_driven).toLocaleString("en-IN")} km • ${escapeHtml(m.fuel_type)} • ${escapeHtml(m.transmission)} • ${escapeHtml(m.location)}</p>
                <span class="text-[10px] text-amber-400">${escapeHtml(m.price_type)}</span>
              </div>
              <div class="text-right">
                <span class="font-display font-bold text-base ct-accent-text block">${fmtINR(m.listing_price_inr)}</span>
                <a href="${escapeHtml(m.source_url)}" target="_blank" rel="noopener noreferrer" class="text-[11px] underline ct-text-muted">View Marketplace ↗</a>
              </div>
            </div>`
          )
          .join("")
      : `<p class="text-xs ct-text-muted">No sample comparable listings found for this model.</p>`;

    const negHtml = neg.available
      ? `
        <div class="grid grid-cols-3 gap-3 text-center text-xs">
          <div class="ct-surface-alt rounded-2xl p-3">
            <span class="block ct-text-muted text-[10px] font-mono-code">OPENING OFFER</span>
            <span class="font-display font-bold text-base text-emerald-400">${fmtINR(neg.opening_offer_inr)}</span>
          </div>
          <div class="ct-surface-alt rounded-2xl p-3">
            <span class="block ct-text-muted text-[10px] font-mono-code">TARGET RANGE</span>
            <span class="font-display font-bold text-base ct-accent-text">${fmtINR(neg.suggested_range_inr[0])}–${fmtINR(neg.suggested_range_inr[1])}</span>
          </div>
          <div class="ct-surface-alt rounded-2xl p-3">
            <span class="block ct-text-muted text-[10px] font-mono-code">MAX RECOMMENDED</span>
            <span class="font-display font-bold text-base">${fmtINR(neg.max_recommended_price_inr)}</span>
          </div>
        </div>
        <div class="ct-surface-alt rounded-2xl p-4 space-y-2 text-xs">
          <span class="font-bold block">Questions to Ask the Seller:</span>
          <ul class="list-disc list-inside ct-text-secondary space-y-1">${neg.questions_for_seller.map((q) => `<li>${escapeHtml(q)}</li>`).join("")}</ul>
        </div>
        <div class="ct-surface-alt rounded-2xl p-4 space-y-2 text-xs">
          <div class="flex items-center justify-between">
            <span class="font-bold">Polite Buyer Message (${isHi ? "हिन्दी" : "English"})</span>
            <button onclick="copySellerMessage()" class="ct-btn-secondary px-2.5 py-1 rounded-lg text-[11px]">Copy Message</button>
          </div>
          <p id="seller-msg-text" class="ct-text-secondary leading-relaxed">${escapeHtml(isHi ? neg.message_to_seller_hi : neg.message_to_seller_en)}</p>
        </div>`
      : `<p class="text-xs ct-text-muted">${escapeHtml(neg.reason || "Negotiation guidance unavailable.")}</p>`;

    tabBody = `
      <div class="ct-surface rounded-3xl p-5 sm:p-6 space-y-5">
        <div class="space-y-3">
          <h4 class="font-display font-bold text-base">Smart Negotiation Assistant</h4>
          ${negHtml}
        </div>
        <div class="ct-surface-alt rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3 border border-emerald-500/30">
          <div class="text-xs">
            <strong class="block text-sm">Hold Vehicle with Refundable ₹2,000 Sandbox Escrow</strong>
            <span class="ct-text-muted">Simulated token hold—never pay unverified cash deposits before test drive.</span>
          </div>
          <button onclick="openEscrowModalForCurrent()" class="ct-btn-primary px-4 py-2.5 rounded-xl text-xs">Hold Car (₹2,000 Sandbox)</button>
        </div>
        <div class="space-y-3">
          <div>
            <h4 class="font-display font-bold text-base">${escapeHtml(cmp.data_label || "Comparable Market Listings")}</h4>
            <p class="text-[11px] ct-text-muted">${escapeHtml(cmp.limitation_note || "")}</p>
          </div>
          <div class="space-y-2.5">${listingsHtml}</div>
        </div>
      </div>`;
  }

  container.innerHTML = headerHtml + tabBody;

  if (CURRENT_RESULT_TAB === "overview" && document.getElementById("result-3d-viewer") && window.CarTruth3D) {
    const cat = CATALOG[car.model] || {};
    window.CarTruth3D.mount("result-3d-viewer", {
      bodyType: cat.body_type || "Hatchback",
      modelLabel: `${car.year} ${car.model}`,
      componentHealth: res.component_health,
    });
  }
}

function renderMaintenancePanelHTML(maint, sliderId, onInputFn) {
  const h1 = maint.horizons["1_year"];
  const h3 = maint.horizons["3_year"];
  const h5 = maint.horizons["5_year"];
  const tco3 = maint.tco["3_year"];
  const tco5 = maint.tco["5_year"];

  return `
    <div class="ct-surface rounded-3xl p-5 sm:p-6 space-y-5">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h4 class="font-display font-bold text-base">1, 3 & 5-Year Maintenance Cost Forecast</h4>
          <p class="text-xs ct-text-muted">Scheduled maintenance separated from possible wear-and-tear / unexpected repairs.</p>
        </div>
        <span class="font-mono-code text-xs font-bold ct-accent-text">${Number(maint.annual_km_assumed).toLocaleString("en-IN")} km / year</span>
      </div>

      <input id="${sliderId}" type="range" min="3000" max="30000" step="1000" value="${maint.annual_km_assumed}" oninput="${onInputFn}" class="w-full no-print" />

      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
        ${[h1, h3, h5]
          .map(
            (h) => `
            <div class="ct-surface-alt rounded-2xl p-4 space-y-1">
              <span class="font-mono-code font-bold ct-accent-text uppercase">${h.years}-Year Projection</span>
              <span class="font-display text-lg font-bold block">${fmtINR(h.total_maintenance_range[0])} – ${fmtINR(h.total_maintenance_range[1])}</span>
              <span class="block ct-text-muted">Scheduled: ${fmtINR(h.scheduled_maintenance_range[0])}–${fmtINR(h.scheduled_maintenance_range[1])}</span>
              <span class="block ct-text-muted">Possible Repairs: ${fmtINR(h.possible_repairs_range[0])}–${fmtINR(h.possible_repairs_range[1])}</span>
            </div>`
          )
          .join("")}
      </div>

      <div class="space-y-2">
        <h5 class="font-display font-bold text-sm">Year-3 Itemized Component Breakdown (11 Categories)</h5>
        <div class="overflow-x-auto">
          <table class="w-full text-xs text-left">
            <thead>
              <tr class="border-b border-slate-800/50 ct-text-muted font-mono-code">
                <th class="py-2 pr-3">Component</th>
                <th class="py-2 pr-3">Type</th>
                <th class="py-2 pr-3">3-Yr Range</th>
                <th class="py-2">Assumptions</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-800/30">
              ${h3.items
                .map(
                  (it) => `
                  <tr>
                    <td class="py-2 pr-3 font-semibold">${escapeHtml(it.component)}</td>
                    <td class="py-2 pr-3 ct-text-muted">${escapeHtml(it.category)}</td>
                    <td class="py-2 pr-3 font-mono-code font-bold">${fmtINR(it.cost_range_inr[0])} – ${fmtINR(it.cost_range_inr[1])}</td>
                    <td class="py-2 ct-text-muted">${escapeHtml(it.assumption)}</td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="ct-surface-alt rounded-2xl p-4 space-y-3 text-xs">
        <h5 class="font-display font-bold text-sm">Total Cost of Ownership (3-Year & 5-Year Projection)</h5>
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div><span class="ct-text-muted block">Known Purchase Price</span><b class="font-mono-code">${fmtINR(tco3.purchase_price_known_inr)}</b></div>
          <div><span class="ct-text-muted block">3-Yr Est. Fuel</span><b class="font-mono-code">${fmtINR(tco3.fuel_est_inr)}</b></div>
          <div><span class="ct-text-muted block">3-Yr Insurance + RC</span><b class="font-mono-code">${fmtINR(tco3.insurance_est_inr + tco3.rc_transfer_est_inr)}</b></div>
          <div><span class="ct-text-muted block">3-Yr Est. Depreciation</span><b class="font-mono-code">${fmtINR(tco3.estimated_depreciation_inr)}</b></div>
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2 border-t border-slate-800/40">
          <div><span class="ct-text-muted">3-Yr Net Ownership Cost (incl. depreciation):</span> <b class="font-mono-code ct-accent-text">${fmtINR(tco3.net_ownership_cost_inr)} (~${fmtINR(tco3.monthly_net_cost_inr)}/mo)</b></div>
          <div><span class="ct-text-muted">5-Yr Net Ownership Cost:</span> <b class="font-mono-code">${fmtINR(tco5.net_ownership_cost_inr)} (~${fmtINR(tco5.monthly_net_cost_inr)}/mo)</b></div>
        </div>
        <p class="text-[11px] ct-text-muted">${escapeHtml(maint.assumptions.note)}</p>
      </div>
    </div>`;
}

async function recalcResultMaintenance() {
  if (!CURRENT_ANALYSIS) return;
  const km = parseInt(document.getElementById("result-annual-km-slider").value);
  const car = CURRENT_ANALYSIS.car;
  try {
    const res = await fetch(`${API}/api/maintenance-tco`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model: car.model,
        year: car.year,
        fuel: car.fuel,
        transmission: car.transmission,
        odometer_km: car.odometer_km,
        asking_price: car.asking_price,
        exterior_condition: car.exterior_condition,
        interior_condition: car.interior_condition,
        annual_km: km,
      }),
    });
    if (res.ok) {
      CURRENT_ANALYSIS.result.maintenance = await res.json();
      renderAnalysisResults(car, CURRENT_ANALYSIS.result);
    }
  } catch {}
}

function copySellerMessage() {
  const txt = document.getElementById("seller-msg-text")?.textContent;
  if (txt && navigator.clipboard) {
    navigator.clipboard.writeText(txt);
    showToast("Message copied to clipboard!", "success");
  }
}

// ── Explore Cars & Verified Garage ───────────────────────────────────────────
function switchExploreTab(tab) {
  const isCat = tab === "catalog";
  document.getElementById("explore-catalog-panel").classList.toggle("hidden", !isCat);
  document.getElementById("explore-garage-panel").classList.toggle("hidden", isCat);
  document.getElementById("exp-tab-catalog").className = isCat ? "ct-btn-primary px-4 py-2 rounded-xl text-xs" : "ct-btn-secondary px-4 py-2 rounded-xl text-xs";
  document.getElementById("exp-tab-garage").className = !isCat ? "ct-btn-primary px-4 py-2 rounded-xl text-xs" : "ct-btn-secondary px-4 py-2 rounded-xl text-xs";
}

function populateFilterDropdowns() {
  const mfgSel = document.getElementById("flt-mfg");
  if (!mfgSel) return;
  const mfgs = Array.from(new Set(Object.values(CATALOG).map((c) => c.manufacturer))).sort();
  mfgSel.innerHTML = `<option value="ALL">All Manufacturers</option>` + mfgs.map((m) => `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`).join("");
}

function renderCatalogGrid() {
  const mfg = document.getElementById("flt-mfg").value;
  const body = document.getElementById("flt-body").value;
  const fuel = document.getElementById("flt-fuel").value;
  const trans = document.getElementById("flt-trans").value;
  const seats = document.getElementById("flt-seats").value;
  const maxBudget = parseInt(document.getElementById("flt-budget").value);

  const entries = Object.entries(CATALOG).filter(([k, c]) => {
    if (mfg !== "ALL" && c.manufacturer !== mfg) return false;
    if (body !== "ALL" && c.body_type !== body) return false;
    if (fuel !== "ALL" && !c.allowed_fuels.includes(fuel)) return false;
    if (trans !== "ALL" && !c.allowed_transmissions.includes(trans)) return false;
    if (seats !== "ALL" && String(c.seating_capacity) !== seats) return false;
    if (c.base_price_new > maxBudget) return false;
    return true;
  });

  const grid = document.getElementById("catalog-grid");
  if (!entries.length) {
    grid.innerHTML = `<div class="col-span-full ct-surface rounded-2xl p-8 text-center text-sm ct-text-muted">No catalog vehicles match the selected filters.</div>`;
    return;
  }

  grid.innerHTML = entries
    .map(
      ([key, c]) => `
      <div class="ct-surface rounded-2xl p-5 flex flex-col justify-between space-y-4">
        <div class="space-y-2">
          <div class="flex items-center justify-between text-[11px] font-mono-code">
            <span class="ct-accent-text font-bold">${escapeHtml(c.manufacturer)}</span>
            <span class="ct-text-muted">${escapeHtml(c.body_type)} • ${c.seating_capacity} Seats</span>
          </div>
          <h3 class="font-display text-lg font-bold">${escapeHtml(c.model)}</h3>
          <p class="text-xs ct-text-muted">Years: ${c.year_min}–${c.year_max} • ${c.engine_cc} cc • ${c.avg_mileage_kmpl} kmpl avg</p>
          <div class="flex flex-wrap gap-1 pt-1">
            ${c.allowed_fuels.map((f) => `<span class="px-2 py-0.5 rounded text-[10px] ct-surface-alt">${escapeHtml(f)}</span>`).join("")}
            ${c.allowed_transmissions.map((t) => `<span class="px-2 py-0.5 rounded text-[10px] ct-surface-alt">${escapeHtml(t)}</span>`).join("")}
          </div>
          <p class="text-xs ct-text-secondary pt-1">New Benchmark: <b>${fmtINR(c.base_price_new)}</b> • Parts: ${escapeHtml(c.parts_availability)}</p>
        </div>
        <button onclick="inspectCatalogModel('${escapeHtml(key)}')" class="ct-btn-primary w-full py-2.5 rounded-xl text-xs">
          Inspect This Model →
        </button>
      </div>`
    )
    .join("");
}

function inspectCatalogModel(modelKey) {
  const c = CATALOG[modelKey];
  if (!c) return;
  navigateTo("analyze");
  document.getElementById("inp-manufacturer").value = c.manufacturer;
  onManufacturerChange();
  document.getElementById("inp-model").value = modelKey;
  onModelChange();
  const yr = Math.min(2022, c.year_max);
  document.getElementById("inp-year").value = yr;
  onYearChange();
  document.getElementById("inp-km").value = (2026 - yr) * 10000;
  document.getElementById("inp-price").value = Math.round(c.base_price_new * 0.62);
  document.getElementById("inp-reg").value = "CH01AB1001";
  submitAnalysis(false);
}

async function loadVerifiedGarage() {
  try {
    const res = await fetch(`${API}/api/cars`);
    if (!res.ok) return;
    const cars = await res.json();
    document.getElementById("garage-count").textContent = cars.length;
    const grid = document.getElementById("verified-garage-grid");
    const isSeller = USER_ROLE === "SELLER";

    grid.innerHTML = cars
      .map((item) => {
        const c = item.car;
        const r = item.report || {};
        const hist = (c.service_history || [])
          .map(
            (h) => `
            <li class="ct-surface-alt rounded-xl px-3 py-2 flex justify-between items-center text-xs">
              <span><b class="font-mono-code">${escapeHtml(h.date)}</b> • ${escapeHtml(h.work)} (${Number(h.km).toLocaleString("en-IN")} km)</span>
              <span class="text-[10px] font-bold ${h.bill_verified ? "text-emerald-400" : "text-amber-400"}">${h.bill_verified ? "Bill Verified" : "Self-Declared"}</span>
            </li>`
          )
          .join("");

        const footer = isSeller
          ? `<div class="pt-3 border-t border-slate-800/40 space-y-2">
               <p class="text-[11px] font-mono-code ct-accent-text font-bold">Monotonic Odometer Lock (Must be ≥ ${Number(c.odometer_km).toLocaleString("en-IN")} km)</p>
               <div class="grid grid-cols-2 gap-2">
                 <input id="svc-km-${item.id}" type="number" placeholder="New km ≥ ${c.odometer_km}" class="ct-input rounded-xl px-3 py-1.5 text-xs font-mono-code" />
                 <input id="svc-work-${item.id}" type="text" placeholder="Service description" class="ct-input rounded-xl px-3 py-1.5 text-xs" />
               </div>
               <button onclick="appendGarageService(${item.id})" class="ct-btn-primary w-full py-2 rounded-xl text-xs">Append Service Record</button>
             </div>`
          : `<div class="pt-3 border-t border-slate-800/40 flex items-center justify-between">
               <span class="text-xs text-emerald-400 font-mono-code">Odometer Locked • ${r.health_score || 85}/100</span>
               <button onclick="openEscrowModal('${escapeHtml(c.reg_number)}', '${c.year} ${escapeHtml(c.model)}', ${c.asking_price})" class="ct-btn-primary px-4 py-2 rounded-xl text-xs">Hold (₹2,000 Sandbox)</button>
             </div>`;

        return `
          <div class="ct-surface rounded-2xl p-5 flex flex-col justify-between space-y-4">
            <div class="space-y-3">
              <div class="flex justify-between items-start">
                <div>
                  <span class="text-[10px] font-mono-code ct-text-muted">${escapeHtml(c.reg_number)}</span>
                  <h4 class="font-display text-lg font-bold">${c.year} ${escapeHtml(c.model)}</h4>
                  <p class="text-xs ct-text-muted">${escapeHtml(c.fuel)} • ${escapeHtml(c.transmission)} • ${Number(c.odometer_km).toLocaleString("en-IN")} km • <b class="ct-accent-text">${fmtINR(c.asking_price)}</b></p>
                </div>
                <span class="px-2.5 py-0.5 rounded-full text-[10px] font-mono-code font-bold ct-surface-alt">${r.health_score || 85}/100</span>
              </div>
              <ul class="space-y-1.5">${hist || '<li class="text-xs ct-text-muted">No service records yet.</li>'}</ul>
            </div>
            ${footer}
          </div>`;
      })
      .join("");
  } catch {}
}

async function appendGarageService(carId) {
  const km = parseInt(document.getElementById(`svc-km-${carId}`).value);
  const work = document.getElementById(`svc-work-${carId}`).value.trim();
  if (!km || !work) return showToast("Enter both new km reading and service description.", "warning");

  try {
    const res = await fetch(`${API}/api/cars/${carId}/service`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ date: new Date().toISOString().slice(0, 10), km, work, bill_verified: true }),
    });
    const data = await res.json();
    if (!res.ok) {
      return showToast(data.detail || "Odometer rollback rejected.", "error");
    }
    showToast("Service record appended! Monotonic odometer lock updated.", "success");
    loadVerifiedGarage();
  } catch {
    showToast("Failed to update service ledger.", "error");
  }
}

// ── Compare Cars (Up to 3) ───────────────────────────────────────────────────
function addCurrentToCompare() {
  if (!CURRENT_ANALYSIS) return;
  if (COMPARE_QUEUE.length >= 3) COMPARE_QUEUE.shift();
  COMPARE_QUEUE.push(CURRENT_ANALYSIS.car);
  showToast(`Added ${CURRENT_ANALYSIS.car.year} ${CURRENT_ANALYSIS.car.model} to Compare (${COMPARE_QUEUE.length}/3)`, "success");
}

function renderCompareSetup() {
  const el = document.getElementById("compare-slots-config");
  const modelKeys = Object.keys(CATALOG);
  el.innerHTML = [0, 1, 2]
    .map((idx) => {
      const item = COMPARE_QUEUE[idx] || { model: modelKeys[idx + 2] || "Honda City", year: 2020, odometer_km: 42000, asking_price: 720000, fuel: "Petrol", transmission: "Manual" };
      COMPARE_QUEUE[idx] = item;
      return `
        <div class="ct-surface rounded-2xl p-4 space-y-2.5 text-xs">
          <span class="font-mono-code font-bold ct-accent-text">VEHICLE ${idx + 1}</span>
          <select onchange="updateCompareSlot(${idx}, 'model', this.value)" class="ct-input w-full rounded-lg px-2.5 py-2">
            ${modelKeys.map((k) => `<option value="${escapeHtml(k)}" ${item.model === k ? "selected" : ""}>${escapeHtml(k)}</option>`).join("")}
          </select>
          <div class="grid grid-cols-3 gap-2">
            <input type="number" value="${item.year}" onchange="updateCompareSlot(${idx}, 'year', parseInt(this.value))" placeholder="Year" class="ct-input rounded-lg px-2 py-1.5 font-mono-code" />
            <input type="number" value="${item.odometer_km}" onchange="updateCompareSlot(${idx}, 'odometer_km', parseInt(this.value))" placeholder="KM" class="ct-input rounded-lg px-2 py-1.5 font-mono-code" />
            <input type="number" value="${item.asking_price}" onchange="updateCompareSlot(${idx}, 'asking_price', parseInt(this.value))" placeholder="Asking ₹" class="ct-input rounded-lg px-2 py-1.5 font-mono-code" />
          </div>
        </div>`;
    })
    .join("");
  runComparison();
}

function updateCompareSlot(idx, field, val) {
  COMPARE_QUEUE[idx][field] = val;
  if (field === "model" && CATALOG[val]) {
    COMPARE_QUEUE[idx].fuel = CATALOG[val].allowed_fuels[0];
    COMPARE_QUEUE[idx].transmission = CATALOG[val].allowed_transmissions[0];
    COMPARE_QUEUE[idx].variant = CATALOG[val].variants?.[0]?.name || "";
  }
}

async function runComparison() {
  const priority = document.getElementById("cmp-priority").value;
  const payload = {
    priority,
    vehicles: COMPARE_QUEUE.map((c) => ({
      reg_number: c.reg_number || "",
      model: c.model,
      variant: c.variant || "",
      year: c.year || 2020,
      registration_year: c.year || 2020,
      fuel: (CATALOG[c.model]?.allowed_fuels || ["Petrol"])[0],
      transmission: (CATALOG[c.model]?.allowed_transmissions || ["Manual"])[0],
      odometer_km: c.odometer_km || 40000,
      owners: c.owners || 1,
      city: c.city || "Delhi",
      exterior_condition: "Good",
      interior_condition: "Good",
      accidents: 0,
      service_history_status: "Full",
      insurance_status: "Valid",
      seller_type: "Individual",
      asking_price: c.asking_price || 500000,
      annual_km: 12000,
    })),
  };

  try {
    const res = await fetch(`${API}/api/compare`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) return;
    const data = await res.json();
    const vs = data.vehicles;
    const rec = data.recommendation;

    document.getElementById("compare-results-area").innerHTML = `
      <div class="ct-surface rounded-3xl p-5 sm:p-6 space-y-5">
        <div class="ct-surface-alt rounded-2xl p-4 text-xs">
          <span class="font-mono-code font-bold ct-accent-text uppercase block mb-1">Priority-Based Suitability Assessment</span>
          <p class="ct-text-secondary">${escapeHtml(rec.explanation)}</p>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-xs text-left">
            <thead>
              <tr class="border-b border-slate-800/50 ct-text-muted font-mono-code">
                <th class="py-3 pr-4">Metric</th>
                ${vs.map((v) => `<th class="py-3 px-3 text-sm font-bold">${v.car.year} ${escapeHtml(v.car.model)}</th>`).join("")}
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-800/30">
              <tr><td class="py-2.5 pr-4 ct-text-muted">Seller Asking Price</td>${vs.map((v) => `<td class="py-2.5 px-3 font-mono-code font-bold">${fmtINR(v.car.asking_price)}</td>`).join("")}</tr>
              <tr><td class="py-2.5 pr-4 ct-text-muted">ML Fair Market Value</td>${vs.map((v) => `<td class="py-2.5 px-3 font-mono-code ct-accent-text font-bold">${fmtINR(v.analysis.valuation?.estimated_fair_price)}</td>`).join("")}</tr>
              <tr><td class="py-2.5 pr-4 ct-text-muted">Risk Score (0–100)</td>${vs.map((v) => `<td class="py-2.5 px-3 font-mono-code font-bold">${v.analysis.risk_assessment?.risk_score}/100</td>`).join("")}</tr>
              <tr><td class="py-2.5 pr-4 ct-text-muted">Mileage / Age</td>${vs.map((v) => `<td class="py-2.5 px-3">${Number(v.car.odometer_km).toLocaleString("en-IN")} km (${2026 - v.car.year} yrs)</td>`).join("")}</tr>
              <tr><td class="py-2.5 pr-4 ct-text-muted">Est. 1-Yr Maintenance</td>${vs.map((v) => { const r = v.analysis.maintenance.horizons["1_year"].total_maintenance_range; return `<td class="py-2.5 px-3 font-mono-code">${fmtINR(r[0])}–${fmtINR(r[1])}</td>`; }).join("")}</tr>
              <tr><td class="py-2.5 pr-4 ct-text-muted">Est. 1-Yr Fuel Cost</td>${vs.map((v) => `<td class="py-2.5 px-3 font-mono-code">${fmtINR(v.analysis.maintenance.tco["1_year"].fuel_est_inr)}</td>`).join("")}</tr>
              <tr><td class="py-2.5 pr-4 ct-text-muted">3-Yr Net TCO (incl. Depr.)</td>${vs.map((v) => `<td class="py-2.5 px-3 font-mono-code font-bold">${fmtINR(v.analysis.maintenance.tco["3_year"].net_ownership_cost_inr)}</td>`).join("")}</tr>
              <tr><td class="py-2.5 pr-4 ct-text-muted">Value Assessment</td>${vs.map((v) => `<td class="py-2.5 px-3">${escapeHtml(v.analysis.valuation?.pricing_verdict || "N/A")}</td>`).join("")}</tr>
            </tbody>
          </table>
        </div>
      </div>`;
  } catch {}
}

// ── Standalone Maintenance Calculator ────────────────────────────────────────
function populateMaintenanceCalculatorModels() {
  const sel = document.getElementById("mc-model");
  if (!sel) return;
  sel.innerHTML = Object.keys(CATALOG).map((k) => `<option value="${escapeHtml(k)}">${escapeHtml(k)}</option>`).join("");
  sel.value = "Maruti Swift";
  updateMcSpecs();
}

function updateMcSpecs() {
  const k = document.getElementById("mc-model").value;
  const c = CATALOG[k];
  if (!c) return;
  document.getElementById("mc-fuel").innerHTML = c.allowed_fuels.map((f) => `<option>${escapeHtml(f)}</option>`).join("");
  document.getElementById("mc-trans").innerHTML = c.allowed_transmissions.map((t) => `<option>${escapeHtml(t)}</option>`).join("");
}

async function runStandaloneMaintenance() {
  const annualKm = parseInt(document.getElementById("mc-annual-km").value);
  document.getElementById("mc-annual-label").textContent = `${annualKm.toLocaleString("en-IN")} km / yr`;
  try {
    const res = await fetch(`${API}/api/maintenance-tco`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model: document.getElementById("mc-model").value,
        year: parseInt(document.getElementById("mc-year").value),
        fuel: document.getElementById("mc-fuel").value,
        transmission: document.getElementById("mc-trans").value,
        odometer_km: parseInt(document.getElementById("mc-km").value),
        asking_price: parseInt(document.getElementById("mc-price").value),
        exterior_condition: document.getElementById("mc-cond").value,
        interior_condition: document.getElementById("mc-cond").value,
        annual_km: annualKm,
      }),
    });
    if (res.ok) {
      const maint = await res.json();
      document.getElementById("mc-output").innerHTML = renderMaintenancePanelHTML(maint, "mc-annual-km-mirror", "syncMcSlider(this.value)");
    }
  } catch {}
}

function syncMcSlider(val) {
  document.getElementById("mc-annual-km").value = val;
  runStandaloneMaintenance();
}

// ── Grounded AI Assistant ────────────────────────────────────────────────────
function askAssistantPreset(q) {
  document.getElementById("assistant-input").value = q;
  sendAssistantQuestion();
}

async function sendAssistantQuestion() {
  const inp = document.getElementById("assistant-input");
  const q = inp.value.trim();
  if (!q) return;
  inp.value = "";

  const log = document.getElementById("assistant-chat-log");
  log.innerHTML += `<div class="ml-auto max-w-[85%] rounded-2xl px-4 py-2.5 text-sm font-medium" style="background:var(--accent); color:var(--accent-ink);">${escapeHtml(q)}</div>`;

  try {
    const ctx = CURRENT_ANALYSIS
      ? {
          car: CURRENT_ANALYSIS.car,
          valuation: CURRENT_ANALYSIS.result.valuation,
          risk_assessment: CURRENT_ANALYSIS.result.risk_assessment,
          maintenance: CURRENT_ANALYSIS.result.maintenance,
          negotiation: CURRENT_ANALYSIS.result.negotiation,
        }
      : null;

    const res = await fetch(`${API}/api/assistant`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q, lang: CURRENT_LANG, analysis_context: ctx }),
    });
    const data = await res.json();
    log.innerHTML += `
      <div class="ct-surface-alt rounded-2xl p-4 text-sm space-y-1.5">
        <p class="leading-relaxed">${escapeHtml(data.answer)}</p>
        ${data.disclaimer ? `<p class="text-[11px] ct-text-muted">${escapeHtml(data.disclaimer)}</p>` : ""}
      </div>`;
    log.scrollTop = log.scrollHeight;
  } catch {
    showToast("Assistant endpoint error.", "error");
  }
}

// ── 15-Point Inspection Checklist ────────────────────────────────────────────
const CHECKLIST_ITEMS = [
  { id: "chk1", title: "Engine Condition & Cold Start", desc: "Check oil dipstick (no milky sludge), smooth idle, no blue/white exhaust smoke." },
  { id: "chk2", title: "Brakes & Discs", desc: "Inspect pad thickness, rotor lip wear, and straight-line braking without pulling." },
  { id: "chk3", title: "Tyres & Spare Wheel", desc: "Check tread depth, manufacturing week/year stamp, and uneven inner wear." },
  { id: "chk4", title: "Suspension & Underbody", desc: "Test over speed breakers for clunks; inspect shock absorbers for oil leaks." },
  { id: "chk5", title: "Exterior Panels & Flood Signs", desc: "Check uniform panel gaps, pillar welds, and look under carpets/spare wheel well for rust/silt." },
  { id: "chk6", title: "Interior & Cabin Wear", desc: "Match pedal rubber, gear knob, and seat bolster wear against claimed odometer km." },
  { id: "chk7", title: "Electrical Components", desc: "Test AC cooling at idle, power windows, infotainment, wipers, headlights & warning lights." },
  { id: "chk8", title: "Transmission & Clutch", desc: "Check smooth gear shifts, clutch bite point (manual), and zero jerks/hesitation (AT/CVT/DCT)." },
  { id: "chk9", title: "Authorized Service Records", desc: "Verify GST workshop invoices and match chronological odometer progression." },
  { id: "chk10", title: "Registration Certificate (RC)", desc: "Inspect original RC Smart Card and verify owner serial number & fuel type." },
  { id: "chk11", title: "Insurance Policy", desc: "Verify active policy validity, IDV, and past No-Claim Bonus (NCB) status." },
  { id: "chk12", title: "PUC Certificate", desc: "Confirm valid Pollution Under Control certificate and clean emission test." },
  { id: "chk13", title: "Chassis & Engine Number Match", desc: "Physically match VIN/chassis stamping on firewall/floor against the RC card." },
  { id: "chk14", title: "Pending Finance / Hypothecation", desc: "If financed, require Bank NOC and signed Form 35 before paying full amount." },
  { id: "chk15", title: "15-Minute Road Test Drive", desc: "Check steering centering, highway stability (60–80 km/h), and engine temperature." },
];

function renderChecklist() {
  const states = readStore("cartruth_checklist_v2", {});
  const grid = document.getElementById("checklist-grid");
  grid.innerHTML = CHECKLIST_ITEMS.map((it, idx) => {
    const st = states[it.id] || "not_checked";
    return `
      <div class="ct-surface rounded-2xl p-4 space-y-3">
        <div>
          <span class="text-xs font-bold block">${idx + 1}. ${escapeHtml(it.title)}</span>
          <span class="text-xs ct-text-muted">${escapeHtml(it.desc)}</span>
        </div>
        <div class="flex gap-1.5 text-[11px]">
          <button onclick="setChecklistState('${it.id}', 'verified')" class="flex-1 py-1.5 rounded-lg font-semibold ${st === 'verified' ? 'bg-emerald-500 text-black' : 'ct-btn-secondary'}">Verified</button>
          <button onclick="setChecklistState('${it.id}', 'attention')" class="flex-1 py-1.5 rounded-lg font-semibold ${st === 'attention' ? 'bg-amber-500 text-black' : 'ct-btn-secondary'}">Needs Attention</button>
          <button onclick="setChecklistState('${it.id}', 'not_checked')" class="flex-1 py-1.5 rounded-lg font-semibold ${st === 'not_checked' ? 'bg-slate-600 text-white' : 'ct-btn-secondary'}">Not Checked</button>
        </div>
      </div>`;
  }).join("");

  const vals = Object.values(states);
  const verified = vals.filter((v) => v === "verified").length;
  const attention = vals.filter((v) => v === "attention").length;
  const unchecked = CHECKLIST_ITEMS.length - verified - attention;
  document.getElementById("checklist-summary-pill").textContent = `${verified} Verified • ${attention} Attention • ${unchecked} Not Checked`;
}

function setChecklistState(id, state) {
  const states = readStore("cartruth_checklist_v2", {});
  states[id] = state;
  writeStore("cartruth_checklist_v2", states);
  renderChecklist();
}

// ── Saved Reports ────────────────────────────────────────────────────────────
async function saveCurrentReport() {
  if (!CURRENT_ANALYSIS) return;
  const { car, result } = CURRENT_ANALYSIS;
  const uid = `CT-REP-${Date.now()}`;
  const title = `${car.year} ${car.model} (${car.variant || car.fuel})`;
  const payload = {
    report_uid: uid,
    title,
    reg_number: car.reg_number || "N/A",
    model_key: car.model,
    asking_price: car.asking_price,
    risk_score: result.risk_assessment?.risk_score || 0,
    payload: { car, result },
  };
  try {
    await fetch(`${API}/api/reports`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    showToast("Analysis report saved to My Reports!", "success");
  } catch {
    showToast("Could not save report to server.", "error");
  }
}

async function loadSavedReports() {
  const listEl = document.getElementById("saved-reports-list");
  try {
    const res = await fetch(`${API}/api/reports`);
    const rows = res.ok ? await res.json() : [];
    if (!rows.length) {
      listEl.innerHTML = `<div class="col-span-full ct-surface rounded-2xl p-8 text-center text-sm ct-text-muted">No saved reports yet. Analyse a vehicle and click <b>Save Report</b>.</div>`;
      return;
    }
    window._SAVED_REPORTS_CACHE = rows;
    listEl.innerHTML = rows
      .map(
        (r, idx) => `
        <div class="ct-surface rounded-2xl p-5 space-y-3 text-xs">
          <div class="flex justify-between items-start">
            <div>
              <span class="font-mono-code ct-text-muted">${escapeHtml(r.created_at)} • ${escapeHtml(r.reg_number)}</span>
              <h4 class="font-display text-base font-bold mt-0.5">${escapeHtml(r.title)}</h4>
              <p class="ct-text-muted">Asking: ${fmtINR(r.asking_price)} • Risk Score: <b>${r.risk_score}/100</b></p>
            </div>
            <span class="font-mono-code font-bold ct-accent-text">${r.risk_score}/100</span>
          </div>
          <div class="flex gap-2">
            <button onclick="reopenSavedReport(${idx})" class="ct-btn-primary px-3.5 py-2 rounded-xl text-xs">Open Dossier →</button>
            <button onclick="downloadReportJSON(${idx})" class="ct-btn-secondary px-3.5 py-2 rounded-xl text-xs">Download JSON</button>
          </div>
        </div>`
      )
      .join("");
  } catch {}
}

function reopenSavedReport(idx) {
  const item = (window._SAVED_REPORTS_CACHE || [])[idx];
  if (!item || !item.payload) return;
  CURRENT_ANALYSIS = item.payload;
  navigateTo("analyze");
  renderAnalysisResults(item.payload.car, item.payload.result);
}

function downloadReportJSON(idx) {
  const item = (window._SAVED_REPORTS_CACHE || [])[idx];
  if (!item) return;
  const blob = new Blob([JSON.stringify(item, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${item.report_uid}.json`;
  a.click();
}

// ── How Our AI Works ─────────────────────────────────────────────────────────
async function renderHowAiWorks() {
  const el = document.getElementById("how-ai-container");
  if (!MODEL_METRICS) {
    try {
      const r = await fetch(`${API}/api/model-metrics`);
      if (r.ok) MODEL_METRICS = await r.json();
    } catch {}
  }
  if (!MODEL_METRICS) {
    el.innerHTML = `<div class="ct-surface rounded-2xl p-6 text-sm ct-text-muted">Model metrics unavailable.</div>`;
    return;
  }

  const m = MODEL_METRICS;
  const maxImp = Math.max(1, ...(m.permutation_importance || []).map((x) => x.importance_mae_inr));

  el.innerHTML = `
    <div class="ct-surface rounded-3xl p-5 sm:p-6 space-y-4">
      <div class="flex flex-wrap justify-between items-center gap-2">
        <div>
          <h3 class="font-display font-bold text-lg">Measured Regression Model Comparison</h3>
          <p class="text-xs ct-text-muted">Dataset: ${escapeHtml(m.dataset_info.dataset_type)} (${m.dataset_info.cleaned_rows.toLocaleString("en-IN")} clean rows, ${m.dataset_info.duplicates_removed} duplicates removed before split).</p>
        </div>
        <span class="px-3 py-1 rounded-full text-xs font-mono-code font-bold ct-surface-alt ct-accent-text">Selected: ${escapeHtml(m.selected_model)}</span>
      </div>
      <div class="overflow-x-auto">
        <table class="w-full text-xs text-left">
          <thead>
            <tr class="border-b border-slate-800/50 ct-text-muted font-mono-code">
              <th class="py-2.5 pr-3">Algorithm</th>
              <th class="py-2.5 px-2">5-Fold CV MAE</th>
              <th class="py-2.5 px-2">Test MAE</th>
              <th class="py-2.5 px-2">Test RMSE</th>
              <th class="py-2.5 px-2">Test R²</th>
              <th class="py-2.5 px-2">Test MAPE</th>
              <th class="py-2.5 px-2">Temporal R²</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-800/30">
            ${m.model_comparison
              .map(
                (row) => `
                <tr class="${row.model_name === m.selected_model ? "font-bold" : ""}">
                  <td class="py-2.5 pr-3">${escapeHtml(row.model_name)} ${row.model_name === m.selected_model ? "★" : ""}</td>
                  <td class="py-2.5 px-2 font-mono-code">${fmtINR(row.cv_mae)}</td>
                  <td class="py-2.5 px-2 font-mono-code">${fmtINR(row.test_mae)}</td>
                  <td class="py-2.5 px-2 font-mono-code">${fmtINR(row.test_rmse)}</td>
                  <td class="py-2.5 px-2 font-mono-code ct-accent-text">${row.test_r2.toFixed(4)}</td>
                  <td class="py-2.5 px-2 font-mono-code">${row.test_mape_pct}%</td>
                  <td class="py-2.5 px-2 font-mono-code">${row.temporal_r2.toFixed(4)}</td>
                </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div class="ct-surface rounded-3xl p-5 sm:p-6 space-y-3">
        <h3 class="font-display font-bold text-lg">Permutation Feature Importance (Test Set)</h3>
        <div class="space-y-2.5 text-xs">
          ${m.permutation_importance
            .slice(0, 8)
            .map(
              (f) => `
              <div>
                <div class="flex justify-between mb-1"><span class="font-mono-code">${escapeHtml(f.feature)}</span><span class="font-mono-code">+${fmtINR(f.importance_mae_inr)} MAE</span></div>
                <div class="w-full h-2 rounded-full bg-slate-800"><div class="h-full rounded-full" style="background:var(--accent); width:${Math.round((f.importance_mae_inr / maxImp) * 100)}%"></div></div>
              </div>`
            )
            .join("")}
        </div>
      </div>

      <div class="ct-surface rounded-3xl p-5 sm:p-6 space-y-3">
        <h3 class="font-display font-bold text-lg">Error Analysis by Price Segment</h3>
        <div class="space-y-2 text-xs">
          ${m.segment_analysis.by_price_segment
            .map(
              (s) => `
              <div class="ct-surface-alt rounded-xl p-3 flex justify-between items-center">
                <div><b class="block">${escapeHtml(s.group)}</b><span class="ct-text-muted">${s.count.toLocaleString("en-IN")} test samples</span></div>
                <div class="text-right font-mono-code"><span>MAE ${fmtINR(s.mae)}</span><span class="block ct-text-muted">MAPE ${s.mape_pct}%</span></div>
              </div>`
            )
            .join("")}
        </div>
      </div>
    </div>`;
}

// ── Escrow Sandbox Modal ─────────────────────────────────────────────────────
let ACTIVE_ESCROW_TARGET = null;
function openEscrowModalForCurrent() {
  if (!CURRENT_ANALYSIS) return;
  const c = CURRENT_ANALYSIS.car;
  openEscrowModal(c.reg_number || "PENDING-RC", `${c.year} ${c.model}`, c.asking_price);
}

function openEscrowModal(reg, title, price) {
  ACTIVE_ESCROW_TARGET = { reg, title, price };
  document.getElementById("pay-car-reg").textContent = reg;
  document.getElementById("pay-car-title").textContent = title;
  document.getElementById("pay-car-price").textContent = `Asking Price: ${fmtINR(price)}`;
  document.getElementById("pay-drive-date").value = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
  document.getElementById("payment-step-checkout").classList.remove("hidden");
  document.getElementById("payment-step-receipt").classList.add("hidden");
  openModal("payment-modal");
}

function processMockPayment() {
  const txnId = `TXN-CT-${Math.floor(10000000 + Math.random() * 90000000)}`;
  const driveDate = document.getElementById("pay-drive-date").value;
  const booking = { txnId, ...ACTIVE_ESCROW_TARGET, driveDate, timestamp: new Date().toLocaleString("en-IN") };
  const list = readStore("cartruth_bookings", []);
  list.unshift(booking);
  writeStore("cartruth_bookings", list);
  updateBookingsCounter();

  document.getElementById("receipt-details").innerHTML = `
    <div class="flex justify-between"><span>Escrow ID</span><b class="font-mono-code ct-accent-text">${txnId}</b></div>
    <div class="flex justify-between"><span>Vehicle</span><b>${escapeHtml(booking.title)} (${escapeHtml(booking.reg)})</b></div>
    <div class="flex justify-between"><span>Test Drive Date</span><b>${escapeHtml(driveDate)}</b></div>
    <div class="flex justify-between"><span>Status</span><b class="text-emerald-400">100% Refundable Sandbox Hold</b></div>`;

  document.getElementById("payment-step-checkout").classList.add("hidden");
  document.getElementById("payment-step-receipt").classList.remove("hidden");
  showToast(`Sandbox Escrow Hold ${txnId} created!`, "success");
}

function updateBookingsCounter() {
  const list = readStore("cartruth_bookings", []);
  const el = document.getElementById("bookings-count");
  if (el) el.textContent = list.length;
}

function openBookingsModal() {
  const list = readStore("cartruth_bookings", []);
  const body = document.getElementById("bookings-modal-body");
  body.innerHTML = list.length
    ? list
        .map(
          (b) => `
        <div class="ct-surface-alt rounded-2xl p-4 text-xs space-y-1">
          <div class="flex justify-between"><b class="font-mono-code ct-accent-text">${escapeHtml(b.txnId)}</b><span class="text-emerald-400 font-bold">SANDBOX HOLD</span></div>
          <p class="font-bold text-sm">${escapeHtml(b.title)} (${escapeHtml(b.reg)})</p>
          <p class="ct-text-muted">Test Drive: ${escapeHtml(b.driveDate)} • ${escapeHtml(b.timestamp)}</p>
        </div>`
        )
        .join("")
    : `<p class="text-xs ct-text-muted text-center py-6">No sandbox escrow bookings yet.</p>`;
  openModal("bookings-modal");
}

initApp();
