/* LYRA HUD — voice loop, orb animation and live panels. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const api = async (path, opts = {}) => {
    const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
    if (r.status === 401) { location.href = "/login"; throw new Error("logged out"); }
    if (!r.ok && r.status !== 204) throw new Error(`${path} ${r.status}`);
    return r;
  };

  const cfg = { name: "Lyra", wake_words: ["lyra", "hey lyra"] };
  let state = "idle";          // idle | listening | thinking | speaking
  let muted = false;
  let audioCtx, analyser, freq, micAnalyser, micFreq;

  /* ---------------- State ---------------- */
  const STATE_TEXT = { idle: "STANDBY", listening: "LISTENING", thinking: "PROCESSING", speaking: "SPEAKING" };
  function setState(s) {
    state = s;
    document.body.dataset.state = s;
    $("stateText").textContent = STATE_TEXT[s];
  }

  /* ---------------- Clock ---------------- */
  function tickClock() {
    const d = new Date();
    $("clockTime").textContent = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    $("clockDate").textContent = d.toLocaleDateString([], { weekday: "long", month: "short", day: "numeric", year: "numeric" });
  }
  setInterval(tickClock, 1000); tickClock();

  /* ---------------- Transcript ---------------- */
  function addMsg(who, text) {
    const el = document.createElement("div");
    el.className = `msg ${who}`;
    el.innerHTML = `<span class="who">${who === "ai" ? esc(cfg.name) : "You"}</span>${esc(text)}`;
    $("transcript").appendChild(el);
    while ($("transcript").children.length > 30) $("transcript").firstChild.remove();
    $("transcript").scrollTop = 1e9;
  }

  /* ---------------- Voice output ---------------- */
  const voiceEl = $("voice");
  function ensureAudio() {
    if (audioCtx) return;
    audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    const src = audioCtx.createMediaElementSource(voiceEl);
    analyser = audioCtx.createAnalyser(); analyser.fftSize = 256;
    freq = new Uint8Array(analyser.frequencyBinCount);
    src.connect(analyser); analyser.connect(audioCtx.destination);
  }

  function pickBrowserVoice() {
    const vs = speechSynthesis.getVoices();
    const prefs = [/Aria|Jenny|Ava|Sonia|Natasha/i, /Samantha|Zira|Female|Google US English|Google UK English Female/i];
    for (const p of prefs) { const v = vs.find((x) => p.test(x.name)); if (v) return v; }
    return vs.find((v) => v.lang.startsWith("en")) || null;
  }

  function stopSpeaking() {
    voiceEl.pause(); voiceEl.removeAttribute("src");
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    if (state === "speaking") setState("idle");
  }

  async function speak(text) {
    if (muted || !text) { setState("idle"); return; }
    setState("speaking");
    duck();
    try {
      const r = await api("/api/tts", { method: "POST", body: JSON.stringify({ text }) });
      if (r.status === 204) throw new Error("browser voice");
      const url = URL.createObjectURL(await r.blob());
      voiceEl.src = url;
      await new Promise((res) => { voiceEl.onended = voiceEl.onerror = voiceEl.onpause = res; voiceEl.play().catch(res); });
      URL.revokeObjectURL(url);
    } catch {
      await new Promise((res) => {
        const u = new SpeechSynthesisUtterance(text);
        const v = pickBrowserVoice(); if (v) u.voice = v;
        u.rate = 1.02; u.pitch = 1.08; u.onend = u.onerror = res;
        speechSynthesis.speak(u);
      });
    }
    unduck();
    if (state === "speaking") setState("idle");
  }

  /* ---------------- Talking to the brain ---------------- */
  let busy = false;
  async function send(text) {
    text = text.trim();
    if (!text || busy) return;
    busy = true;
    stopSpeaking();
    duck();
    addMsg("user", text);
    setState("thinking");
    try {
      const r = await api("/api/chat", { method: "POST", body: JSON.stringify({ text }) });
      const { reply } = await r.json();
      addMsg("ai", reply);
      busy = false;
      await speak(reply);
      setTimeout(refreshHud, 500); // her actions may have changed tasks/finance
    } catch (e) {
      addMsg("ai", "I lost connection to my core. Is the server running?");
      setState("idle");
    } finally { busy = false; unduck(); refreshMusic(); }
  }

  $("chatForm").addEventListener("submit", (e) => {
    e.preventDefault(); const t = $("chatInput").value; $("chatInput").value = ""; send(t);
  });

  /* ---------------- Speech recognition: wake word + push-to-talk ---------------- */
  // Browsers only allow the microphone on this PC (localhost) or over HTTPS, so on a phone over Wi-Fi
  // you type, or use your keyboard's dictation mic. Lyra still speaks her replies.
  const SR = window.isSecureContext ? (window.SpeechRecognition || window.webkitSpeechRecognition) : null;
  const touch = window.matchMedia("(pointer: coarse)").matches;
  let rec = null, recRunning = false;
  let ptt = false, pttBuffer = "", lastInterim = "";
  let awaitingCommand = false, awaitTimer = null;

  const wakeOn = () => $("wakeToggle").checked;
  const wantListening = () => wakeOn() || ptt;

  function findWake(text) {
    const t = text.toLowerCase();
    let best = null;
    for (const w of [...cfg.wake_words].sort((a, b) => b.length - a.length)) {
      const re = new RegExp(`\\b${w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "i");
      const m = re.exec(t);
      if (m && (best === null || m.index < best.index)) best = { index: m.index, end: m.index + m[0].length };
    }
    return best;
  }

  function startRec() {
    if (!rec || recRunning || !wantListening()) return;
    try { rec.start(); recRunning = true; } catch { /* already started */ }
  }

  function initRecognition() {
    if (!SR) {
      document.body.classList.add("no-mic");
      $("hintText").textContent = window.isSecureContext ? "Voice input needs Chrome or Edge — you can still type."
        : "Type below, or tap the 🎤 on your keyboard to dictate";
      $("dotMic").className = "dot err";
      return;
    }
    rec = new SR();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = navigator.language || "en-US";

    rec.onstart = () => { $("dotMic").className = "dot on"; };
    rec.onerror = (e) => { if (e.error === "not-allowed") { $("dotMic").className = "dot err"; $("hintText").textContent = "Microphone blocked — allow it in the address bar."; } };
    rec.onend = () => { recRunning = false; $("dotMic").className = "dot"; if (wantListening()) setTimeout(startRec, 250); };

    rec.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const r = e.results[i], text = r[0].transcript;
        if (r.isFinal) onFinal(text); else interim += text;
      }
      lastInterim = interim;
      if (ptt || awaitingCommand) $("interim").textContent = (pttBuffer + " " + interim).trim();
      else if (interim && findWake(interim) && state === "idle") { setState("listening"); $("interim").textContent = interim; }
    };
  }

  function onFinal(text) {
    if (ptt) { pttBuffer = (pttBuffer + " " + text).trim(); return; }
    if (state === "speaking" || state === "thinking") return; // don't hear herself
    if (awaitingCommand) {
      awaitingCommand = false; clearTimeout(awaitTimer); $("interim").textContent = "";
      send(text); return;
    }
    if (!wakeOn()) return;
    const w = findWake(text);
    if (!w) { if (state === "listening") setState("idle"); $("interim").textContent = ""; return; }
    const command = text.slice(w.end).replace(/^[\s,.!?]+/, "").trim();
    $("interim").textContent = "";
    if (command.split(/\s+/).length >= 2) { send(command); return; }
    // Just her name — she's listening for the follow-up.
    awaitingCommand = true; setState("listening"); chime();
    clearTimeout(awaitTimer);
    awaitTimer = setTimeout(() => { awaitingCommand = false; if (state === "listening") setState("idle"); $("interim").textContent = ""; }, 8000);
  }

  function pttDown() {
    if (ptt) return;
    stopSpeaking();
    ptt = true; pttBuffer = ""; lastInterim = "";
    duck();
    $("pttBtn").classList.add("active"); setState("listening");
    startRec();
  }
  function pttUp() {
    if (!ptt) return;
    $("pttBtn").classList.remove("active");
    setTimeout(() => { // let the last words finalize
      const text = (pttBuffer + " " + (lastInterim || "")).trim();
      ptt = false; pttBuffer = ""; $("interim").textContent = "";
      if (!wakeOn() && rec) rec.stop();
      if (text) send(text); else setState("idle");
      unduck();
    }, 650);
  }
  $("pttBtn").addEventListener("pointerdown", (e) => { e.preventDefault(); pttDown(); });
  window.addEventListener("pointerup", pttUp);
  window.addEventListener("keydown", (e) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "");
    if (e.code === "Space" && !e.repeat && !typing && $("studio").hidden) { e.preventDefault(); pttDown(); }
    if (e.code === "Escape") stopSpeaking();
  });
  window.addEventListener("keyup", (e) => { if (e.code === "Space" && ptt) { e.preventDefault(); pttUp(); } });
  $("wakeToggle").addEventListener("change", () => {
    try { localStorage.setItem("lyra.wake", $("wakeToggle").checked ? "1" : "0"); } catch {}
    if (wakeOn()) startRec(); else if (rec && !ptt) rec.stop();
    updateHint();
  });
  function updateHint() {
    if (!SR) return;
    const hold = touch ? "hold the mic" : "hold SPACE";
    $("hintText").textContent = wakeOn() ? `Say "${cfg.name}" or ${hold} to talk` : `Hold ${touch ? "the mic" : "SPACE or the mic"} to talk`;
  }

  function chime() {
    if (!audioCtx || muted) return;
    const o = audioCtx.createOscillator(), g = audioCtx.createGain();
    o.frequency.setValueAtTime(880, audioCtx.currentTime);
    o.frequency.exponentialRampToValueAtTime(1320, audioCtx.currentTime + 0.12);
    g.gain.setValueAtTime(0.08, audioCtx.currentTime);
    g.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + 0.3);
    o.connect(g); g.connect(audioCtx.destination); o.start(); o.stop(audioCtx.currentTime + 0.3);
  }

  /* ---------------- Orb ---------------- */
  const orb = $("orb"), ctx = orb.getContext("2d");
  let t0 = performance.now(), level = 0;
  const COLORS = { idle: [63, 224, 255], listening: [77, 255, 180], thinking: [168, 123, 255], speaking: [255, 95, 168] };
  let col = [...COLORS.idle];

  function audioLevel() {
    let src = null, arr = null;
    if (state === "speaking" && analyser) { src = analyser; arr = freq; }
    else if (state === "listening" && micAnalyser) { src = micAnalyser; arr = micFreq; }
    if (!src) return 0;
    src.getByteFrequencyData(arr);
    let sum = 0; for (let i = 2; i < 48; i++) sum += arr[i];
    return Math.min(1, sum / (46 * 160));
  }

  function drawOrb(now) {
    const dpr = window.devicePixelRatio || 1;
    const w = orb.clientWidth, h = orb.clientHeight;
    if (orb.width !== w * dpr) { orb.width = w * dpr; orb.height = h * dpr; }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const t = (now - t0) / 1000, cx = w / 2, cy = h * 0.45, R = Math.min(w, h) * 0.3;
    const target = COLORS[state];
    col = col.map((c, i) => c + (target[i] - c) * 0.08);
    const rgb = (a) => `rgba(${col[0] | 0},${col[1] | 0},${col[2] | 0},${a})`;
    let lv = audioLevel();
    if (state === "thinking") lv = 0.25 + 0.15 * Math.sin(t * 6);
    if (state === "speaking" && !analyser) lv = 0.3 + 0.25 * Math.abs(Math.sin(t * 9));
    level += (lv - level) * 0.25;

    // outer rotating arcs
    ctx.lineCap = "round";
    const rings = [
      { r: R * 1.42, w: 1, segs: 60, speed: 0.05, len: 0.6 },
      { r: R * 1.28, w: 2, segs: 3, speed: -0.25, len: 0.55 },
      { r: R * 1.18, w: 1.2, segs: 8, speed: 0.4, len: 0.3 },
    ];
    for (const ring of rings) {
      ctx.strokeStyle = rgb(ring.w > 1.5 ? 0.6 : 0.35); ctx.lineWidth = ring.w;
      const step = (Math.PI * 2) / ring.segs;
      for (let i = 0; i < ring.segs; i++) {
        const a = i * step + t * ring.speed * (state === "thinking" ? 4 : 1);
        ctx.beginPath(); ctx.arc(cx, cy, ring.r, a, a + step * ring.len); ctx.stroke();
      }
    }

    // audio-reactive waveform ring
    ctx.beginPath();
    const N = 120;
    for (let i = 0; i <= N; i++) {
      const a = (i / N) * Math.PI * 2;
      const n = Math.sin(a * 6 + t * 3) * 0.5 + Math.sin(a * 11 - t * 2.2) * 0.35 + Math.sin(a * 3 + t * 1.3) * 0.4;
      const r = R * (1 + 0.025 * n + level * 0.22 * (0.6 + 0.4 * Math.sin(a * 9 + t * 8)));
      const x = cx + Math.cos(a) * r, y = cy + Math.sin(a) * r;
      i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    }
    ctx.strokeStyle = rgb(0.95); ctx.lineWidth = 2; ctx.shadowBlur = 24; ctx.shadowColor = rgb(1); ctx.stroke(); ctx.shadowBlur = 0;

    // core glow
    const breathe = 1 + 0.04 * Math.sin(t * 1.6) + level * 0.35;
    const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 0.95 * breathe);
    g.addColorStop(0, "rgba(255,255,255,0.95)");
    g.addColorStop(0.12, rgb(0.85));
    g.addColorStop(0.45, rgb(0.22));
    g.addColorStop(1, rgb(0));
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, R * 0.95 * breathe, 0, Math.PI * 2); ctx.fill();

    // particles
    for (let i = 0; i < 36; i++) {
      const a = i * 2.4 + t * (0.15 + (i % 5) * 0.03);
      const r = R * (1.55 + 0.25 * Math.sin(t * 0.7 + i));
      ctx.fillStyle = rgb(0.25 + 0.5 * ((i * 7) % 10) / 10);
      ctx.fillRect(cx + Math.cos(a) * r, cy + Math.sin(a) * r * 0.92, 1.6, 1.6);
    }

    // crosshair ticks
    ctx.strokeStyle = rgb(0.4); ctx.lineWidth = 1;
    for (let i = 0; i < 4; i++) {
      const a = i * Math.PI / 2;
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(a) * R * 1.5, cy + Math.sin(a) * R * 1.5);
      ctx.lineTo(cx + Math.cos(a) * R * 1.62, cy + Math.sin(a) * R * 1.62);
      ctx.stroke();
    }
    requestAnimationFrame(drawOrb);
  }
  requestAnimationFrame(drawOrb);

  /* ---------------- Panels ---------------- */
  const WX = {
    sun: '<svg viewBox="0 0 64 64" fill="none" stroke="#ffc65c" stroke-width="3"><circle cx="32" cy="32" r="11"/><g stroke-linecap="round"><path d="M32 6v8M32 50v8M6 32h8M50 32h8M13.6 13.6l5.7 5.7M44.7 44.7l5.7 5.7M13.6 50.4l5.7-5.7M44.7 19.3l5.7-5.7"/></g></svg>',
    cloud: '<svg viewBox="0 0 64 64" fill="none" stroke="#8eeeff" stroke-width="3"><path d="M20 46h26a10 10 0 0 0 0-20 14 14 0 0 0-27 4 8 8 0 0 0 1 16Z"/></svg>',
    partly: '<svg viewBox="0 0 64 64" fill="none" stroke-width="3"><circle cx="24" cy="22" r="9" stroke="#ffc65c"/><path stroke="#8eeeff" d="M22 50h24a9 9 0 0 0 0-18 12 12 0 0 0-23 3 7.5 7.5 0 0 0-1 15Z"/></svg>',
    rain: '<svg viewBox="0 0 64 64" fill="none" stroke-width="3"><path stroke="#8eeeff" d="M20 38h26a10 10 0 0 0 0-20 14 14 0 0 0-27 4 8 8 0 0 0 1 16Z"/><path stroke="#a87bff" stroke-linecap="round" d="M24 46l-3 8M34 46l-3 8M44 46l-3 8"/></svg>',
    storm: '<svg viewBox="0 0 64 64" fill="none" stroke-width="3"><path stroke="#8eeeff" d="M20 36h26a10 10 0 0 0 0-20 14 14 0 0 0-27 4 8 8 0 0 0 1 16Z"/><path stroke="#ffc65c" stroke-linejoin="round" d="M34 38l-6 10h8l-5 10"/></svg>',
    snow: '<svg viewBox="0 0 64 64" fill="none" stroke-width="3"><path stroke="#8eeeff" d="M20 38h26a10 10 0 0 0 0-20 14 14 0 0 0-27 4 8 8 0 0 0 1 16Z"/><g fill="#fff" stroke="none"><circle cx="24" cy="50" r="2.5"/><circle cx="34" cy="54" r="2.5"/><circle cx="44" cy="50" r="2.5"/></g></svg>',
    fog: '<svg viewBox="0 0 64 64" fill="none" stroke="#8eeeff" stroke-width="3" stroke-linecap="round"><path d="M12 26h40M8 34h48M14 42h36"/></svg>',
  };
  const wxKind = (c) => c === 0 || c === 1 ? "sun" : c === 2 ? "partly" : c === 3 ? "cloud" : c < 50 ? "fog" : c < 70 || (c >= 80 && c < 90) ? "rain" : c < 80 ? "snow" : "storm";
  const unconfigured = (what, how) => `<div class="empty">${what} not connected. ${how}</div>`;
  const money = (cur, v) => `${cur}${Number(v || 0).toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
  const compact = (n) => Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 }).format(n || 0);

  function renderLocation(l) {
    if (!l || l.error) { $("locText").textContent = "Location unavailable"; return; }
    $("locText").textContent = [l.city, l.country].filter(Boolean).join(", ") || `${l.lat?.toFixed(2)}, ${l.lon?.toFixed(2)}`;
  }

  function renderWeather(w) {
    if (!w || w.error) { $("wxCond").textContent = "Weather unavailable"; return; }
    $("wxIcon").innerHTML = WX[wxKind(w.code)];
    $("wxTemp").textContent = w.temp; $("wxUnit").textContent = w.unit;
    $("wxCond").textContent = w.condition.replace(/^./, (c) => c.toUpperCase());
    $("wxFeels").textContent = `${w.feels_like}${w.unit}`;
    $("wxHum").textContent = `${w.humidity}%`;
    $("wxWind").textContent = w.wind;
    $("wxForecast").innerHTML = w.forecast.map((f, i) => `
      <div class="fc"><div class="d">${i === 0 ? "Today" : new Date(f.date + "T12:00").toLocaleDateString([], { weekday: "short" })}</div>
      <div class="c">${esc(f.condition)}</div><div class="t">${f.high}° / ${f.low}°</div><div class="r">☂ ${f.rain_chance ?? 0}%</div></div>`).join("");
  }

  function renderMail(m) {
    if (!m || m.error) { $("mailList").innerHTML = `<div class="empty">Mail error: ${esc(m?.error)}</div>`; return; }
    if (!m.configured) { $("mailList").innerHTML = unconfigured("Mail", "Add <code>MAIL_USER</code> and <code>MAIL_PASSWORD</code> to .env."); return; }
    $("mailCount").textContent = m.unread;
    $("mailList").innerHTML = m.messages.length ? m.messages.slice(0, 6).map((x) => `
      <li><span class="t">${esc(x.subject)}</span><span class="s">${esc(x.from_name)} · ${esc(x.snippet)}</span></li>`).join("")
      : `<div class="empty">Inbox zero. Nice.</div>`;
  }

  function renderTasks(ts) {
    if (!Array.isArray(ts)) { $("taskList").innerHTML = `<div class="empty">Tasks unavailable</div>`; return; }
    $("taskCount").textContent = ts.length;
    const today = new Date().toISOString().slice(0, 10);
    $("taskList").innerHTML = ts.length ? ts.slice(0, 7).map((t) => `
      <li class="task ${t.priority === "high" ? "hi" : ""} ${t.due && t.due.slice(0, 10) < today ? "overdue" : ""}" data-id="${esc(t.id)}" title="Click to complete">
        <span class="box"></span><span class="t">${esc(t.title)}</span><span class="meta">${esc(t.due || "")}</span></li>`).join("")
      : `<div class="empty">No open tasks. Say "${esc(cfg.name)}, remind me to…"</div>`;
  }
  $("taskList").addEventListener("click", async (e) => {
    const li = e.target.closest("li.task"); if (!li) return;
    li.style.opacity = .3; await api(`/api/tasks/${li.dataset.id}/done`, { method: "POST" }); refreshHud();
  });

  function renderFinance(f) {
    if (!f || f.error) return;
    $("finMonth").textContent = f.month;
    if (!f.configured) { $("finCats").innerHTML = unconfigured("Finance", "Drop a <code>data/transactions.csv</code> or tell her your expenses."); }
    $("finSpent").textContent = money(f.currency, f.spent);
    $("finIncome").textContent = money(f.currency, f.income);
    $("finNet").textContent = money(f.currency, f.net);
    const pct = f.budget_used_pct ?? 0;
    $("finBar").style.width = `${Math.min(pct, 100)}%`;
    $("finBar").classList.toggle("over", pct >= 100);
    $("finBudgetText").textContent = f.budget ? `${pct}% of ${money(f.currency, f.budget)} monthly budget` : "Set MONTHLY_BUDGET in .env to track a budget";
    const cats = Object.entries(f.by_category || {}).slice(0, 5);
    const max = Math.max(1, ...cats.map(([, v]) => v));
    if (f.configured) $("finCats").innerHTML = cats.map(([k, v]) => `
      <div class="cat"><span>${esc(k)}</span><div class="bar" style="width:${(100 * v) / max}%"></div><b>${money(f.currency, v)}</b></div>`).join("");
  }

  function renderSocial(s) {
    if (!s || s.error) { $("social").innerHTML = `<div class="empty">TikTok error: ${esc(s?.error)}</div>`; return; }
    if (!s.configured) { $("social").innerHTML = unconfigured("TikTok", "Run <code>python scripts/tiktok_auth.py</code>."); return; }
    const p = s.profile, d = s.follower_change;
    $("social").innerHTML = `
      <div class="soc-stats">
        <div><label>Followers</label><b>${compact(p.follower_count)}</b><span class="delta ${d >= 0 ? "up" : "down"}">${d >= 0 ? "▲" : "▼"} ${compact(Math.abs(d))}</span></div>
        <div><label>Likes</label><b>${compact(p.likes_count)}</b></div>
        <div><label>Videos</label><b>${compact(p.video_count)}</b></div>
      </div>
      <ul class="list">${s.videos.slice(0, 3).map((v) => `<li><span class="t">${esc(v.title)}</span>
        <span class="s">▶ ${compact(v.views)} · ♥ ${compact(v.likes)} · 💬 ${compact(v.comments)} · ↗ ${compact(v.shares)}</span></li>`).join("")}</ul>`;
  }

  function renderNews(n) {
    if (!Array.isArray(n) || !n.length) { $("ticker").innerHTML = "<span>News feed unavailable</span>"; return; }
    $("ticker").innerHTML = n.map((x) => `<span><em>${esc(x.source || "•")}</em>${esc(x.title)}</span>`).join("");
  }

  const spoken = new Set();
  function renderAlerts(alerts) {
    $("alerts").innerHTML = (alerts || []).slice(0, 6).map((a) => `<div class="alert ${a.level}" title="${esc(a.text)}">${esc(a.text)}</div>`).join("");
    for (const a of (alerts || []).slice().reverse()) {
      if (a.speak && !spoken.has(a.id) && Date.now() / 1000 - a.ts < 3600) {
        spoken.add(a.id);
        api(`/api/alerts/${a.id}/spoken`, { method: "POST" });
        if (state === "idle") { addMsg("ai", a.text); speak(a.text); }
      }
    }
  }

  function renderCalendar(c) {
    if (!c || c.error) { $("calList").innerHTML = `<div class="empty">Calendar error: ${esc(c?.error)}</div>`; return; }
    if (!c.configured) { $("calList").innerHTML = unconfigured("Google Calendar", "Run <code>python scripts/google_auth.py</code>."); return; }
    $("calCount").textContent = c.events.length || "";
    if (!c.events.length) { $("calList").innerHTML = `<div class="empty">Nothing scheduled in the next two days.</div>`; return; }
    const now = Date.now(), dayKey = (d) => d.toDateString();
    const today = dayKey(new Date()), tomorrow = dayKey(new Date(now + 864e5));
    let lastDay = "", nextMarked = false, html = "";
    for (const e of c.events.slice(0, 7)) {
      const s = new Date(e.all_day ? e.start + "T00:00" : e.start), en = new Date(e.all_day ? e.end + "T00:00" : e.end);
      const dk = dayKey(s);
      if (dk !== lastDay) {
        lastDay = dk;
        html += `<li class="day">${dk === today ? "Today" : dk === tomorrow ? "Tomorrow" : s.toLocaleDateString([], { weekday: "long" })}</li>`;
      }
      const isNow = s <= now && now < en;
      const isNext = !isNow && !nextMarked && s > now && !e.all_day;
      if (isNext) nextMarked = true;
      const t = (d) => d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
      const mins = Math.round((s - now) / 60000);
      const rel = isNow ? "now" : isNext && mins < 180 ? `in ${mins < 60 ? mins + "m" : Math.round(mins / 6) / 10 + "h"}` : "";
      html += `<li class="${isNow ? "now" : isNext ? "next" : ""}">
        <span class="when">${e.all_day ? "All day" : `${t(s)} – ${t(en)}`}${rel ? `<em>${rel}</em>` : ""}</span>
        <span class="what">${esc(e.title)}</span>${e.location ? `<span class="where">${esc(e.location)}</span>` : ""}</li>`;
    }
    $("calList").innerHTML = html;
  }

  /* Spotify: now playing, controls, and ducking while Lyra talks */
  let music = null, musicAt = 0;
  const DUCK_VOL = 20;
  let duckDepth = 0, duckRestore = null;
  async function musicCmd(action, value) {
    const r = await fetch("/api/spotify", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action, value }) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok && action !== "volume") addMsg("ai", j.message || "Spotify didn't respond.");
    return j;
  }
  function duck() {
    if (duckDepth++ > 0) return;
    if (!music?.playing || music.volume == null || music.volume <= DUCK_VOL) return;
    duckRestore = music.volume;
    musicCmd("volume", DUCK_VOL);
  }
  async function unduck() {
    duckDepth = Math.max(0, duckDepth - 1);
    if (duckDepth > 0 || duckRestore == null) return;
    const v = duckRestore; duckRestore = null;
    try { // don't undo a volume change she made on purpose
      const cur = await (await api("/api/spotify")).json();
      if (cur.volume === DUCK_VOL) await musicCmd("volume", v);
    } catch {}
  }
  function renderMusic() {
    const m = music, el = $("pMusic");
    const on = m && m.configured && !m.error;
    el.classList.toggle("off", !on || !m.track);
    el.classList.toggle("playing", !!(on && m.playing));
    if (!on) {
      $("musTrack").textContent = m?.error ? "Spotify unavailable" : "Not connected";
      $("musArtist").innerHTML = m?.error ? esc(m.error) : "Run <code>python scripts/spotify_auth.py</code>";
      return;
    }
    $("musTrack").textContent = m.track || "Nothing playing";
    $("musArtist").textContent = m.track ? `${m.artist} · ${m.album}` : `Say "${cfg.name}, play some music"`;
    $("musDevice").textContent = m.device ? `· ${m.device}` : "";
    $("musArt").style.backgroundImage = m.art ? `url("${m.art}")` : "";
    $("musIcon").setAttribute("d", m.playing ? "M6 5h4v14H6zm8 0h4v14h-4z" : "M8 5v14l11-7z");
    const prog = m.progress_ms + (m.playing ? Date.now() - musicAt : 0);
    $("musBar").style.width = m.duration_ms ? `${Math.min(100, (100 * prog) / m.duration_ms)}%` : "0";
  }
  async function refreshMusic() {
    try { music = await (await api("/api/spotify")).json(); musicAt = Date.now(); } catch { music = null; }
    renderMusic();
  }
  document.querySelectorAll("[data-mus]").forEach((b) => b.addEventListener("click", async () => {
    const a = b.dataset.mus;
    const action = a === "toggle" ? (music?.playing ? "pause" : "resume") : a;
    const r = await musicCmd(action);
    if (a === "like" && r.ok) { b.classList.add("liked"); setTimeout(() => b.classList.remove("liked"), 2500); }
    setTimeout(refreshMusic, 400);
  }));

  function renderAffiliate(a) {
    const el = $("affStrip");
    if (!a || a.error || !a.configured) {
      el.innerHTML = a && !a.error ? `Affiliate tracker: add your TikTok Shop products in <b>Creator Studio</b>` : ""; return;
    }
    const ch = a.change_pct == null ? "" : ` <span class="delta ${a.change_pct >= 0 ? "up" : "down"}">${a.change_pct >= 0 ? "▲" : "▼"} ${Math.abs(a.change_pct)}%</span>`;
    const bad = a.link_issues?.length ? `<span class="warn">⚠ ${a.link_issues.length} link${a.link_issues.length > 1 ? "s" : ""}</span>` : "";
    el.innerHTML = `Affiliate this month: <b>${money(a.currency, a.commission)}</b>${ch} · ${a.orders} orders${bad}`;
  }
  $("affStrip").addEventListener("click", () => window.LyraStudio?.open("earnings"));

  let latestReport = null;
  function renderReport(r) { latestReport = r; }

  async function refreshHud() {
    try {
      const d = await (await api("/api/hud")).json();
      $("dotNet").className = "dot on";
      renderLocation(d.location); renderWeather(d.weather); renderMail(d.mail); renderTasks(d.tasks);
      renderFinance(d.finance); renderSocial(d.tiktok); renderCalendar(d.calendar); renderNews(d.news); renderAlerts(d.alerts); renderReport(d.report);
      renderAffiliate(d.affiliate);
    } catch { $("dotNet").className = "dot err"; }
  }

  /* PC: fast refresh + sparkline */
  const cpuHist = [];
  function setRing(name, v, label) {
    const el = document.querySelector(`[data-ring="${name}"]`);
    const pct = v == null ? 0 : Math.max(0, Math.min(100, v));
    el.querySelector(".bar").style.strokeDashoffset = 264 - (264 * pct) / 100;
    el.querySelector("b").textContent = v == null ? "—" : label ?? `${Math.round(v)}%`;
    el.classList.toggle("warn", pct >= 75 && pct < 90);
    el.classList.toggle("crit", pct >= 90);
  }
  async function refreshPc() {
    try {
      const s = await (await api("/api/pc")).json();
      setRing("cpu", s.cpu); setRing("ram", s.ram); setRing("disk", s.disk); setRing("gpu", s.gpu?.util ?? null);
      $("sysHost").textContent = s.host;
      const rows = [
        ["Memory", `${s.ram_used_gb}/${s.ram_total_gb} GB`],
        ["Disk free", `${s.disk_free_gb} GB`],
        ["CPU temp", s.cpu_temp ? `${Math.round(s.cpu_temp)}°C` : "n/a"],
        ["Battery", s.battery == null ? "AC" : `${s.battery}%${s.plugged ? " ⚡" : ""}`],
        ["Net ↓", `${s.net_down_kbps} KB/s`], ["Net ↑", `${s.net_up_kbps} KB/s`],
        ["Uptime", `${s.uptime_h} h`], ["GPU", s.gpu ? `${s.gpu.temp}°C` : "n/a"],
      ];
      $("sysList").innerHTML = rows.map(([k, v]) => `<div><span>${k}</span><b>${esc(v)}</b></div>`).join("");
      cpuHist.push(s.cpu); if (cpuHist.length > 60) cpuHist.shift();
      drawSpark();
    } catch { /* server down */ }
  }
  function drawSpark() {
    const c = $("cpuSpark"), x = c.getContext("2d"), w = (c.width = c.clientWidth), h = c.height;
    x.clearRect(0, 0, w, h);
    const grad = x.createLinearGradient(0, 0, 0, h); grad.addColorStop(0, "rgba(63,224,255,.35)"); grad.addColorStop(1, "rgba(63,224,255,0)");
    x.beginPath(); x.moveTo(0, h);
    cpuHist.forEach((v, i) => x.lineTo((i / 59) * w, h - (v / 100) * (h - 4)));
    x.lineTo(((cpuHist.length - 1) / 59) * w, h); x.closePath(); x.fillStyle = grad; x.fill();
    x.beginPath(); cpuHist.forEach((v, i) => { const px = (i / 59) * w, py = h - (v / 100) * (h - 4); i ? x.lineTo(px, py) : x.moveTo(px, py); });
    x.strokeStyle = "#3fe0ff"; x.lineWidth = 1.5; x.stroke();
  }

  /* ---------------- Briefing ---------------- */
  function openBriefing() {
    $("briefing").hidden = false;
    if (latestReport) {
      $("briefText").textContent = latestReport.text; $("briefDate").textContent = latestReport.date;
    } else { $("briefText").textContent = "No briefing yet today. Tap “Generate new”."; }
  }
  $("briefBtn").onclick = openBriefing;
  $("briefClose").onclick = () => { $("briefing").hidden = true; };
  $("briefSpeak").onclick = () => latestReport && speak(latestReport.text);
  $("briefNew").onclick = async () => {
    $("briefText").textContent = `${cfg.name} is gathering everything for you…`; setState("thinking");
    try {
      latestReport = await (await api("/api/report", { method: "POST" })).json();
      openBriefing(); speak(latestReport.text);
    } catch { $("briefText").textContent = "Couldn't generate the briefing."; setState("idle"); }
  };
  $("muteBtn").onclick = () => { muted = !muted; $("muteBtn").textContent = muted ? "Unmute voice" : "Mute voice"; if (muted) stopSpeaking(); };

  /* ---------------- Boot ---------------- */
  async function boot() {
    try { Object.assign(cfg, await (await api("/api/config")).json()); } catch {}
    document.querySelectorAll("[data-name]").forEach((el) => (el.textContent = cfg.name.toUpperCase()));
    if (cfg.remote) { document.body.classList.add("remote"); $("phoneBtn").hidden = true; $("logoutBtn").hidden = false; }
    document.title = `${cfg.name.toUpperCase()} HUD`;
    $("chatInput").placeholder = `Type to ${cfg.name}…`;
    try { if (localStorage.getItem("lyra.wake") === "0") $("wakeToggle").checked = false; } catch {}
    updateHint();
    refreshHud(); refreshPc();
    refreshMusic();
    setInterval(refreshHud, 60000); setInterval(refreshPc, 3000);
    setInterval(refreshMusic, 5000); setInterval(renderMusic, 1000);
    if ("speechSynthesis" in window) speechSynthesis.getVoices();
  }

  $("bootBtn").onclick = async () => {
    $("boot").classList.add("gone");
    ensureAudio();
    try {
      if (!SR) throw new Error("no microphone here");
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const s = audioCtx.createMediaStreamSource(stream);
      micAnalyser = audioCtx.createAnalyser(); micAnalyser.fftSize = 256;
      micFreq = new Uint8Array(micAnalyser.frequencyBinCount); s.connect(micAnalyser);
    } catch { $("dotMic").className = "dot err"; }
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (p) => api("/api/location", { method: "POST", body: JSON.stringify({ lat: p.coords.latitude, lon: p.coords.longitude, accuracy: p.coords.accuracy }) }).then(refreshHud),
        () => {}, { enableHighAccuracy: true, timeout: 15000 });
    }
    initRecognition(); startRec();
    const h = new Date().getHours();
    const part = h < 12 ? "morning" : h < 18 ? "afternoon" : "evening";
    const greet = `Good ${part}${cfg.user ? ", " + cfg.user : ""}. I'm online and listening.`;
    addMsg("ai", greet); speak(greet);
  };

  /* ---------------- Phone ---------------- */
  $("phoneBtn").onclick = async () => {
    $("phone").hidden = false; $("phoneBody").textContent = "Checking…";
    try {
      const p = await (await api("/api/phone")).json();
      $("phoneBody").innerHTML = p.enabled && p.urls.length ? `
        <div class="qr">${p.qr}</div>
        <ol class="steps">
          <li>Connect your phone to the <b>same Wi-Fi</b> as this PC.</li>
          <li>Scan the code with your camera, or open <b class="url">${esc(p.urls[0])}</b></li>
          <li>Log in with your <code>LYRA_PASSWORD</code>.</li>
          <li>Add it to your home screen: Chrome menu ⋮ → <i>Add to Home screen</i>, or Safari share ↑ → <i>Add to Home Screen</i>.</li>
        </ol>
        ${p.urls.length > 1 ? `<p class="small">Other addresses for this PC: ${p.urls.slice(1).map(esc).join(", ")}</p>` : ""}
        <p class="small">Doesn't load? Windows Firewall is probably blocking it: right-click <code>scripts\\allow_phone_access.bat</code> → Run as administrator.</p>`
        : `<p>${esc(p.reason || "Couldn't find this PC on your home network. Is it connected to Wi-Fi or a router?")}</p>
        <ol class="steps"><li>Open the <code>.env</code> file and set <code>PHONE_ACCESS=true</code> and <code>LYRA_PASSWORD=</code> a password of 8+ characters.</li>
        <li>Restart ${esc(cfg.name)} (run <code>scripts\\stop_lyra.bat</code>, then start her again).</li><li>Click <b>Phone</b> again for the QR code.</li></ol>`;
    } catch { $("phoneBody").textContent = "Couldn't get the phone setup info."; }
  };
  $("phoneClose").onclick = () => { $("phone").hidden = true; };
  $("phone").addEventListener("click", (e) => { if (e.target.id === "phone") $("phone").hidden = true; });
  $("logoutBtn").onclick = async () => { await fetch("/logout", { method: "POST" }); location.href = "/login"; };

  window.lyraRefreshHud = refreshHud;
  window.lyraSpeak = (text) => { addMsg("ai", text); speak(text); };
  boot();
})();
