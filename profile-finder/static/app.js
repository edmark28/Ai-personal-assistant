// Profile Finder front end: search box, results, recent searches (kept on this phone only).
const $ = (s) => document.querySelector(s);
const form = $("#form"), input = $("#q"), go = $("#go"), hint = $("#hint");
const statusEl = $("#status"), results = $("#results");
let mode = "username";

const HINTS = {
  username: "Looks on 29 sites for a profile with this exact username. You can paste a profile link too.",
  name: "Gives you people-search links on each platform, plus usernames this person might use.",
};
const COLORS = {
  Facebook: "#1877f2", Instagram: "#e1306c", TikTok: "#111", "X (Twitter)": "#000", LinkedIn: "#0a66c2",
  Threads: "#000", Snapchat: "#f7c600", Pinterest: "#e60023", Twitch: "#9146ff", YouTube: "#ff0000",
  Reddit: "#ff4500", Telegram: "#229ed9", Bluesky: "#0085ff", Mastodon: "#6364ff", SoundCloud: "#ff5500",
  Vimeo: "#1ab7ea", Linktree: "#43e660", Patreon: "#f96854", Medium: "#000", Behance: "#1769ff",
  Dribbble: "#ea4c89", GitHub: "#24292f", GitLab: "#fc6d26", DEV: "#0a0a0a", "Hacker News": "#ff6600",
  Steam: "#1b2838", "Chess.com": "#81b64c", Lichess: "#555", Duolingo: "#58cc02", "All of Google": "#4285f4",
};
const LABEL = { found: "Found", manual: "Check", unknown: "Unclear", not_found: "None", invalid: "N/A" };

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const badge = (site) => `<span class="badge" style="background:${COLORS[site] || "#3a4560"}">${esc(site.replace(/[^A-Za-z]/g, "")[0] || "?")}</span>`;

function setMode(m) {
  mode = m;
  document.querySelectorAll(".mode").forEach((b) => b.classList.toggle("on", b.dataset.mode === m));
  input.placeholder = m === "name" ? "e.g. Juan Dela Cruz" : "e.g. juandelacruz";
  input.autocapitalize = m === "name" ? "words" : "off";
  hint.textContent = HINTS[m];
}
document.querySelectorAll(".mode").forEach((b) => b.addEventListener("click", () => { setMode(b.dataset.mode); input.focus(); }));

// --- recent searches ---
const RECENT_KEY = "pf_recent";
const loadRecent = () => { try { return JSON.parse(localStorage.getItem(RECENT_KEY)) || []; } catch { return []; } };
function saveRecent(q, m) {
  const list = [{ q, m }, ...loadRecent().filter((r) => !(r.q === q && r.m === m))].slice(0, 8);
  localStorage.setItem(RECENT_KEY, JSON.stringify(list));
  renderRecent();
}
function renderRecent() {
  const list = loadRecent();
  $("#recent").hidden = !list.length;
  $("#recentList").innerHTML = list.map((r, i) =>
    `<button class="chip" data-i="${i}">${esc(r.q)}<small>${r.m === "name" ? "name" : "@"}</small></button>`).join("")
    + (list.length ? `<button class="chip" id="clearRecent"><small>Clear</small></button>` : "");
  $("#recentList").querySelectorAll("[data-i]").forEach((b) => b.onclick = () => {
    const r = list[b.dataset.i]; setMode(r.m); input.value = r.q; run();
  });
  const clear = $("#clearRecent");
  if (clear) clear.onclick = () => { localStorage.removeItem(RECENT_KEY); renderRecent(); };
}

// --- search ---
async function run() {
  const q = input.value.trim();
  if (!q) { input.focus(); return; }
  input.blur();
  go.disabled = true;
  results.innerHTML = "";
  statusEl.hidden = false;
  statusEl.innerHTML = `<div class="spinner"></div>${mode === "name" ? "Building search links…" : `Checking sites for <b>&nbsp;@${esc(q.replace(/^@/, ""))}</b>…`}`;
  try {
    const r = await fetch(`/api/search?mode=${mode}&q=${encodeURIComponent(q)}`);
    const data = await r.json();
    if (!r.ok || data.error) throw new Error(data.error || "Search failed.");
    statusEl.hidden = true;
    saveRecent(data.query, data.mode);
    data.mode === "name" ? showName(data) : showUsername(data);
  } catch (e) {
    statusEl.innerHTML = `<span class="error">${esc(e.message === "Failed to fetch" ? "Can't reach the Profile Finder server. Is it running on your computer?" : e.message)}</span>`;
  } finally {
    go.disabled = false;
  }
}
form.addEventListener("submit", (e) => { e.preventDefault(); run(); });

function row(x) {
  return `<a class="item ${x.status === "not_found" || x.status === "invalid" ? "dim" : ""}" href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">
    ${badge(x.site)}<div class="meta"><b>${esc(x.site)}</b><span>${esc(x.url.replace(/^https?:\/\/(www\.)?/, ""))}</span></div>
    <span class="pill ${x.status}">${LABEL[x.status]}</span></a>`;
}

let lastText = "";
function showUsername(d) {
  const by = (st) => d.results.filter((x) => x.status === st);
  const found = by("found"), manual = by("manual"), unknown = by("unknown"), rest = [...by("not_found"), ...by("invalid")];
  lastText = `Profiles for @${d.query}\n` + found.map((x) => `${x.site}: ${x.url}`).join("\n")
    + (manual.length ? `\n\nTo check by hand:\n` + manual.map((x) => `${x.site}: ${x.url}`).join("\n") : "");
  results.innerHTML = `
    <div class="summary">
      <div class="stat found"><b>${found.length}</b><span>found</span></div>
      <div class="stat manual"><b>${manual.length}</b><span>check yourself</span></div>
      <div class="stat"><b>${rest.length}</b><span>not on site</span></div>
    </div>
    ${found.length ? `<h2>Found</h2><div class="list">${found.map(row).join("")}</div>` : `<h2>Found</h2><p class="hint">No checked site has a profile named @${esc(d.query)}.</p>`}
    ${manual.length ? `<h2>Check yourself</h2><p class="hint">These sites block automatic checks. Tap to see whether the profile is there.</p><div class="list">${manual.map(row).join("")}</div>` : ""}
    ${unknown.length ? `<h2>Couldn't tell</h2><div class="list">${unknown.map(row).join("")}</div>` : ""}
    ${rest.length ? `<details><summary>Not found on ${rest.length} sites</summary><div class="list">${rest.map(row).join("")}</div></details>` : ""}
    <div class="actions"><button class="btn" id="share">Share results</button><button class="btn" id="again">Check again</button></div>`;
  $("#again").onclick = run;
  $("#share").onclick = share;
}

function showName(d) {
  lastText = `Search links for "${d.query}"\n` + d.links.map((l) => `${l.site}: ${l.url}`).join("\n");
  results.innerHTML = `
    <h2>Search each platform</h2>
    <div class="list">${d.links.map((l) => `
      <div class="item">${badge(l.site)}
        <a class="meta" href="${esc(l.url)}" target="_blank" rel="noopener noreferrer" style="color:inherit;text-decoration:none">
          <b>${esc(l.site)}</b><span>Search people named “${esc(d.query)}”</span></a>
        ${l.alt ? `<a class="alt" href="${esc(l.alt)}" target="_blank" rel="noopener noreferrer">Google</a>` : ""}
      </div>`).join("")}</div>
    ${d.guesses.length ? `<h2>Usernames they might use</h2><p class="hint">Tap one to check it on every site.</p>
      <div class="chips">${d.guesses.map((g) => `<button class="chip" data-g="${esc(g)}">@${esc(g)}</button>`).join("")}</div>` : ""}
    <div class="actions"><button class="btn" id="share">Share links</button></div>`;
  results.querySelectorAll("[data-g]").forEach((b) => b.onclick = () => { setMode("username"); input.value = b.dataset.g; run(); });
  $("#share").onclick = share;
}

async function share() {
  try {
    if (navigator.share) await navigator.share({ title: "Profile Finder", text: lastText });
    else { await navigator.clipboard.writeText(lastText); $("#share").textContent = "Copied"; }
  } catch { /* cancelled */ }
}

setMode("username");
renderRecent();
const shared = new URLSearchParams(location.search).get("q");
if (shared) { setMode(shared.includes(" ") ? "name" : "username"); input.value = shared; run(); }
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
