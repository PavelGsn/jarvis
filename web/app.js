"use strict";
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

const S = { seq: 0, running: false, es: null, toolBox: null, tools: {}, attachments: [], typingEl: null };

// ----------------------------------------------------------------- i18n
// English by default, French when the browser/phone is set to French. Add a language by adding a block.
const I18N = {
  en: {
    secureAccess: "Secure access", password: "Password", signIn: "Sign in", wrongPw: "Wrong password",
    connecting: "connecting…", reconnecting: "reconnecting…", working: "working…", online: "online",
    liveScreen: "Live screen", newChat: "New conversation", settings: "Settings",
    atYourService: "At your service.", tellMe: "Tell me what to do on the PC.",
    sugShot: "📸 Screenshot", sugSpotify: "🎵 Open Spotify", sugYoutube: "▶️ Chrome → YouTube",
    sugWindows: "🪟 Open apps", sugStatus: "💻 PC status", sugVolume: "🔉 Volume 30%",
    sayShot: "Take a screenshot", saySpotify: "Open Spotify", sayYoutube: "Open YouTube in Chrome",
    sayWindows: "Which apps are open right now?", sayStatus: "How is the PC doing? CPU, RAM, disk.", sayVolume: "Set the volume to 30%",
    qShot: "📸 Screenshot", qLive: "🖥️ Live", qDesktop: "🗔 Desktop", qStats: "📊 Stats", qLock: "🔒 Lock",
    attach: "Attach a file", inputPh: "Tell me what to do…", dictate: "Dictate", send: "Send", close: "Close",
    mView: "👁 View", mClick: "👆 Click", mRight: "Right", refresh: "Refresh rate", fast: "Fast",
    space: "Space", wheelUp: "Wheel ↑", wheelDown: "Wheel ↓", typeOnPc: "Type on the PC…", type: "Type",
    engine: "Engine", engineCC: "Claude Code (your Claude subscription)", engineApi: "Anthropic API (API key, pay per use)",
    apiKey: "Anthropic API key", model: "Model", modelDefault: "Default", modelSonnet: "Claude Sonnet 5.5 (faster)",
    modelHaiku: "Claude Haiku 5.5 (fastest)", modelFable: "Claude Fable 5.2 (most capable)", effort: "Thinking",
    effLow: "Quick (low)", effMedium: "Normal (medium)", effHigh: "Thorough (high)", effXhigh: "Very thorough (xhigh)",
    newPw: "New password", optional: "(optional)", keepPw: "leave empty to keep the current one", save: "Save", signOut: "Sign out",
    needKey: "Enter your Anthropic API key in ⚙️ Settings", noClaude: "Claude Code was not found on the PC",
    deskSaver: "🌙 Screen saver active — visible live; the next click or key press will close it (without being performed).",
    deskLocked: "🔒 PC locked (or UAC prompt) — the screen cannot be captured.",
    uploading: "File still uploading…", uploadFailed: "Upload failed: ", remove: "Remove", micDenied: "Microphone blocked (HTTPS required)",
    lockConfirm: "Lock the PC? Jarvis won't be able to see the screen until it is unlocked.",
    resetConfirm: "New conversation? Jarvis will forget the current history.",
    pickClick: "Pick “👆 Click” to click on the PC",
    current: "(current: {k})", none: "(none)",
    usage: "Since start: {i} input tokens · {o} output · {c} read from cache",
    engineConfirm: "Switching engine starts a new conversation. Continue?", saved: "Settings saved ✓",
    statusToast: "CPU {cpu}% · RAM {used}/{total} GB{gpu} · up {up} h", mb: "MB", kb: "KB",
  },
  fr: {
    secureAccess: "Accès sécurisé", password: "Mot de passe", signIn: "Connexion", wrongPw: "Mot de passe incorrect",
    connecting: "connexion…", reconnecting: "reconnexion…", working: "au travail…", online: "en ligne",
    liveScreen: "Écran en direct", newChat: "Nouvelle conversation", settings: "Réglages",
    atYourService: "À votre service.", tellMe: "Dites-moi ce que je dois faire sur le PC.",
    sugShot: "📸 Capture d'écran", sugSpotify: "🎵 Lance Spotify", sugYoutube: "▶️ Chrome → YouTube",
    sugWindows: "🪟 Applis ouvertes", sugStatus: "💻 État du PC", sugVolume: "🔉 Volume 30%",
    sayShot: "Fais-moi une capture d'écran", saySpotify: "Lance Spotify", sayYoutube: "Ouvre Chrome sur YouTube",
    sayWindows: "Quelles applis sont ouvertes en ce moment ?", sayStatus: "Comment va le PC ? CPU, RAM, disque.", sayVolume: "Mets le volume à 30%",
    qShot: "📸 Capture", qLive: "🖥️ Direct", qDesktop: "🗔 Bureau", qStats: "📊 Stats", qLock: "🔒 Verrouiller",
    attach: "Joindre un fichier", inputPh: "Dis-moi quoi faire…", dictate: "Dicter", send: "Envoyer", close: "Fermer",
    mView: "👁 Voir", mClick: "👆 Clic", mRight: "Clic D", refresh: "Rafraîchissement", fast: "Rapide",
    space: "Espace", wheelUp: "Molette ↑", wheelDown: "Molette ↓", typeOnPc: "Taper sur le PC…", type: "Taper",
    engine: "Moteur", engineCC: "Claude Code (ton abonnement Claude)", engineApi: "API Anthropic (clé API, payé à l'usage)",
    apiKey: "Clé API Anthropic", model: "Modèle", modelDefault: "Par défaut", modelSonnet: "Claude Sonnet 5.5 (plus rapide)",
    modelHaiku: "Claude Haiku 5.5 (le plus rapide)", modelFable: "Claude Fable 5.2 (le plus puissant)", effort: "Réflexion",
    effLow: "Rapide (low)", effMedium: "Normal (medium)", effHigh: "Approfondi (high)", effXhigh: "Très approfondi (xhigh)",
    newPw: "Nouveau mot de passe", optional: "(optionnel)", keepPw: "laisser vide pour garder l'actuel", save: "Enregistrer", signOut: "Se déconnecter",
    needKey: "Renseigne ta clé API Anthropic dans ⚙️ Réglages", noClaude: "Claude Code est introuvable sur le PC",
    deskSaver: "🌙 Écran de veille actif — visible en direct ; le prochain clic ou la prochaine touche le fermera (sans être exécuté).",
    deskLocked: "🔒 PC verrouillé (ou fenêtre UAC) — l'écran ne peut pas être capturé.",
    uploading: "Envoi du fichier en cours…", uploadFailed: "Échec de l'envoi : ", remove: "Retirer", micDenied: "Micro refusé (HTTPS requis)",
    lockConfirm: "Verrouiller le PC ? Jarvis ne pourra plus voir l'écran tant qu'il n'est pas déverrouillé.",
    resetConfirm: "Nouvelle conversation ? Jarvis oubliera l'historique actuel.",
    pickClick: "Choisis « 👆 Clic » pour cliquer sur le PC",
    current: "(actuelle : {k})", none: "(aucune)",
    usage: "Depuis le démarrage : {i} tokens entrée · {o} sortie · {c} lus en cache",
    engineConfirm: "Changer de moteur démarre une nouvelle conversation. Continuer ?", saved: "Réglages enregistrés ✓",
    statusToast: "CPU {cpu}% · RAM {used}/{total} Go{gpu} · allumé depuis {up} h", mb: "Mo", kb: "Ko",
  },
};
const LANG = (navigator.language || "en").slice(0, 2).toLowerCase() in I18N ? (navigator.language || "en").slice(0, 2).toLowerCase() : "en";
function t(key, vars) {
  let s = (I18N[LANG] && I18N[LANG][key]) || I18N.en[key] || key;
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, v);
  return s;
}
function applyI18n() {
  document.documentElement.lang = LANG;
  $$("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $$("[data-i18n-ph]").forEach((el) => { el.placeholder = t(el.dataset.i18nPh); });
  $$("[data-i18n-title]").forEach((el) => { el.title = t(el.dataset.i18nTitle); el.setAttribute("aria-label", el.title); });
}
applyI18n();

// ------------------------------------------------------------------ api
async function api(path, opts = {}) {
  const o = { credentials: "same-origin", ...opts };
  if (o.json !== undefined) {
    o.method = o.method || "POST";
    o.headers = { "Content-Type": "application/json" };
    o.body = JSON.stringify(o.json);
  }
  const r = await fetch(path, o);
  if (r.status === 401) { showLogin(); throw new Error("auth"); }
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); msg = j.detail || j.error || msg; } catch {}
    throw new Error(msg);
  }
  const ct = r.headers.get("content-type") || "";
  return ct.includes("json") ? r.json() : r;
}

function toast(msg, ms = 2600) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.add("hidden"), ms);
}

// ---------------------------------------------------------------- login
function showLogin() {
  $("#app").classList.add("hidden");
  $("#login").classList.remove("hidden");
  if (S.es) { S.es.close(); S.es = null; }
  setTimeout(() => $("#login-pw").focus(), 50);
}

$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("#login-err").textContent = "";
  try {
    await api("/api/login", { json: { password: $("#login-pw").value } });
    $("#login-pw").value = "";
    boot();
  } catch (err) {
    if (err.message !== "auth") $("#login-err").textContent = err.message;
    else $("#login-err").textContent = t("wrongPw");
  }
});

// ----------------------------------------------------------------- boot
async function boot() {
  let st;
  try { st = await api("/api/state"); } catch { return; }
  $("#login").classList.add("hidden");
  $("#app").classList.remove("hidden");
  $("#msgs").innerHTML = "";
  S.tools = {}; S.toolBox = null; S.typingEl = null;
  S.seq = 0;
  for (const ev of st.events) handle(ev, true);
  S.seq = st.seq;
  setRunning(st.running);
  setSub(st.hostname);
  setDesktop(st.desktop);
  S.backend = st.backend;
  if (!st.has_key) toast(st.backend === "api" ? t("needKey") : t("noClaude"), 5000);
  connect();
  scrollDown(true);
}

// "Screen saver active" banner (dashboard + live view)
const DESK_TEXT = { "Screen-saver": "deskSaver", "Winlogon": "deskLocked" };
function setDesktop(name) {
  if (!name) return;
  S.desktop = name;
  const txt = DESK_TEXT[name] ? t(DESK_TEXT[name]) : "";
  $$(".desk-banner").forEach((el) => {
    el.textContent = txt || "";
    el.classList.toggle("hidden", !txt);
    el.classList.toggle("locked", name === "Winlogon");
  });
}

function setSub(host) { if (host) S.host = host; $("#sub-text").textContent = S.running ? t("working") : (S.host || t("online")); }

function connect() {
  if (S.es) S.es.close();
  const es = new EventSource(`/api/events?after=${S.seq}`);
  S.es = es;
  es.onopen = () => { $("#dot").className = "dot " + (S.running ? "busy" : "on"); };
  es.onmessage = (m) => {
    const ev = JSON.parse(m.data);
    if (ev.type === "desktop") { setDesktop(ev.name); return; } // outside the chat log (no seq)
    if (ev.seq <= S.seq) return;
    S.seq = ev.seq;
    handle(ev, false);
  };
  es.onerror = () => {
    $("#dot").className = "dot off";
    $("#sub-text").textContent = t("reconnecting");
    es.close();
    if (S.es === es) S.es = null;
    clearTimeout(connect._t);
    connect._t = setTimeout(async () => {
      try {
        const st = await api("/api/state");
        if (st.seq < S.seq) { boot(); return; } // server restarted
        setRunning(st.running); connect();
      } catch (e) { if (e.message !== "auth") connect._t = setTimeout(() => es.onerror(), 3000); }
    }, 2000);
  };
}

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && !$("#app").classList.contains("hidden") && !S.es) connect();
});

// ------------------------------------------------------------- rendering
function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function md(src) {
  const blocks = [];
  let s = String(src).replace(/```(\w*)\n?([\s\S]*?)```/g, (_, l, code) => {
    blocks.push(`<pre><code>${esc(code.replace(/\n$/, ""))}</code></pre>`);
    return `\u0000${blocks.length - 1}\u0000`;
  });
  s = esc(s);
  const inline = (t) => t
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/(^|\s)(https?:\/\/[^\s<]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
  const out = [];
  let list = null;
  for (const line of s.split("\n")) {
    const ul = line.match(/^\s*[-*•]\s+(.*)/), ol = line.match(/^\s*\d+[.)]\s+(.*)/);
    const h = line.match(/^#{1,4}\s+(.*)/);
    if (ul || ol) {
      const tag = ul ? "ul" : "ol";
      if (!list || list.tag !== tag) { if (list) out.push(`</${list.tag}>`); list = { tag }; out.push(`<${tag}>`); }
      out.push(`<li>${inline((ul || ol)[1])}</li>`);
      continue;
    }
    if (list) { out.push(`</${list.tag}>`); list = null; }
    if (h) out.push(`<p><strong>${inline(h[1])}</strong></p>`);
    else if (/^\u0000\d+\u0000$/.test(line.trim())) out.push(line.trim());
    else if (line.trim()) out.push(`<p>${inline(line)}</p>`);
  }
  if (list) out.push(`</${list.tag}>`);
  return out.join("").replace(/\u0000(\d+)\u0000/g, (_, i) => blocks[+i]);
}

const TOOL_ICONS = {
  screenshot: "📸", mouse: "🖱️", type_text: "⌨️", press_keys: "⌨️", hold_key: "⌨️", launch_app: "🚀", search_apps: "🔎",
  open_url: "🌐", windows: "🪟", processes: "⚙️", run_powershell: "💠", system_info: "📊", volume: "🔊", media: "⏯",
  clipboard: "📋", files: "📁", view_image: "🖼️", speak: "🗣️", power: "⚡", wait: "⏳",
  PowerShell: "💠", Bash: "💠", Read: "📄", Write: "📝", Edit: "📝", Glob: "🔎", Grep: "🔎", WebSearch: "🌐",
  WebFetch: "🌐", TodoWrite: "📋", Agent: "🤖", Task: "🤖", ToolSearch: "🧰",
};
const TOOL_NAMES_I18N = {
  en: {
    screenshot: "Screenshot", mouse: "Mouse", type_text: "Typing", press_keys: "Keys", hold_key: "Key held",
    launch_app: "Launch", search_apps: "App search", open_url: "Browser", windows: "Windows",
    processes: "Processes", run_powershell: "PowerShell", system_info: "System", volume: "Volume", media: "Media",
    clipboard: "Clipboard", files: "Files", view_image: "Image", speak: "Voice", power: "Power", wait: "Waiting",
    Read: "Read", Write: "Write", Edit: "Edit", Glob: "Search", Grep: "Search", WebSearch: "Web search",
    WebFetch: "Web page", TodoWrite: "Plan", Agent: "Sub-agent", Task: "Sub-agent", ToolSearch: "Loading tools",
  },
  fr: {
    screenshot: "Capture", mouse: "Souris", type_text: "Frappe", press_keys: "Touches", hold_key: "Touche maintenue",
    launch_app: "Lancement", search_apps: "Recherche d'apps", open_url: "Navigateur", windows: "Fenêtres",
    processes: "Processus", run_powershell: "PowerShell", system_info: "Système", volume: "Volume", media: "Média",
    clipboard: "Presse-papiers", files: "Fichiers", view_image: "Image", speak: "Voix", power: "Alimentation", wait: "Attente",
    Read: "Lecture", Write: "Écriture", Edit: "Modification", Glob: "Recherche", Grep: "Recherche", WebSearch: "Recherche web",
    WebFetch: "Page web", TodoWrite: "Plan", Agent: "Sous-agent", Task: "Sous-agent", ToolSearch: "Préparation des outils",
  },
};
const TOOL_NAMES = TOOL_NAMES_I18N[LANG] || TOOL_NAMES_I18N.en;

function add(el) {
  $("#empty").classList.add("hidden");
  const msgs = $("#msgs");
  if (S.typingEl && S.typingEl.parentNode) msgs.insertBefore(el, S.typingEl);
  else msgs.appendChild(el);
  return el;
}

function handle(ev, replay) {
  const near = isNearBottom();
  switch (ev.type) {
    case "reset":
      $("#msgs").innerHTML = ""; S.tools = {}; S.toolBox = null; S.typingEl = null;
      $("#empty").classList.remove("hidden");
      if (S.running) showTyping(true);
      break;
    case "user": {
      S.toolBox = null;
      const d = document.createElement("div");
      d.className = "msg user";
      const atts = (ev.attachments || []).map((a) => a.is_image && a.src
        ? `<img class="att" src="${esc(a.src)}" alt="">` : `<div class="small">📎 ${esc(a.name)}</div>`).join("");
      d.innerHTML = `<div class="bubble">${atts}${esc(ev.text || "")}</div>`;
      add(d);
      break;
    }
    case "assistant": {
      S.toolBox = null;
      const d = document.createElement("div");
      d.className = "msg assistant";
      d.innerHTML = `<div class="bubble">${md(ev.text)}</div>`;
      add(d);
      if (!replay && document.visibilityState !== "visible") notify(ev.text);
      break;
    }
    case "tool": {
      if (!S.toolBox) { S.toolBox = document.createElement("div"); S.toolBox.className = "tools"; add(S.toolBox); }
      const d = document.createElement("div");
      d.className = "tool running";
      d.innerHTML = `<span class="ic">${TOOL_ICONS[ev.name] || "🔧"}</span><span class="nm">${esc(TOOL_NAMES[ev.name] || ev.name)}</span>`
        + `<span class="arg">${esc(ev.input || "")}</span><span class="res"></span>`;
      d.onclick = () => d.classList.toggle("open");
      S.toolBox.appendChild(d);
      S.tools[ev.id] = d;
      break;
    }
    case "tool_done": {
      const d = S.tools[ev.id];
      if (d) {
        d.classList.remove("running");
        if (!ev.ok) d.classList.add("fail");
        d.querySelector(".res").textContent = ev.ok ? "✓" : "✗";
        d.title = ev.summary || "";
        if (ev.summary) d.querySelector(".arg").textContent += "  → " + ev.summary;
      }
      break;
    }
    case "image": {
      S.toolBox = null;
      const d = document.createElement("div");
      d.className = "shot";
      const img = document.createElement("img");
      img.loading = "lazy";
      img.src = ev.src;
      img.onclick = () => openViewer(ev.src);
      img.onload = () => { if (near) scrollDown(); };
      d.appendChild(img);
      add(d);
      break;
    }
    case "file": {
      S.toolBox = null;
      const a = document.createElement("a");
      a.className = "file"; a.href = ev.src; a.download = ev.name;
      a.innerHTML = `📄 <span>${esc(ev.name)}</span><span class="muted small">${fmtSize(ev.size)}</span><span>⬇️</span>`;
      add(a);
      break;
    }
    case "notice": { const d = document.createElement("div"); d.className = "notice"; d.textContent = ev.text; add(d); break; }
    case "error": { S.toolBox = null; const d = document.createElement("div"); d.className = "error"; d.textContent = "⚠️ " + ev.text; add(d); break; }
    case "status": if (!replay) setRunning(ev.running); return;
  }
  if (near || !replay) scrollDown();
}

function fmtSize(n) { return n > 1e6 ? (n / 1e6).toFixed(1) + " " + t("mb") : Math.max(1, Math.round(n / 1e3)) + " " + t("kb"); }
function isNearBottom() { const c = $("#chat"); return c.scrollHeight - c.scrollTop - c.clientHeight < 160; }
function scrollDown(instant) { const c = $("#chat"); requestAnimationFrame(() => c.scrollTo({ top: c.scrollHeight, behavior: instant ? "auto" : "smooth" })); }

function showTyping(on) {
  if (on && !S.typingEl) {
    S.typingEl = document.createElement("div");
    S.typingEl.className = "msg assistant";
    S.typingEl.innerHTML = `<div class="bubble typing"><span></span><span></span><span></span></div>`;
    $("#msgs").appendChild(S.typingEl);
    $("#empty").classList.add("hidden");
  } else if (!on && S.typingEl) { S.typingEl.remove(); S.typingEl = null; }
}

function setRunning(r) {
  S.running = r;
  $("#btn-send").classList.toggle("stop", r);
  $("#reactor").classList.toggle("busy", r);
  $("#dot").className = "dot " + (S.es ? (r ? "busy" : "on") : "off");
  setSub();
  showTyping(r);
  if (!r) S.toolBox = null;
}

function notify(text) {
  try {
    if ("Notification" in window && Notification.permission === "granted" && navigator.serviceWorker) {
      navigator.serviceWorker.ready.then((reg) => reg.showNotification("Jarvis", { body: text.slice(0, 180), icon: "/static/icon.svg", tag: "jarvis" }));
    }
  } catch {}
}

// ------------------------------------------------------------ composer
const input = $("#input");
input.addEventListener("input", autosize);
function autosize() { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 140) + "px"; }
input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing && window.matchMedia("(pointer: fine)").matches) {
    e.preventDefault(); $("#composer").requestSubmit();
  }
});

$("#composer").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (S.running) { try { await api("/api/stop", { json: {} }); } catch {} return; }
  const text = input.value.trim();
  if (!text && !S.attachments.length) return;
  if (S.attachments.some((a) => a.uploading)) { toast(t("uploading")); return; }
  const atts = S.attachments.map((a) => ({ file: a.file, name: a.name }));
  input.value = ""; autosize();
  S.attachments = []; renderAttachments();
  askNotifications();
  try { await api("/api/chat", { json: { text, attachments: atts } }); } // the "working" state arrives through the event stream
  catch (err) { if (err.message !== "auth") { toast(err.message); input.value = text; autosize(); } }
});

$$(".suggest button").forEach((b) => b.addEventListener("click", () => { input.value = t(b.dataset.sayKey); $("#composer").requestSubmit(); }));

function askNotifications() {
  if ("Notification" in window && Notification.permission === "default" && window.isSecureContext) {
    Notification.requestPermission().catch(() => {});
  }
}

// attachments
$("#btn-attach").addEventListener("click", () => $("#file-input").click());
$("#file-input").addEventListener("change", async (e) => {
  for (const f of e.target.files) {
    const a = { name: f.name, uploading: true, preview: f.type.startsWith("image/") ? URL.createObjectURL(f) : null };
    S.attachments.push(a); renderAttachments();
    const fd = new FormData(); fd.append("file", f);
    try {
      const r = await api("/api/upload", { method: "POST", body: fd });
      a.file = r.file; a.uploading = false;
    } catch (err) {
      S.attachments = S.attachments.filter((x) => x !== a); toast(t("uploadFailed") + err.message);
    }
    renderAttachments();
  }
  e.target.value = "";
});
function renderAttachments() {
  const row = $("#attach-row");
  row.classList.toggle("hidden", !S.attachments.length);
  row.innerHTML = "";
  S.attachments.forEach((a, i) => {
    const c = document.createElement("div");
    c.className = "chip";
    c.innerHTML = (a.preview ? `<img src="${a.preview}" alt="">` : "📎") + `<span>${esc(a.name.slice(0, 22))}${a.uploading ? " ⏳" : ""}</span><button aria-label="${t("remove")}">✕</button>`;
    c.querySelector("button").onclick = () => { S.attachments.splice(i, 1); renderAttachments(); };
    row.appendChild(c);
  });
}

// voice dictation (needs HTTPS — e.g. tailscale serve)
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
if (!SR) $("#btn-mic").classList.add("hidden");
else {
  let rec = null;
  $("#btn-mic").addEventListener("click", () => {
    if (rec) { rec.stop(); return; }
    rec = new SR();
    rec.lang = navigator.language || "en-US"; rec.interimResults = true; rec.continuous = false;
    const base = input.value ? input.value + " " : "";
    rec.onresult = (e) => {
      let t = ""; for (const r of e.results) t += r[0].transcript;
      input.value = base + t; autosize();
      if (e.results[e.results.length - 1].isFinal) { /* let the user review */ }
    };
    rec.onerror = (e) => { if (e.error === "not-allowed") toast(t("micDenied")); };
    rec.onend = () => { $("#btn-mic").classList.remove("rec"); rec = null; if (input.value.trim()) $("#composer").requestSubmit(); };
    $("#btn-mic").classList.add("rec");
    rec.start();
  });
}

// --------------------------------------------------------- quick actions
$$("#quick button").forEach((b) => b.addEventListener("click", async () => {
  const q = b.dataset.q;
  if (q === "live") return openLive();
  if (q === "lock" && !confirm(t("lockConfirm"))) return;
  try {
    const r = await api(`/api/quick/${q}`, { json: {} });
    if (q === "status") {
      const g = r.gpu ? ` · GPU ${r.gpu.split(",")[1]?.trim()}` : "";
      toast(t("statusToast", { cpu: r.cpu_percent, used: r.ram_used_gb, total: r.ram_total_gb, gpu: g, up: r.uptime_h }), 5000);
    } else if (r.result) toast(r.result);
  } catch (err) { if (err.message !== "auth") toast(err.message); }
}));

$("#btn-new").addEventListener("click", async () => {
  if (!confirm(t("resetConfirm"))) return;
  await api("/api/reset", { json: {} });
});

// ------------------------------------------------------------- viewer
function openViewer(src) { $("#viewer-img").src = src; $("#viewer").classList.remove("hidden"); }
$("#viewer").addEventListener("click", () => $("#viewer").classList.add("hidden"));

// -------------------------------------------------------------- live
const L = { on: false, mode: "view", timer: null, url: null, busy: false };
function openLive() { $("#live").classList.remove("hidden"); L.on = true; liveLoop(); }
$("#btn-live").addEventListener("click", openLive);
$("#live-close").addEventListener("click", () => { L.on = false; clearTimeout(L.timer); $("#live").classList.add("hidden"); });
$$("#live-mode button").forEach((b) => b.addEventListener("click", () => {
  $$("#live-mode button").forEach((x) => x.classList.toggle("on", x === b)); L.mode = b.dataset.mode;
}));
async function liveFrame() {
  if (L.busy) return; L.busy = true;
  try {
    const w = Math.min(1920, Math.round(window.innerWidth * (window.devicePixelRatio || 1)));
    const r = await fetch(`/api/screen?w=${w}&q=60&t=${Date.now()}`, { credentials: "same-origin" });
    if (r.status === 401) { showLogin(); L.on = false; return; }
    if (r.ok) {
      setDesktop(r.headers.get("X-Desktop"));
      const b = await r.blob(); const u = URL.createObjectURL(b);
      $("#live-img").src = u; if (L.url) URL.revokeObjectURL(L.url); L.url = u;
    }
  } catch {} finally { L.busy = false; }
}
async function liveLoop() {
  if (!L.on) return;
  if (document.visibilityState === "visible") await liveFrame();
  L.timer = setTimeout(liveLoop, +$("#live-fps").value);
}
async function sendInput(payload) {
  try { await api("/api/input", { json: payload }); } catch (err) { if (err.message !== "auth") toast(err.message); }
  setTimeout(liveFrame, 250);
}
$("#live-img").addEventListener("click", (e) => {
  if (L.mode === "view") { toast(t("pickClick")); return; }
  const r = e.target.getBoundingClientRect();
  const x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
  const t = $("#live-tap"); const sr = $("#live-stage").getBoundingClientRect();
  t.style.left = (e.clientX - sr.left + $("#live-stage").scrollLeft) + "px"; t.style.top = (e.clientY - sr.top + $("#live-stage").scrollTop) + "px";
  t.classList.remove("hidden"); t.style.animation = "none"; void t.offsetWidth; t.style.animation = "";
  sendInput({ type: L.mode, x, y });
});
$$(".keys button[data-k]").forEach((b) => b.addEventListener("click", () => sendInput({ type: "keys", keys: b.dataset.k })));
$$(".keys button[data-scroll]").forEach((b) => b.addEventListener("click", () => sendInput({ type: b.dataset.scroll, x: 0.5, y: 0.5, amount: 4 })));
$("#live-type").addEventListener("submit", (e) => {
  e.preventDefault(); const t = $("#live-text").value; if (!t) return;
  $("#live-text").value = ""; sendInput({ type: "text", text: t });
});

// ------------------------------------------------------------ settings
$("#btn-settings").addEventListener("click", async () => {
  const s = await api("/api/settings");
  $("#set-backend").value = s.backend; $("#set-model").value = s.model || ""; $("#set-effort").value = s.effort;
  $("#key-row").classList.toggle("hidden", s.backend !== "api");
  $("#key-hint").textContent = s.api_key_hint ? t("current", { k: s.api_key_hint }) : t("none");
  $("#set-key").value = ""; $("#set-pw").value = "";
  try {
    const st = await api("/api/state");
    const u = st.usage; $("#usage").textContent = t("usage", { i: u.input.toLocaleString(), o: u.output.toLocaleString(), c: u.cache_read.toLocaleString() });
  } catch {}
  $("#settings").classList.remove("hidden");
});
$("#set-backend").addEventListener("change", (e) => $("#key-row").classList.toggle("hidden", e.target.value !== "api"));
$("#set-cancel").addEventListener("click", () => $("#settings").classList.add("hidden"));
$("#settings").addEventListener("click", (e) => { if (e.target.id === "settings") $("#settings").classList.add("hidden"); });
$("#set-save").addEventListener("click", async () => {
  try {
    const nb = $("#set-backend").value;
    if (nb !== S.backend && !confirm(t("engineConfirm"))) return;
    await api("/api/settings", { json: { backend: nb, api_key: $("#set-key").value, model: $("#set-model").value, effort: $("#set-effort").value, new_password: $("#set-pw").value } });
    S.backend = nb; toast(t("saved")); $("#settings").classList.add("hidden");
  } catch (err) { toast(err.message); }
});
$("#logout").addEventListener("click", async () => { await api("/api/logout", { json: {} }).catch(() => {}); showLogin(); $("#settings").classList.add("hidden"); });

// ----------------------------------------------------------------- PWA
if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("/sw.js").catch(() => {});

boot();
