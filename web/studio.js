/* Creator Studio: TikTok content pipeline + TikTok Shop affiliate tracker. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const json = async (path, opts = {}) => {
    const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
    if (r.status === 401) { location.href = "/login"; throw new Error("Please log in."); }
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.error || `${path} ${r.status}`);
    return body;
  };
  const post = (path, body = {}) => json(path, { method: "POST", body: JSON.stringify(body) });

  const STAGES = ["idea", "scripted", "filmed", "edited", "posted"];
  const NICHE_CLASS = { "car accessories": "n-car", "men's skincare": "n-skin", gadgets: "n-gad" };
  let data = null, currentItem = null;
  const cur = () => data?.currency ?? "";
  const money = (v) => { const n = Number(v || 0); return `${cur()}${n.toLocaleString(undefined, { minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 })}`; };
  const fmtWhen = (iso) => iso ? new Date(iso).toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "";

  /* ---------- Open / close / tabs ---------- */
  function tab(name) {
    document.querySelectorAll(".st-tabs [data-tab]").forEach((b) => b.classList.toggle("on", b.dataset.tab === name));
    document.querySelectorAll("#studio [data-pane]").forEach((p) => (p.hidden = p.dataset.pane !== name));
  }
  async function open(which = "pipeline") {
    $("studio").hidden = false;
    tab(which);
    await load();
  }
  function close() { $("studio").hidden = true; window.lyraRefreshHud?.(); }
  $("studioBtn").onclick = () => open();
  $("studioClose").onclick = close;
  $("studio").addEventListener("click", (e) => { if (e.target.id === "studio") close(); });
  window.addEventListener("keydown", (e) => { if (e.code === "Escape" && !$("studio").hidden) close(); });
  document.querySelectorAll(".st-tabs [data-tab]").forEach((b) => (b.onclick = () => tab(b.dataset.tab)));
  window.LyraStudio = { open };

  async function load() {
    try { data = await json("/api/creator"); } catch (e) { $("board").innerHTML = `<div class="empty">Couldn't load: ${esc(e.message)}</div>`; return; }
    $("stMonth").textContent = data.summary.month;
    renderBoard(); renderProducts(); renderEarnings();
    loadWeekly();
    if (currentItem) showItem(currentItem.id);
  }

  /* ---------- Pipeline ---------- */
  function renderBoard() {
    const active = data.products.filter((p) => p.active);
    $("ideaProduct").innerHTML = `<option value="">No product</option>` +
      active.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join("");
    const st = data.pipeline.stages;
    $("board").innerHTML = STAGES.map((s) => `
      <div class="lane"><h3>${s}<span>${st[s].length}</span></h3>
        ${st[s].map((it) => `<button class="card ${NICHE_CLASS[it.niche] || ""}" data-item="${esc(it.id)}">${esc(it.idea)}
          <small>${esc(it.product || it.niche || "")}</small>
          ${it.film_at && s !== "posted" ? `<small class="when">🎬 ${esc(fmtWhen(it.film_at))}</small>` : ""}
          ${it.post_at && s !== "posted" ? `<small class="when">📤 ${esc(fmtWhen(it.post_at))}</small>` : ""}
          ${s === "posted" && it.posted ? `<small>Posted ${esc(it.posted)}</small>` : ""}
        </button>`).join("") || `<div class="empty">—</div>`}
      </div>`).join("");
    $("board").hidden = !!currentItem;
  }
  $("board").addEventListener("click", (e) => { const c = e.target.closest("[data-item]"); if (c) showItem(c.dataset.item); });

  $("ideaForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    await post("/api/content", { idea: f.get("idea"), product: f.get("product") });
    e.target.reset(); load();
  });

  const copyBtn = (key) => `<button class="copy" data-copy="${key}">COPY</button>`;
  async function showItem(id) {
    let it;
    try { it = await json(`/api/content/${encodeURIComponent(id)}`); } catch { currentItem = null; renderBoard(); return; }
    currentItem = it;
    $("board").hidden = true; $("ideaForm").hidden = true;
    const v = $("itemView"); v.hidden = false;
    const list = (arr, tag = "ul") => arr?.length ? `<${tag}>${arr.map((x) => `<li>${esc(x)}</li>`).join("")}</${tag}>` : `<div class="empty">—</div>`;
    const captionFull = [it.caption, (it.hashtags || []).join(" ")].filter(Boolean).join("\n\n");
    v.innerHTML = `
      <div class="bar"><button class="btn-line" data-act="back">← Board</button>
        <select data-act="stage">${STAGES.map((s) => `<option ${s === it.stage ? "selected" : ""}>${s}</option>`).join("")}</select>
        <input data-act="url" placeholder="TikTok link (when posted)" value="${esc(it.video_url || "")}">
        ${it.hooks?.length ? `<select data-act="hook" title="Which hook did you use? The weekly report compares them.">
          ${it.hooks.map((h, i) => `<option value="${i + 1}" ${h === it.hook_used ? "selected" : ""}>Hook ${i + 1}</option>`).join("")}
          ${it.hook_used && !it.hooks.includes(it.hook_used) ? `<option selected>custom</option>` : ""}</select>` : ""}
        <button class="btn-line" data-act="script">${it.script ? "Rewrite script" : "Write script"}</button>
        <select data-act="len"><option value="15">15s</option><option value="30" selected>30s</option><option value="45">45s</option><option value="60">60s</option></select>
        <button class="btn-line" data-act="delete">Delete</button>
        <span class="muted small" data-act="msg"></span></div>
      <h3>${esc(it.idea)}</h3>
      <div class="meta">${esc([it.product, it.niche, it.angle].filter(Boolean).join(" · ") || "No product linked")}
        ${it.film_at ? ` · 🎬 ${esc(fmtWhen(it.film_at))}` : ""}${it.post_at ? ` · 📤 ${esc(fmtWhen(it.post_at))}` : ""}
        ${it.video_url ? ` · <a href="${esc(it.video_url)}" target="_blank" rel="noopener">view on TikTok</a>` : ""}</div>
      ${it.hooks?.length ? `<div class="block"><header><label>Hooks (pick one)</label>${it.hook_used ? `<span class="muted small">Used: ${esc(it.hook_used)}</span>` : ""}</header>${list(it.hooks, "ol")}</div>` : ""}
      ${it.script ? `
        <div class="block"><header><label>Script</label>${copyBtn("script")}</header><pre>${esc(it.script)}</pre></div>
        <div class="two">
          <div class="block"><header><label>Shot list</label></header>${list(it.shots, "ol")}</div>
          <div class="block"><header><label>On-screen text</label></header>${list(it.onscreen_text)}</div>
        </div>
        <div class="block"><header><label>Caption + hashtags</label>${copyBtn("caption")}</header><pre>${esc(captionFull)}</pre></div>
        <div class="block"><header><label>Before you post</label></header>${list(it.checklist)}</div>`
      : `<div class="empty">No script yet. Hit “Write script” and ${esc(document.title.split(" ")[0] || "Lyra")} will write the hooks, script, shot list, caption, hashtags and disclosure.</div>`}
      <div class="muted small">To book filming or posting, ask: “Schedule filming for this tomorrow at 3pm, post Friday at 7pm.” (#${esc(it.id)})</div>`;
    v.querySelectorAll("[data-copy]").forEach((b) => (b.onclick = async () => {
      const text = b.dataset.copy === "script" ? it.script : captionFull;
      try { await navigator.clipboard.writeText(text); b.textContent = "COPIED"; b.classList.add("done"); } catch { b.textContent = "SELECT & COPY"; }
      setTimeout(() => { b.textContent = "COPY"; b.classList.remove("done"); }, 1800);
    }));
  }

  $("itemView").addEventListener("click", async (e) => {
    const act = e.target.dataset.act, it = currentItem, msg = $("itemView").querySelector('[data-act="msg"]');
    if (!act || !it) return;
    if (act === "back") { currentItem = null; $("itemView").hidden = true; $("ideaForm").hidden = false; $("board").hidden = false; load(); }
    if (act === "delete" && confirm(`Delete “${it.idea}”?`)) {
      await json(`/api/content/${it.id}`, { method: "DELETE" });
      currentItem = null; $("itemView").hidden = true; $("ideaForm").hidden = false; load();
    }
    if (act === "script") {
      e.target.disabled = true; msg.textContent = "Writing… this takes up to a minute.";
      const len = Number($("itemView").querySelector('[data-act="len"]').value);
      try { await post(`/api/content/${it.id}/script`, { length_sec: len }); await showItem(it.id); }
      catch (err) { msg.textContent = err.message; e.target.disabled = false; }
    }
  });
  $("itemView").addEventListener("change", async (e) => {
    const it = currentItem; if (!it) return;
    if (["stage", "url", "hook"].includes(e.target.dataset.act)) {
      const v = $("itemView"), hook = v.querySelector('[data-act="hook"]');
      await post(`/api/content/${it.id}/stage`, { stage: v.querySelector('[data-act="stage"]').value, video_url: v.querySelector('[data-act="url"]').value,
        hook: e.target.dataset.act === "hook" ? hook.value : "" });
      showItem(it.id); window.lyraRefreshHud?.();
    }
  });

  /* ---------- Products ---------- */
  const PILL = { ok: "ok", broken: "broken", "maybe unavailable": "maybe", unknown: "unknown", unchecked: "unchecked", "no link": "none" };
  function renderProducts() {
    const ps = data.products;
    $("productTable").innerHTML = ps.length ? `<table>
      <thead><tr><th>Product</th><th>Niche</th><th>Price</th><th>Comm.</th><th>Earned (all time)</th><th>Link</th><th></th></tr></thead>
      <tbody>${ps.map((p) => `<tr class="${p.active ? "" : "off"}">
        <td><b>${esc(p.name)}</b>${p.notes ? `<div class="muted small">${esc(p.notes)}</div>` : ""}</td>
        <td>${esc(p.niche)}</td><td>${p.price ? money(p.price) : "—"}</td><td>${p.commission_rate ? p.commission_rate + "%" : "—"}</td>
        <td><b>${money(p.earned_total)}</b><div class="muted small">${p.orders_total} orders</div></td>
        <td>${p.link ? `<a href="${esc(p.link)}" target="_blank" rel="noopener"><span class="pill ${PILL[p.link_status] || "unknown"}" title="${esc(p.link_detail || "")}${p.link_checked ? " · checked " + esc(p.link_checked) : ""}">${esc(p.link_status)}</span></a>` : `<span class="pill none">no link</span>`}</td>
        <td><button class="copy" data-toggle="${esc(p.id)}">${p.active ? "PAUSE" : "RESUME"}</button></td></tr>`).join("")}</tbody></table>`
      : `<div class="empty">No products yet. Add the TikTok Shop products you promote above, or tell Lyra: “Add the Dashcam 4K Pro, car accessories, ₱1,899, 12% commission.”</div>`;
  }
  $("productTable").addEventListener("click", async (e) => {
    const id = e.target.dataset.toggle; if (!id) return;
    await post(`/api/products/${id}/active`); load();
  });
  $("productForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.target));
    f.price = Number(f.price || 0); f.commission_rate = Number(f.commission_rate || 0);
    await post("/api/products", f); e.target.reset(); load();
  });
  $("checkLinks").onclick = async () => {
    $("checkLinks").disabled = true; $("checkMsg").textContent = "Checking each link…";
    try {
      const r = await post("/api/products/check");
      const c = r.counts || {};
      $("checkMsg").textContent = r.error ? r.error : `Checked ${r.checked}: ${c.ok || 0} ok, ${(c.broken || 0) + (c["maybe unavailable"] || 0)} problems, ${c.unknown || 0} couldn't tell (TikTok sometimes blocks automated checks).`;
    } catch (err) { $("checkMsg").textContent = err.message; }
    $("checkLinks").disabled = false; load();
  };

  /* ---------- Earnings ---------- */
  function bars(entries) {
    if (!entries.length) return `<div class="empty">No earnings this month yet.</div>`;
    const max = Math.max(1, ...entries.map(([, v]) => v));
    return entries.map(([k, v]) => `<div class="cat"><span title="${esc(k)}">${esc(k)}</span><div class="bar" style="width:${(100 * v) / max}%"></div><b>${money(v)}</b></div>`).join("");
  }
  function renderEarnings() {
    const s = data.summary;
    const ch = s.change_pct == null ? "—" : `${s.change_pct >= 0 ? "▲" : "▼"} ${Math.abs(s.change_pct)}%`;
    $("earnStats").innerHTML = `
      <div><label>Commission</label><b>${money(s.commission)}</b></div>
      <div><label>Orders</label><b>${s.orders}</b></div>
      <div><label>Sales (GMV)</label><b>${money(s.gmv)}</b></div>
      <div><label>vs last month</label><b>${ch}</b><span class="muted small">${money(s.previous_month_commission)} last month</span></div>`;
    $("earnTop").innerHTML = bars(s.top_products.map((p) => [p.product, p.commission]));
    $("earnNiche").innerHTML = bars(Object.entries(s.by_niche));
  }
  /* ---------- Weekly insights ---------- */
  let weekly = null;
  const addedIdeas = new Set();
  const delta = (pct) => pct == null ? "" : `<span class="delta ${pct >= 0 ? "up" : "down"}">${pct >= 0 ? "▲" : "▼"} ${Math.abs(pct)}%</span>`;
  const compact = (n) => Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 }).format(n || 0);
  const ul = (arr) => arr?.length ? `<ul>${arr.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : `<div class="empty">—</div>`;

  async function loadWeekly() {
    try { weekly = await json("/api/weekly"); } catch { weekly = null; }
    renderWeekly();
  }
  function renderWeekly() {
    const box = $("weekly");
    if (!weekly || !weekly.data) {
      $("weeklyMeta").textContent = "";
      box.innerHTML = `<div class="empty">No report yet. It's generated automatically every week, or hit “Generate report”. It compares your hooks, products and niches using TikTok views and your affiliate sales.</div>`;
      $("weeklySpeak").hidden = true; return;
    }
    const d = weekly.data, t = d.totals, ins = weekly.insights, c = d.currency;
    const m = (v) => v == null ? "—" : `${c}${Number(v).toLocaleString(undefined, { minimumFractionDigits: v % 1 ? 2 : 0, maximumFractionDigits: 2 })}`;
    $("weeklyMeta").textContent = `${d.period.start} → ${d.period.end} · generated ${weekly.generated}`;
    $("weeklySpeak").hidden = !ins;
    const fc = d.follower_change;
    box.innerHTML = `
      ${ins ? `<div class="wk-head">${esc(ins.headline)}</div>` : weekly.error ? `<div class="empty">${esc(weekly.error)}</div>` : ""}
      <div class="wk-kpis">
        <div><label>Videos</label><b>${t.videos}</b>${delta(t.videos_change_pct)}</div>
        <div><label>Views</label><b>${compact(t.views)}</b>${delta(t.views_change_pct)}</div>
        <div><label>Avg views</label><b>${compact(t.avg_views)}</b>${delta(t.avg_views_change_pct)}</div>
        <div><label>Engagement</label><b>${t.engagement_rate}%</b></div>
        <div><label>Commission</label><b>${m(t.commission)}</b>${delta(t.commission_change_pct)} <span class="muted small">${t.orders} orders</span></div>
        <div><label>Followers</label><b>${fc == null ? "—" : (fc >= 0 ? "+" : "") + compact(fc)}</b></div>
      </div>
      ${ins ? `<div class="wk-cols">
        <div class="block win"><label>Wins</label>${ul(ins.wins)}</div>
        <div class="block flop"><label>Flops</label>${ul(ins.flops)}</div>
        <div class="block"><label>Hook lessons</label>${ul(ins.hook_lessons)}</div>
        <div class="block"><label>Product moves</label>${ul(ins.product_moves)}</div>
      </div>
      <label>Next week</label>
      <div class="wk-ideas">${ins.next_week.map((x, i) => `<div><b>${esc(x.idea)}</b><em>“${esc(x.hook)}”</em>
        <span class="muted small">${esc(x.product || "")}</span><br>${addedIdeas.has(weekly.generated + i) ? `<span class="muted small">Added to pipeline ✓</span>` : `<button class="copy" data-add-idea="${i}">+ ADD TO PIPELINE</button>`}</div>`).join("")}</div>` : ""}
      <label>Hooks, best first</label>
      <div class="st-table"><table><thead><tr><th>Hook</th><th class="num">Views</th><th class="num">Engage</th><th class="num">Shares</th><th>Product</th><th class="num">Sales</th></tr></thead>
        <tbody>${d.hooks.map((h) => `<tr><td class="hook">${esc(h.hook)}${h.source === "caption" ? ` <span class="muted small">(caption)</span>` : ""}</td>
          <td class="num"><b>${compact(h.views)}</b></td><td class="num">${h.engagement_rate}%</td><td class="num">${h.share_rate}%</td>
          <td>${esc(h.product || "—")}</td><td class="num">${m(h.commission)}</td></tr>`).join("") || `<tr><td colspan="6" class="muted">No videos posted in this period.</td></tr>`}</tbody></table></div>
      <label style="margin-top:14px">Products</label>
      <div class="st-table"><table><thead><tr><th>Product</th><th class="num">Commission</th><th class="num">Orders</th><th class="num">Videos</th><th class="num">Views</th><th class="num">Per 1K views</th></tr></thead>
        <tbody>${d.products.map((p) => `<tr><td><b>${esc(p.product)}</b><div class="muted small">${esc(p.niche)}</div></td>
          <td class="num"><b>${m(p.commission)}</b></td><td class="num">${p.orders}</td><td class="num">${p.videos}</td>
          <td class="num">${compact(p.views)}</td><td class="num">${m(p.commission_per_1k_views)}</td></tr>`).join("") || `<tr><td colspan="6" class="muted">No sales or product videos in this period.</td></tr>`}</tbody></table></div>
      ${d.idle_products.length ? `<p class="muted small">No videos or sales this week: ${esc(d.idle_products.join(", "))}</p>` : ""}
      ${d.pipeline.stuck.length ? `<p class="muted small">Stuck in the pipeline: ${esc(d.pipeline.stuck.map((s) => `${s.idea} (${s.stage})`).join(", "))}</p>` : ""}
      ${d.notes.length ? `<ul class="wk-notes">${d.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}`;
  }
  $("weekly").addEventListener("click", async (e) => {
    const i = e.target.dataset.addIdea; if (i == null || !weekly?.insights) return;
    const x = weekly.insights.next_week[Number(i)];
    e.target.disabled = true;
    await post("/api/content", { idea: x.idea, product: x.product || "", angle: `Hook to try: ${x.hook}` });
    addedIdeas.add(weekly.generated + i); load();
  });
  $("weeklyNew").onclick = async () => {
    $("weeklyNew").disabled = true; $("weeklyMeta").textContent = "Crunching your week… this can take a minute.";
    let failed = "";
    try {
      const r = await post("/api/weekly");
      if (r.data) weekly = r; else failed = r.error || "Couldn't build the report.";
    } catch (err) { failed = err.message; }
    $("weeklyNew").disabled = false; renderWeekly();
    if (failed) $("weeklyMeta").textContent = failed;
  };
  $("weeklySpeak").onclick = () => weekly?.insights && window.lyraSpeak?.(weekly.insights.spoken_summary);

  $("csvFile").addEventListener("change", async (e) => {
    const file = e.target.files[0]; if (!file) return;
    $("importMsg").textContent = "Importing…";
    try {
      const r = await post("/api/affiliate/import", { filename: file.name, text: await file.text() });
      $("importMsg").textContent = r.ok
        ? `Imported ${r.imported} orders (${money(r.commission)}), skipped ${r.skipped_duplicates} already imported.` +
          (r.unmatched_products.length ? ` Not in your catalog: ${r.unmatched_products.slice(0, 3).join(", ")}${r.unmatched_products.length > 3 ? "…" : ""}` : "")
        : r.error;
    } catch (err) { $("importMsg").textContent = err.message; }
    e.target.value = ""; load();
  });
})();
