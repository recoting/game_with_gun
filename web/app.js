const S = {
  mode: null,            // 'local' | 'online' | null
  state: null,
  gestures: {},
  legal: [],
  seat: 0,
  token: null,
  status: null,          // online: lobby / playing / over
  seat_types: [],
  seat_names: [],
  joined: [],
  pending: [],
  chooser: null,
  chooser_name: null,
  collected: [],
  round: null,
  sel: { gesture: null, target: null, bullets: null, redirect: null },
  coverOpen: false,
  aiCount: 2,
  bgm: null,
  port: null,
  lan_ips: [],
  job: null,
  pendingCards: [],
  codex: null,
  pollTimer: null,
  prophet_peek: [],
  reviewSaved: false,
};

const $ = (sel) => document.querySelector(sel);
let bgmAudio = null;
let scope = "local";
let currentMode = null;
let bgList = [];
let bgIndex = 0;
let lastLocalConfig = null;
const JOBS = {
  0: "无", 1: "胆小鬼", 2: "猎人", 3: "双枪", 4: "育种者", 5: "贪婪",
  6: "瞌睡者", 7: "傲慢", 8: "拍照师", 9: "虚空", 10: "暴怒",
  11: "名人", 12: "暴食", 13: "封闭者", 14: "人参果", 15: "先知", 16: "噩梦",
};

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

async function api(path, opts = {}) {
  const res = await fetch(path, Object.assign({
    headers: { "Content-Type": "application/json" },
  }, opts));
  return res.json();
}

/* ---------- 音效 / BGM ---------- */

const Sound = {
  ctx: null,
  enabled: true,
  bgmTimer: null,
  bgmStep: 0,

  ensure() {
    if (!this.ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      this.ctx = new AC();
    }
    if (this.ctx.state === "suspended") this.ctx.resume();
  },

  tone(freq, dur = 0.12, type = "sine", vol = 0.18, slideTo = null) {
    if (!this.enabled || !this.ctx) return;
    const t = this.ctx.currentTime;
    const o = this.ctx.createOscillator();
    const g = this.ctx.createGain();
    o.type = type;
    o.frequency.setValueAtTime(freq, t);
    if (slideTo) o.frequency.exponentialRampToValueAtTime(slideTo, t + dur);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.linearRampToValueAtTime(vol, t + 0.012);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g).connect(this.ctx.destination);
    o.start(t);
    o.stop(t + dur + 0.05);
  },

  noise(dur = 0.16, vol = 0.22) {
    if (!this.enabled || !this.ctx) return;
    const t = this.ctx.currentTime;
    const n = Math.floor(this.ctx.sampleRate * dur);
    const buf = this.ctx.createBuffer(1, n, this.ctx.sampleRate);
    const data = buf.getChannelData(0);
    for (let i = 0; i < n; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / n);
    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    const g = this.ctx.createGain();
    g.gain.value = vol;
    const f = this.ctx.createBiquadFilter();
    f.type = "lowpass";
    f.frequency.value = 1100;
    src.connect(f).connect(g).connect(this.ctx.destination);
    src.start(t);
  },

  click() { this.tone(660, 0.05, "square", 0.08); },
  select() { this.tone(520, 0.07, "triangle", 0.12); },
  reveal() { this.tone(300, 0.22, "sine", 0.12, 620); },
  shot() { this.noise(0.18, 0.3); this.tone(140, 0.16, "sawtooth", 0.12, 50); },
  death() { this.tone(240, 0.35, "sawtooth", 0.14, 70); },
  win() {
    [523, 659, 784, 1047].forEach((f, i) =>
      setTimeout(() => this.tone(f, 0.28, "triangle", 0.15), i * 120));
  },
  error() { this.tone(180, 0.16, "square", 0.1, 120); },

  startBgm() {
    if (!this.enabled) return;
    this.ensure();
    if (S.bgm && S.bgm.file_url) {
      this.stopSynth();
      if (!bgmAudio) {
        bgmAudio = new Audio(S.bgm.file_url);
        bgmAudio.loop = true;
        bgmAudio.volume = (S.bgm.volume != null ? S.bgm.volume : 0.5);
        bgmAudio.onerror = () => {
          bgmAudio = null;
          this.startSynth();
        };
      }
      bgmAudio.play().catch(() => {});
      return;
    }
    this.startSynth();
  },

  startSynth() {
    if (this.bgmTimer) return;
    this.ensure();
    const chords = [
      [110, 164.81, 220],
      [98, 146.83, 196],
      [87.31, 130.81, 174.61],
    ];
    const playChord = () => {
      const chord = chords[this.bgmStep % chords.length];
      chord.forEach((f) => this.tone(f, 1.9, "sine", 0.035));
      this.bgmStep++;
    };
    playChord();
    this.bgmTimer = setInterval(playChord, 2100);
  },

  stopBgm() {
    this.stopSynth();
    if (bgmAudio) {
      bgmAudio.pause();
      bgmAudio = null;
    }
  },

  stopSynth() {
    if (this.bgmTimer) {
      clearInterval(this.bgmTimer);
      this.bgmTimer = null;
    }
  },

  toggle() {
    this.enabled = !this.enabled;
    if (this.enabled) {
      this.ensure();
      this.startBgm();
    } else {
      this.stopBgm();
    }
    $("#sound-toggle").textContent = this.enabled ? "🔊 声音开" : "🔇 声音关";
    return this.enabled;
  },
};

/* ---------- 会话 ---------- */

function saveSession() {
  sessionStorage.setItem("gs_session", JSON.stringify({ seat: S.seat, token: S.token }));
}
function loadSession() {
  try { return JSON.parse(sessionStorage.getItem("gs_session")); } catch (e) { return null; }
}
function clearSession() { sessionStorage.removeItem("gs_session"); }

/* ---------- 状态应用与渲染 ---------- */

function apply(d, keepSel = false) {
  if (d.error) {
    if (d.seat === null) {
      clearSession();
      stopPolling();
      S.mode = null;
      S.state = null;
      showSetup();
      showError(d.error);
      return;
    }
    if (d.state === undefined && d.status === undefined) {
      showError(d.error);
      Sound.error();
      return;
    }
  }

  S.mode = d.mode || S.mode;
  S.state = d.state || null;
  S.gestures = d.gestures || {};
  S.legal = d.legal || [];
  S.chooser = d.chooser;
  S.chooser_name = d.chooser_name;
  S.collected = d.collected || [];
  S.prophet_peek = d.prophet_peek || [];
  if (d.job != null) S.job = d.job;

  if (d.mode === "online") {
    S.status = d.status;
    if (d.seat != null) S.seat = d.seat;
    S.seat_types = d.seat_types || [];
    S.seat_names = d.seat_names || [];
    S.joined = d.joined || [];
    S.pending = d.pending || [];
    if (d.port != null) S.port = d.port;
    if (d.lan_ips) S.lan_ips = d.lan_ips;
  }

  const newRound = d.state ? d.state.round : null;
  const roundChanged = newRound != null && newRound !== S.round;
  if (!keepSel || roundChanged) resetSel();
  if (roundChanged) S.pendingCards = [];
  if (newRound != null) S.round = newRound;
  if (!keepSel) S.coverOpen = false;

  if (d.state && d.state.winner != null && !S.reviewSaved
      && d.state.history && d.state.history.length) {
    S.reviewSaved = true;
    saveReviewToLocal(d.state);
  } else if (d.state && d.state.winner == null) {
    S.reviewSaved = false;
  }

  render();
  if (d.error) showError(d.error);
  if (roundChanged) playResultSounds();
}

function playResultSounds() {
  if (!S.state || !S.state.last_reveal || !S.state.last_reveal.length) return;
  Sound.reveal();
  const hasGun = S.state.last_reveal.some((r) => r.gesture === 3);
  if (hasGun) setTimeout(() => Sound.shot(), 160);
  if (S.state.winner != null) setTimeout(() => Sound.win(), 500);
}

function resetSel() {
  S.sel = { gesture: null, target: null, bullets: null, redirect: null };
}

function gestureMeta(gid) {
  return S.gestures[gid] || { name: "?", brief: "", cost: 0, desc: "" };
}

function opponentsFor(seatIdx) {
  return S.state.players.filter((p) => p.alive && p.idx !== seatIdx);
}

function gameOver() { return S.state && S.state.winner != null; }

function render() {
  if (S.mode === "online") {
    renderRoomBar();
    if (S.status === "lobby" || !S.state) {
      $("#lobby").classList.remove("hidden");
      hideGameSections();
      renderLobby();
      return;
    }
    $("#lobby").classList.add("hidden");
    showGameSections();
    renderGame();
  } else if (S.mode === "local") {
    $("#room-bar").classList.add("hidden");
    $("#lobby").classList.add("hidden");
    showGameSections();
    renderGame();
  }
}

function hideGameSections() {
  ["#players", "#stage", "#reveal-wrap", "#log-wrap"].forEach((s) => $(s).classList.add("hidden"));
}
function showGameSections() {
  ["#players", "#stage", "#reveal-wrap", "#log-wrap"].forEach((s) => $(s).classList.remove("hidden"));
}

function renderRoomBar() {
  const bar = $("#room-bar");
  bar.classList.remove("hidden");
  const statusText = S.status === "lobby" ? "等待加入" : S.status === "playing" ? "对局进行中" : "对局结束";
  $("#room-status").textContent = statusText;
  $("#room-url").textContent = roomAddresses().join("  或  ");
  $("#room-rematch").classList.toggle("hidden", !(S.seat === 0 && S.status === "over"));
}

function roomAddresses() {
  if (S.lan_ips && S.lan_ips.length && S.port) {
    return S.lan_ips.map((ip) => "http://" + ip + ":" + S.port + "/");
  }
  return [location.origin + "/"];
}

function roomAddress() {
  return roomAddresses()[0];
}

function renderLobby() {
  const box = $("#lobby-seats");
  const roles = { host: "房主", remote: "远程玩家", ai: "电脑" };
  box.innerHTML = S.seat_names.map((name, i) => {
    const role = roles[S.seat_types[i]] || "?";
    const waiting = S.seat_types[i] === "remote" && !S.joined[i];
    return `
      <div class="lobby-seat ${waiting ? "waiting" : ""}">
        <strong>${escapeHtml(waiting ? "等待加入…" : name)}</strong>
        <span class="seat-role">${role}</span>
        ${S.seat === i ? "（你）" : ""}
      </div>`;
  }).join("");

  const isHost = S.seat === 0;
  $("#room-start").classList.toggle("hidden", !isHost);
  $("#lobby-hint").textContent = isHost
    ? "把上面的地址发给其他玩家，人齐后开始（空位会自动补电脑）。本机若开着系统代理（Clash 等），请先关闭或让局域网地址直连，否则自己用这些地址也会打不开。"
    : "等待房主开始对局…";
}

function renderGame() {
  $("#round-label").textContent = "第 " + S.state.round + " 回合";
  renderPlayers();
  renderBanner();
  if (S.mode === "local") renderStageLocal();
  else renderStageOnline();
  renderReveal();
  renderLog();
}

function renderPlayers() {
  const box = $("#players");
  box.innerHTML = S.state.players.map((p) => {
    const marks = [];
    if (p.sealed.length) marks.push("封印：" + p.sealed.map((g) => gestureMeta(g).name).join("、"));
    if (p.photo != null) marks.push("拍照锁：" + gestureMeta(p.photo).name);
    if (p.lures.length) marks.push("被勾引");
    if (p.purify_mark) marks.push("净化标记");
    if (p.rage) marks.push("暴怒");
    if (p.prophet_ready) marks.push("先知待发");
    if (p.prophet_active) marks.push("先知发动");
    if (p.gluttony_absorbed) marks.push("吸收 " + p.gluttony_absorbed + "/9");
    if (p.clear_used) marks.push("清空 " + p.clear_used + "/" + (p.job === 9 ? 2 : 1));
    if (p.ginseng_counts) {
      const entries = Object.entries(p.ginseng_counts);
      if (entries.length) {
        const parts = entries.map(([t, c]) =>
          (S.state.players[t] ? S.state.players[t].name : t) + ":" + c);
        marks.push("对参 " + parts.join("、") + "/3");
      }
    }
    let kind = "真人";
    if (S.mode === "local") kind = S.seat_types[p.idx] === "ai" ? "电脑" : "真人";
    else if (S.mode === "online") kind = S.seat_types[p.idx] === "ai" ? "电脑" : "真人";
    return `
      <div class="player-card ${p.alive ? "" : "dead"} ${p.idx === S.seat ? "me" : ""}">
        <div class="player-head">
          <span class="player-name">${escapeHtml(p.name)}${p.idx === S.seat ? "（你）" : ""}
            ${p.job_name && p.job_name !== "无" ? `<span class="mark">${escapeHtml(p.job_name)}</span>` : ""}
          </span>
          <span class="player-status ${p.alive ? "alive-badge" : "dead-badge"}">${p.alive ? "存活" : "出局"} · ${kind}</span>
        </div>
        <div class="stat-row"><span class="label">命</span><span>${p.lives}</span></div>
        <div class="stat-row"><span class="label">子弹</span><span>${p.bullets}${p.debt ? "（欠 " + p.debt + "）" : ""}</span></div>
        <div class="stat-row"><span class="label">伤势</span><span class="dots">${dots(p.injury, 5)}</span><span>${p.injury}/5</span></div>
        <div class="stat-row"><span class="label">恐惧</span><span class="dots">${dots(p.fear, 3)}</span><span>${p.fear}/3</span></div>
        ${marks.length ? `<div class="marks">${marks.map((m) => `<span class="mark">${escapeHtml(m)}</span>`).join("")}</div>` : ""}
      </div>`;
  }).join("");
}

function dots(filled, total) {
  let out = "";
  for (let i = 0; i < total; i++) out += `<span class="${i < filled ? "on" : "off"}">●</span>`;
  return out;
}

function renderBanner() {
  const b = $("#banner");
  $("#gameover-actions").classList.toggle("hidden", S.state.winner == null);
  if (S.state.winner == null) {
    b.classList.add("hidden");
    return;
  }
  b.classList.remove("hidden");
  b.textContent = S.state.winner === "draw"
    ? "平局：全部死亡"
    : S.state.players[S.state.winner].name + " 获胜！";
}

function openReview() {
  const body = $("#review-body");
  const history = (S.state && S.state.history) || [];
  const kills = (S.state && S.state.players) ? S.state.players.map((p) => {
    const cause = p.death_cause || (p.alive ? "存活" : "未知死因");
    const killer = p.killed_by ? `击杀者：${escapeHtml(p.killed_by)}` : (p.alive ? "" : "无（自伤/规则）");
    return `<div class="kill-row"><span class="peek-name">${escapeHtml(p.name)}</span>：${escapeHtml(cause)}${killer ? "，" + killer : ""}</div>`;
  }).join("") : "";
  if (!history.length) {
    body.innerHTML = kills
      ? `<div class="review-round"><h3>击杀榜单</h3><div class="review-reveal">${kills}</div></div>`
      : "<p>暂无回顾记录。</p>";
  } else {
    body.innerHTML = `<div class="review-round"><h3>击杀榜单</h3><div class="review-reveal">${kills}</div></div>` + history.map((h) => {
      const rev = (h.reveal || []).map((r) => {
        const meta = gestureMeta(r.gesture);
        const target = r.target != null
          ? " → " + escapeHtml(S.state.players[r.target].name)
          : "";
        const bullets = r.bullets != null ? `（${r.bullets} 发）` : "";
        return `<span>${escapeHtml(r.name)}：#${r.gesture} ${escapeHtml(meta.name)}${bullets}${target}</span>`;
      }).join("；");
      const log = (h.log || []).map((l) => `<li>${escapeHtml(l)}</li>`).join("");
      return `
        <div class="review-round">
          <h3>第 ${h.round} 回合</h3>
          <div class="review-reveal">${rev || "无揭晓"}</div>
          <ul class="review-log">${log}</ul>
        </div>`;
    }).join("");
  }
  $("#review").classList.remove("hidden");
}

function closeReview() {
  $("#review").classList.add("hidden");
}

function saveReview() {
  const history = (S.state && S.state.history) || [];
  const text = JSON.stringify(history, null, 2);
  const blob = new Blob([text], { type: "application/json;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "gunslinger-review-" + (S.state ? S.state.round : 0) + ".json";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(a.href);
}

function loadReviews() {
  try {
    const raw = localStorage.getItem("gs_reviews");
    return raw ? JSON.parse(raw) : [];
  } catch (e) {
    return [];
  }
}

function saveReviewToLocal(state) {
  const reviews = loadReviews();
  reviews.push({
    id: Date.now(),
    savedAt: new Date().toLocaleString(),
    winner: state.winner,
    round: state.round,
    players: (state.players || []).map((p) => p.name),
    history: state.history || [],
  });
  while (reviews.length > 10) reviews.shift();
  try {
    localStorage.setItem("gs_reviews", JSON.stringify(reviews));
  } catch (e) {}
}

function openReviewHome() {
  const body = $("#review-home-body");
  const reviews = loadReviews();
  const current = (S.state && S.state.history && S.state.history.length)
    ? [{ id: "current", savedAt: "当前对局", winner: S.state.winner, round: S.state.round, players: S.state.players.map((p) => p.name), history: S.state.history }]
    : [];
  const all = current.concat(reviews);
  if (!all.length) {
    body.innerHTML = "<p>还没有保存的对局记录。</p>";
  } else {
    body.innerHTML = all.map((r) => `
      <div class="review-row">
        <div>
          <b>${escapeHtml(r.savedAt)}</b> · 第 ${r.round} 回合 · ${r.winner === "draw" ? "平局" : (r.players && r.players[r.winner] ? escapeHtml(r.players[r.winner]) : "?")} 获胜
        </div>
        <div class="review-actions">
          <button onclick="viewReview(${r.id === "current" ? '"current"' : r.id})">查看</button>
          ${r.id === "current" ? "" : `<button onclick="deleteReview(${r.id})">删除</button>`}
        </div>
      </div>`).join("");
  }
  $("#review-home").classList.remove("hidden");
}

window.viewReview = (id) => {
  const reviews = loadReviews();
  const r = id === "current"
    ? { history: S.state.history, round: S.state.round, players: S.state.players.map((p) => p.name) }
    : reviews.find((x) => x.id === id);
  if (!r) return;
  $("#review-home").classList.add("hidden");
  $("#review-body").innerHTML = r.history.map((h) => {
    const rev = (h.reveal || []).map((x) => {
      const meta = gestureMeta(x.gesture);
      const target = x.target != null ? " → " + escapeHtml(r.players[x.target]) : "";
      const bullets = x.bullets != null ? `（${x.bullets} 发）` : "";
      return `<span>${escapeHtml(x.name)}：#${x.gesture} ${escapeHtml(meta.name)}${bullets}${target}</span>`;
    }).join("；");
    const log = (h.log || []).map((l) => `<li>${escapeHtml(l)}</li>`).join("");
    return `<div class="review-round"><h3>第 ${h.round} 回合</h3><div class="review-reveal">${rev || "无揭晓"}</div><ul class="review-log">${log}</ul></div>`;
  }).join("");
  $("#review").classList.remove("hidden");
};

window.deleteReview = (id) => {
  let reviews = loadReviews();
  reviews = reviews.filter((x) => x.id !== id);
  try { localStorage.setItem("gs_reviews", JSON.stringify(reviews)); } catch (e) {}
  openReviewHome();
};

function renderStageLocal() {
  const title = $("#stage-title");
  const cover = $("#cover");
  $("#pending-status").classList.add("hidden");

  if (gameOver()) {
    title.textContent = "对局结束";
    $("#hand").innerHTML = "";
    $("#pickers").classList.add("hidden");
    cover.classList.add("hidden");
    renderSubmit();
    return;
  }

  const isMySeat = S.chooser === 0;
  const showHand = S.chooser != null && (isMySeat || S.coverOpen);
  title.textContent = isMySeat ? "你的出牌" : `${S.chooser_name} 出牌`;

  if (S.chooser != null && !isMySeat && !S.coverOpen) {
    cover.classList.remove("hidden");
    $("#cover-title").textContent = `轮到 ${S.chooser_name} 出牌`;
    $("#hand").innerHTML = "";
    $("#pickers").classList.add("hidden");
    $("#prophet-peek").classList.add("hidden");
    $("#prophet-activate").classList.add("hidden");
  } else {
    cover.classList.add("hidden");
    if (showHand) {
      renderHand();
      renderPickers();
      renderProphetPanel();
      renderProphetButton();
    } else {
      $("#hand").innerHTML = "";
      $("#pickers").classList.add("hidden");
      $("#prophet-peek").classList.add("hidden");
      $("#prophet-activate").classList.add("hidden");
    }
  }
  renderSubmit();
}

function renderStageOnline() {
  const title = $("#stage-title");
  const pending = $("#pending-status");

  if (gameOver()) {
    title.textContent = "对局结束";
    pending.classList.add("hidden");
    $("#hand").innerHTML = "";
    $("#pickers").classList.add("hidden");
    $("#prophet-peek").classList.add("hidden");
    $("#prophet-activate").classList.add("hidden");
    renderSubmit();
    return;
  }
  if (!S.state.players[S.seat].alive) {
    title.textContent = "你已出局，观战中";
    pending.classList.add("hidden");
    $("#hand").innerHTML = "";
    $("#pickers").classList.add("hidden");
    $("#prophet-peek").classList.add("hidden");
    $("#prophet-activate").classList.add("hidden");
    renderSubmit();
    return;
  }

  title.textContent = "你的出牌";
  pending.classList.remove("hidden");
  const done = S.pending.map((i) => S.state.players[i].name);
  pending.textContent = done.length
    ? "已出牌：" + done.join("、") + "（可修改自己的牌）"
    : "等待所有玩家出牌…";
  renderHand();
  renderPickers();
  renderProphetPanel();
  renderProphetButton();
  renderSubmit();
}

function renderHand() {
  const hand = $("#hand");
  const legalSet = new Set(S.legal.map((l) => l.gesture));
  hand.innerHTML = "";
  for (let gid = 1; gid <= 12; gid++) {
    const meta = gestureMeta(gid);
    const legal = legalSet.has(gid);
    const btn = document.createElement("button");
    btn.className = "card";
    if (S.sel.gesture === gid) btn.classList.add("selected");
    btn.disabled = !legal;
    btn.innerHTML = `
      <span class="num">#${gid}</span>
      <span class="name">${escapeHtml(meta.name)}</span>
      <span class="brief">${escapeHtml(meta.brief)}</span>
      ${meta.cost ? `<span class="cost">${escapeHtml(String(meta.cost))} 弹</span>` : ""}`;
    btn.title = meta.desc || "";
    btn.onclick = () => selectGesture(gid);
    hand.appendChild(btn);
  }
}

function selectGesture(gid) {
  const legal = S.legal.find((l) => l.gesture === gid);
  if (!legal) return;
  S.sel.gesture = gid;
  S.sel.target = null;
  S.sel.bullets = null;
  S.sel.redirect = null;
  Sound.select();
  renderHand();
  renderPickers();
  renderSubmit();
}

function renderPickers() {
  const wrap = $("#pickers");
  const legal = S.legal.find((l) => l.gesture === S.sel.gesture);
  wrap.classList.toggle("hidden", !S.sel.gesture);
  $("#target-picker").innerHTML = "";
  $("#bullets-picker").innerHTML = "";
  $("#redirect-picker").innerHTML = "";
  if (!legal) return;

  const meIdx = S.mode === "local" ? S.chooser : S.seat;
  if (legal.targets.length) {
    $("#target-picker").innerHTML = opponentsFor(meIdx).map((p) =>
      `<button class="chip ${S.sel.target === p.idx ? "selected" : ""}" onclick="pickTarget(${p.idx})">${escapeHtml(p.name)}</button>`
    ).join("");
  }
  if (legal.bullets.length) {
    $("#bullets-picker").innerHTML = legal.bullets.map((b) =>
      `<button class="chip ${S.sel.bullets === b ? "selected" : ""}" onclick="pickBullets(${b})">${b} 发</button>`
    ).join("");
  }
  if (S.sel.gesture === 10) {
    $("#redirect-picker").innerHTML =
      `<button class="chip ${S.sel.redirect == null ? "selected" : ""}" onclick="pickRedirect(null)">原路反弹</button>` +
      opponentsFor(meIdx).map((p) =>
        `<button class="chip ${S.sel.redirect === p.idx ? "selected" : ""}" onclick="pickRedirect(${p.idx})">转给 ${escapeHtml(p.name)}</button>`
      ).join("");
  }
}

window.pickTarget = (t) => { S.sel.target = t; Sound.click(); renderPickers(); renderSubmit(); };
window.pickBullets = (b) => { S.sel.bullets = b; Sound.click(); renderPickers(); renderSubmit(); };
window.pickRedirect = (r) => { S.sel.redirect = r; Sound.click(); renderPickers(); renderSubmit(); };

function renderProphetPanel() {
  const panel = $("#prophet-peek");
  if (!S.prophet_peek || !S.prophet_peek.length) {
    panel.classList.add("hidden");
    return;
  }
  panel.classList.remove("hidden");
  $("#prophet-peek-cards").innerHTML = S.prophet_peek.map((c) => {
    const meta = gestureMeta(c.gesture);
    const target = c.target != null
      ? " → " + escapeHtml(S.state.players[c.target].name)
      : "";
    const bullets = c.bullets != null ? `（${c.bullets} 发）` : "";
    return `
      <div class="peek-card">
        <span class="peek-name">${escapeHtml(c.name)}</span>
        <span>#${c.gesture} ${escapeHtml(meta.name)}${bullets}${target}</span>
      </div>`;
  }).join("");
}

function renderProphetButton() {
  const btn = $("#prophet-activate");
  if (!S.state) {
    btn.classList.add("hidden");
    return;
  }
  const seat = S.mode === "local" ? S.chooser : S.seat;
  const p = seat != null ? S.state.players[seat] : null;
  if (p && p.alive && p.prophet_ready && !p.prophet_active) {
    btn.classList.remove("hidden");
  } else {
    btn.classList.add("hidden");
  }
}

async function activateProphet() {
  let d;
  if (S.mode === "online") {
    d = await api("/api/room/prophet/activate", {
      method: "POST",
      body: JSON.stringify({ token: S.token }),
    });
  } else {
    d = await api("/api/prophet/activate", {
      method: "POST",
      body: JSON.stringify({ activate_prophet: true }),
    });
  }
  Sound.click();
  apply(d);
}

function selectionComplete() {
  const legal = S.legal.find((l) => l.gesture === S.sel.gesture);
  if (!legal) return false;
  if (legal.targets.length && S.sel.target == null) return false;
  if (legal.bullets.length && S.sel.bullets == null) return false;
  return true;
}

function isDual() { return S.job && S.job.dual_gun; }
function selToCard() {
  return { gesture: S.sel.gesture, target: S.sel.target, bullets: S.sel.bullets, redirect: S.sel.redirect };
}
function isSingleHand(g) { return S.job && S.job.single_hand.includes(g); }

function renderSubmit() {
  const btn = $("#submit");
  const addBtn = $("#add-second");
  const cancelBtn = $("#cancel-second");
  let enabled = false;
  if (S.mode === "local") {
    const over = gameOver() || S.chooser == null;
    const visible = !gameOver() && S.chooser != null && (S.chooser === 0 || S.coverOpen);
    enabled = !over && visible && selectionComplete();
  } else {
    enabled = !gameOver() && S.state && S.state.players[S.seat].alive && selectionComplete();
  }
  btn.disabled = !enabled;
  if (isDual() && S.pendingCards.length === 1) {
    btn.textContent = "出牌并揭晓（两张）";
    addBtn.classList.add("hidden");
    cancelBtn.classList.remove("hidden");
  } else {
    btn.textContent = "出牌并揭晓";
    cancelBtn.classList.add("hidden");
    if (isDual() && S.pendingCards.length === 0 && enabled && isSingleHand(S.sel.gesture)) {
      addBtn.classList.remove("hidden");
    } else {
      addBtn.classList.add("hidden");
    }
  }
}

async function submit() {
  if (!selectionComplete()) return;
  let cards;
  if (isDual() && S.pendingCards.length === 1) {
    cards = [S.pendingCards[0], selToCard()];
  } else {
    cards = [selToCard()];
  }
  let d;
  if (S.mode === "online") {
    d = await api("/api/room/choose", {
      method: "POST",
      body: JSON.stringify({ token: S.token, cards }),
    });
  } else {
    d = await api("/api/choose", { method: "POST", body: JSON.stringify({ cards }) });
  }
  apply(d);
  if (!d.error && d.state) {
    $("#log-wrap").scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

function addSecondCard() {
  if (!selectionComplete() || !isDual()) return;
  if (!isSingleHand(S.sel.gesture)) {
    showError("双枪只能双出：枪 / 勾引 / 拳 / 恐吓 / joker。");
    return;
  }
  S.pendingCards = [selToCard()];
  resetSel();
  Sound.click();
  renderHand();
  renderPickers();
  renderSubmit();
}

function cancelSecond() {
  S.pendingCards = [];
  Sound.click();
  renderSubmit();
}

/* ---------- 图鉴 ---------- */

async function openCodex() {
  if (!S.codex) S.codex = await api("/api/codex?t=" + Date.now());
  $("#codex").classList.remove("hidden");
  renderCodex("jobs");
}

function closeCodex() {
  $("#codex").classList.add("hidden");
}

function renderCodex(tab) {
  $("#codex-tab-jobs").classList.toggle("active", tab === "jobs");
  $("#codex-tab-gestures").classList.toggle("active", tab === "gestures");
  const body = $("#codex-body");
  if (tab === "jobs") {
    body.innerHTML = S.codex.jobs.map((j) => `
      <div class="codex-item">
        <h3>${escapeHtml(j.name)}</h3>
        <div class="line"><b>能力</b>：${escapeHtml(j.ability)}</div>
        <div class="line"><b>触发</b>：${escapeHtml(j.trigger)}</div>
        <div class="line"><b>细节</b>：${escapeHtml(j.detail)}</div>
        <div class="story-box">
          <b>小故事</b>
          <div class="story-text" id="story-view-${j.id}">${j.story ? escapeHtml(j.story) : "（待填写）"}</div>
          <div class="story-actions">
            <button onclick="editStory(${j.id})">${j.story ? "编辑故事" : "填写故事"}</button>
          </div>
        </div>
      </div>`).join("");
  } else {
    body.innerHTML = S.codex.gestures.map((g) => `
      <div class="codex-item">
        <h3>#${g.id} ${escapeHtml(g.name)}${g.cost ? `<span class="cost">${escapeHtml(String(g.cost))} 弹</span>` : ""}</h3>
        <div class="line"><b>速查</b>：${escapeHtml(g.brief)}</div>
        <div class="line">${escapeHtml(g.desc)}</div>
      </div>`).join("");
  }
}

window.editStory = (jobId) => {
  const job = S.codex.jobs.find((j) => j.id === jobId);
  const view = document.getElementById("story-view-" + jobId);
  view.innerHTML = `<textarea id="story-input-${jobId}">${escapeHtml(job.story)}</textarea>
    <div class="story-actions">
      <button onclick="saveStory(${jobId})">保存</button>
      <button onclick="renderCodex('jobs')">取消</button>
    </div>`;
};

window.saveStory = async (jobId) => {
  const val = document.getElementById("story-input-" + jobId).value;
  const d = await api("/api/codex/story", {
    method: "POST",
    body: JSON.stringify({ job_id: jobId, story: val }),
  });
  S.codex = d;
  renderCodex("jobs");
};

function renderReveal() {
  const wrap = $("#reveal-wrap");
  const rev = S.state.last_reveal;
  if (!rev || !rev.length) {
    wrap.classList.add("hidden");
    return;
  }
  wrap.classList.remove("hidden");
  $("#reveal").innerHTML = rev.map((r) => {
    const meta = gestureMeta(r.gesture);
    const target = r.target != null
      ? " → " + escapeHtml(S.state.players[r.target].name)
      : "";
    const bullets = r.bullets != null ? `（${r.bullets} 发）` : "";
    let badgeCls = "air", badgeText = "空气";
    if (r.status === "valid") {
      badgeCls = r.cancelled ? "void" : "valid";
      badgeText = r.cancelled ? "作废" : "有效";
    } else if (r.status === "explosion") {
      badgeCls = "explosion";
      badgeText = "炸膛";
    }
    return `
      <div class="reveal-card">
        <div class="rc-name">${escapeHtml(r.name)} <span class="badge ${badgeCls}">${badgeText}</span></div>
        <div class="rc-gesture">${r.gesture == null ? "未出牌" : `#${r.gesture} ${escapeHtml(meta.name)}${bullets}`}</div>
        <div class="rc-target">${target}</div>
      </div>`;
  }).join("");
}

function renderLog() {
  const wrap = $("#log-wrap");
  const log = S.state.last_log;
  if (!log || !log.length) {
    wrap.classList.add("hidden");
    return;
  }
  wrap.classList.remove("hidden");
  $("#log").innerHTML = log.map((l) => `<li>${escapeHtml(l)}</li>`).join("");
}

function showError(msg) {
  const el = $("#error");
  el.textContent = msg || "";
  if (msg) setTimeout(() => { if (el.textContent === msg) el.textContent = ""; }, 4000);
}

/* ---------- 设置界面 ---------- */

function showSetup() {
  $("#setup").classList.remove("hidden");
  renderHome();
}

function goHome() {
  stopPolling();
  clearSession();
  S.mode = null;
  S.state = null;
  S.reviewSaved = false;
  showSetup();
}

async function rematchOrRestart() {
  if (S.mode === "online") {
    if (S.seat !== 0) {
      showError("只有房主能再来一局。");
      return;
    }
    await rematchRoom();
    return;
  }
  if (!lastLocalConfig) {
    goHome();
    return;
  }
  Sound.ensure();
  Sound.startBgm();
  const d = await api("/api/new", {
    method: "POST",
    body: JSON.stringify(lastLocalConfig),
  });
  S.reviewSaved = false;
  apply(d);
}

function renderHome() {
  $("#setup-home").classList.remove("hidden");
  $("#setup-config").classList.add("hidden");
  $("#bgm-panel").classList.add("hidden");
  $("#scope-local").classList.toggle("active", scope === "local");
  $("#scope-online").classList.toggle("active", scope === "online");
  $("#home-join").classList.toggle("hidden", scope !== "online");
  $("#home-hint").textContent = scope === "local"
    ? "本机热座：你和朋友轮流暗选，电脑自动补位。"
    : "联机开房：房主创建房间，其他人加入。";
}

function openConfig(mode) {
  currentMode = mode;
  $("#setup-home").classList.add("hidden");
  $("#setup-config").classList.remove("hidden");
  const names = { basic: "基本模式", single: "单职业模式", dual: "双职业模式" };
  $("#config-title").textContent = names[mode] + (scope === "local" ? " · 本机" : " · 联机");
  const isLocal = scope === "local";
  $("#config-start").classList.toggle("hidden", !isLocal);
  $("#config-create").classList.toggle("hidden", isLocal);
  let body = "";
  if (isLocal) {
    body += `<div class="setup-row"><span class="setup-label">总人数</span><input id="cfg-total" type="number" min="2" max="8" value="3"></div>`;
    body += `<div class="setup-row"><span class="setup-label">电脑人数</span><input id="cfg-ai" type="number" min="0" max="7" value="2"></div>`;
  } else {
    body += `<div class="setup-row"><span class="setup-label">你的名字</span><input id="cfg-host" maxlength="16" value="房主"></div>`;
    body += `<div class="setup-row"><span class="setup-label">总人数</span><input id="cfg-total" type="number" min="2" max="8" value="3"></div>`;
    body += `<div id="cfg-seats"></div>`;
  }
  body += `<div class="setup-row"><span class="setup-label">初始命数</span><input id="cfg-lives" type="number" min="1" max="9" value="1"></div>`;
  body += `<div class="setup-row"><span class="setup-label">初始子弹</span><input id="cfg-bullets" type="number" min="0" max="9" value="0"></div>`;
  if (mode === "single" || mode === "dual") {
    body += `<div class="setup-row"><span class="setup-label">随机职业</span><input type="checkbox" id="cfg-random"></div>`;
    body += `<div id="cfg-jobs"></div>`;
  }
  $("#config-body").innerHTML = body;
  if (!isLocal) renderSeatConfig(clampInt(document.getElementById("cfg-total").value, 2, 8));
  if (mode === "single" || mode === "dual") renderCfgJobs();
  $("#config-hint").textContent = "";
}

function renderCfgJobs() {
  const total = clampInt(document.getElementById("cfg-total").value, 2, 8);
  const box = $("#cfg-jobs");
  box.innerHTML = "";
  for (let i = 0; i < total; i++) {
    const r = document.createElement("div");
    r.className = "setup-row";
    if (currentMode === "dual") {
      r.innerHTML = `<span class="setup-label">座位 ${i + 1}（主/副）</span>
        <select id="cfg-job-${i}">${jobOptionsHtml(0)}</select>
        <select id="cfg-job-2-${i}">${jobOptionsHtml(0)}</select>`;
    } else {
      r.innerHTML = `<span class="setup-label">座位 ${i + 1}</span>
        <select id="cfg-job-${i}">${jobOptionsHtml(0)}</select>`;
    }
    box.appendChild(r);
  }
}

async function startLocalNew() {
  const total = clampInt(document.getElementById("cfg-total").value, 2, 8);
  const ai = clampInt(document.getElementById("cfg-ai").value, 0, total - 1);
  const lives = clampInt(document.getElementById("cfg-lives").value, 1, 9);
  const bullets = clampInt(document.getElementById("cfg-bullets").value, 0, 9);
  let mode = "basic", randomJobs = false, jobs = null, jobs2 = null;
  const dual = currentMode === "dual";
  const random = (currentMode === "single" || currentMode === "dual")
    && document.getElementById("cfg-random").checked;
  if (currentMode === "single" || currentMode === "dual") {
    mode = "occupation";
    if (random) {
      randomJobs = true;
      jobs = null;
      jobs2 = null;
    } else {
      jobs = collectJobs("cfg-job-", total);
      jobs2 = dual ? collectJobs2("cfg-job-", total) : null;
    }
  }
  Sound.ensure();
  Sound.startBgm();
  lastLocalConfig = { total, ai_count: ai, mode, jobs, jobs2, random_jobs: randomJobs, dual, start_lives: lives, start_bullets: bullets };
  const d = await api("/api/new", {
    method: "POST",
    body: JSON.stringify({ total, ai_count: ai, mode, jobs, jobs2, random_jobs: randomJobs, dual, start_lives: lives, start_bullets: bullets }),
  });
  if (!d.error) $("#setup").classList.add("hidden");
  apply(d);
}

async function createRoomNew() {
  const total = clampInt(document.getElementById("cfg-total").value, 2, 8);
  const lives = clampInt(document.getElementById("cfg-lives").value, 1, 9);
  const bullets = clampInt(document.getElementById("cfg-bullets").value, 0, 9);
  const host = (document.getElementById("cfg-host").value || "房主").trim().slice(0, 16) || "房主";
  const seats = [];
  for (let i = 1; i < total; i++) {
    const s = document.getElementById("seat-type-" + i);
    seats.push(s ? s.value : "ai");
  }
  let mode = "basic", randomJobs = false, jobs = null, jobs2 = null;
  const dual = currentMode === "dual";
  const random = (currentMode === "single" || currentMode === "dual")
    && document.getElementById("cfg-random").checked;
  if (currentMode === "single" || currentMode === "dual") {
    mode = "occupation";
    if (random) {
      randomJobs = true;
      jobs = null;
      jobs2 = null;
    } else {
      jobs = collectJobs("cfg-job-", total);
      jobs2 = dual ? collectJobs2("cfg-job-", total) : null;
    }
  }
  Sound.ensure();
  Sound.startBgm();
  const body = { host_name: host, total, seats, mode, jobs, jobs2, random_jobs: randomJobs, dual, start_lives: lives, start_bullets: bullets };
  const d = await api("/api/room/create", { method: "POST", body: JSON.stringify(body) });
  if (d.error) { showOnlineError(d.error); return; }
  S.seat = d.seat;
  S.token = d.token;
  saveSession();
  $("#setup").classList.add("hidden");
  startPolling();
  apply(d);
}

function showBgmPanel() {
  $("#setup-home").classList.add("hidden");
  $("#setup-config").classList.add("hidden");
  $("#bgm-panel").classList.remove("hidden");
}

async function cycleBackground() {
  if (!bgList.length) {
    try { bgList = await api("/api/bg"); } catch (e) { bgList = []; }
  }
  if (!bgList.length) {
    showError("还没有预设背景图，请先把图片放进 web/bg 文件夹。");
    return;
  }
  bgIndex = (bgIndex + 1) % bgList.length;
  const url = bgList[bgIndex];
  document.body.style.backgroundImage = `url("${url}")`;
  document.body.style.backgroundSize = "cover";
  document.body.style.backgroundPosition = "center";
  localStorage.setItem("gs_bg", url);
}

function applySavedBackground() {
  const url = localStorage.getItem("gs_bg");
  if (url) {
    document.body.style.backgroundImage = `url("${url}")`;
    document.body.style.backgroundSize = "cover";
    document.body.style.backgroundPosition = "center";
  }
}

function switchTab(tab) {
  $("#tab-local").classList.toggle("active", tab === "local");
  $("#tab-online").classList.toggle("active", tab === "online");
  $("#setup-local").classList.toggle("hidden", tab !== "local");
  $("#setup-online").classList.toggle("hidden", tab !== "online");
}

function clampInt(v, lo, hi) {
  let n = parseInt(v, 10);
  if (isNaN(n)) n = lo;
  return Math.max(lo, Math.min(hi, n));
}

function renderSeatConfig(total) {
  const box = $("#seat-config");
  box.innerHTML = "";
  for (let i = 1; i < total; i++) {
    const row = document.createElement("div");
    row.className = "setup-row";
    row.innerHTML = `
      <span class="setup-label">座位 ${i + 1}</span>
      <select id="seat-type-${i}">
        <option value="ai">电脑</option>
        <option value="remote">远程玩家</option>
      </select>`;
    box.appendChild(row);
  }
}

function jobOptionsHtml(selected = 0) {
  return Object.entries(JOBS).map(([k, v]) =>
    `<option value="${k}" ${Number(k) === selected ? "selected" : ""}>${v}</option>`
  ).join("");
}

function renderLocalJobs() {
  const total = clampInt($("#local-total").value, 2, 8);
  const ai = clampInt($("#local-ai").value, 0, total - 1);
  const box = $("#local-jobs");
  box.innerHTML = "";
  for (let i = 0; i < total; i++) {
    const label = i === 0 ? "你" : (i <= ai ? "电脑" + i : "玩家" + i);
    const row = document.createElement("div");
    row.className = "setup-row";
    row.innerHTML = `<span class="setup-label">${label}</span>
      <select id="local-job-${i}">${jobOptionsHtml(0)}</select>
      <select id="local-job2-${i}">${jobOptionsHtml(0)}</select>`;
    box.appendChild(row);
  }
}

function renderOnlineJobs() {
  const total = clampInt($("#online-total").value, 2, 8);
  const box = $("#online-jobs");
  box.innerHTML = "";
  for (let i = 0; i < total; i++) {
    const row = document.createElement("div");
    row.className = "setup-row";
    row.innerHTML = `<span class="setup-label">座位 ${i + 1}</span>
      <select id="online-job-${i}">${jobOptionsHtml(0)}</select>
      <select id="online-job2-${i}">${jobOptionsHtml(0)}</select>`;
    box.appendChild(row);
  }
}

function collectJobs(prefix, total) {
  const jobs = [];
  for (let i = 0; i < total; i++) {
    const el = document.getElementById(prefix + i);
    jobs.push(el ? Number(el.value) : 0);
  }
  return jobs;
}

function collectJobs2(prefix, total) {
  const jobs = [];
  for (let i = 0; i < total; i++) {
    const el = document.getElementById(prefix + "2-" + i);
    jobs.push(el ? Number(el.value) : 0);
  }
  return jobs;
}

function syncModeUI() {
  const lm = $("#local-mode").value;
  const localOcc = lm === "occupation";
  $("#local-jobs").classList.toggle("hidden", !localOcc);
  $("#local-random-row").classList.toggle("hidden", !localOcc);
  if (localOcc) {
    const random = $("#local-random-jobs").checked;
    $("#local-jobs").classList.toggle("hidden", random);
    if (!random) renderLocalJobs();
  }
  const om = $("#online-mode").value;
  const onlineOcc = om === "occupation";
  $("#online-jobs").classList.toggle("hidden", !onlineOcc);
  $("#online-random-row").classList.toggle("hidden", !onlineOcc);
  if (onlineOcc) {
    const random = $("#online-random-jobs").checked;
    $("#online-jobs").classList.toggle("hidden", random);
    if (!random) renderOnlineJobs();
  }
}

async function startLocal() {
  const total = clampInt($("#local-total").value, 2, 8);
  const ai = clampInt($("#local-ai").value, 0, total - 1);
  const mode = $("#local-mode").value;
  const randomJobs = mode === "occupation" && $("#local-random-jobs").checked;
  const jobs = (mode === "occupation" && !randomJobs)
    ? collectJobs("local-job-", total) : null;
  const jobs2 = (mode === "occupation" && !randomJobs)
    ? collectJobs2("local-job-", total) : null;
  Sound.ensure();
  Sound.startBgm();
  const d = await api("/api/new", {
    method: "POST",
    body: JSON.stringify({ total, ai_count: ai, mode, jobs, jobs2, random_jobs: randomJobs }),
  });
  if (!d.error) $("#setup").classList.add("hidden");
  apply(d);
}

async function createRoom() {
  Sound.ensure();
  Sound.startBgm();
  const total = clampInt($("#online-total").value, 2, 8);
  const mode = $("#online-mode").value;
  const seats = [];
  for (let i = 1; i < total; i++) {
    const sel = document.getElementById("seat-type-" + i);
    seats.push(sel ? sel.value : "ai");
  }
  const randomJobs = mode === "occupation" && $("#online-random-jobs").checked;
  const jobs = (mode === "occupation" && !randomJobs)
    ? collectJobs("online-job-", total) : null;
  const jobs2 = (mode === "occupation" && !randomJobs)
    ? collectJobs2("online-job-", total) : null;
  const body = {
    host_name: $("#host-name").value,
    total,
    seats,
    mode,
    jobs,
    jobs2,
    random_jobs: randomJobs,
  };
  const d = await api("/api/room/create", { method: "POST", body: JSON.stringify(body) });
  if (d.error) { showOnlineError(d.error); return; }
  S.seat = d.seat;
  S.token = d.token;
  saveSession();
  $("#setup").classList.add("hidden");
  startPolling();
  apply(d);
}

async function joinRoom() {
  Sound.ensure();
  Sound.startBgm();
  const d = await api("/api/join", {
    method: "POST",
    body: JSON.stringify({ name: $("#join-name").value }),
  });
  if (d.error) { showOnlineError(d.error); return; }
  S.seat = d.seat;
  S.token = d.token;
  saveSession();
  $("#setup").classList.add("hidden");
  startPolling();
  apply(d);
}

async function startRoom() {
  const d = await api("/api/room/start", {
    method: "POST",
    body: JSON.stringify({ token: S.token }),
  });
  apply(d);
}

async function rematchRoom() {
  const d = await api("/api/room/rematch", {
    method: "POST",
    body: JSON.stringify({ token: S.token }),
  });
  apply(d);
}

function showOnlineError(msg) {
  const el = $("#online-error");
  el.textContent = msg || "";
  if (msg) setTimeout(() => { if (el.textContent === msg) el.textContent = ""; }, 4000);
}

async function fetchBgm() {
  S.bgm = await api("/api/bgm");
  $("#bgm-status").textContent = S.bgm.file_url
    ? "当前 BGM：" + S.bgm.file
    : "未上传 BGM，使用内置合成音乐。";
}

async function uploadBgm() {
  const input = $("#bgm-file");
  const f = input.files && input.files[0];
  if (!f) {
    $("#bgm-status").textContent = "请先选择音频文件。";
    return;
  }
  const res = await fetch("/api/bgm/upload?filename=" + encodeURIComponent(f.name), {
    method: "POST",
    body: f,
  });
  const d = await res.json();
  if (d.error) {
    $("#bgm-status").textContent = d.error;
    return;
  }
  S.bgm = d;
  $("#bgm-status").textContent = "已上传 BGM：" + d.file;
  if (bgmAudio) { bgmAudio.pause(); bgmAudio = null; }
  Sound.ensure();
  Sound.startBgm();
}

/* ---------- 轮询 ---------- */

function startPolling() {
  stopPolling();
  S.pollTimer = setInterval(async () => {
    if (S.mode !== "online" || !S.token) return;
    const d = await api("/api/room/state?token=" + encodeURIComponent(S.token));
    apply(d, true);
  }, 1200);
}

function stopPolling() {
  if (S.pollTimer) {
    clearInterval(S.pollTimer);
    S.pollTimer = null;
  }
}

function openCover() {
  S.coverOpen = true;
  Sound.click();
  renderStageLocal();
  renderSubmit();
}

/* ---------- 初始化 ---------- */

document.addEventListener("DOMContentLoaded", async () => {
  $("#submit").onclick = submit;
  $("#room-join").onclick = joinRoom;
  $("#room-start").onclick = startRoom;
  $("#room-rematch").onclick = rematchRoom;
  $("#cover-open").onclick = openCover;
  $("#add-second").onclick = addSecondCard;
  $("#cancel-second").onclick = cancelSecond;
  $("#prophet-activate").onclick = activateProphet;
  $("#btn-review").onclick = () => openReview();
  $("#btn-home").onclick = () => goHome();
  $("#btn-rematch").onclick = () => rematchOrRestart();
  $("#review-close").onclick = closeReview;
  $("#review-save").onclick = saveReview;
  $("#review-home-close").onclick = () => $("#review-home").classList.add("hidden");
  $("#sound-toggle").onclick = () => Sound.toggle();
  $("#codex-open").onclick = () => window.open("/codex.html", "_blank");
  $("#room-copy").onclick = () => {
    navigator.clipboard && navigator.clipboard.writeText(roomAddress());
    Sound.click();
  };
  $("#new-game").onclick = () => {
    stopPolling();
    clearSession();
    S.mode = null;
    S.state = null;
    showSetup();
    Sound.click();
  };
  $("#scope-local").onclick = () => { scope = "local"; renderHome(); Sound.click(); };
  $("#scope-online").onclick = () => { scope = "online"; renderHome(); Sound.click(); };
  $("#mode-basic").onclick = () => { openConfig("basic"); Sound.click(); };
  $("#mode-single").onclick = () => { openConfig("single"); Sound.click(); };
  $("#mode-dual").onclick = () => { openConfig("dual"); Sound.click(); };
  $("#config-back").onclick = () => { renderHome(); Sound.click(); };
  $("#config-start").onclick = startLocalNew;
  $("#config-create").onclick = createRoomNew;
  $("#circle-bgm").onclick = () => { showBgmPanel(); Sound.click(); };
  $("#bgm-back").onclick = () => { renderHome(); Sound.click(); };
  $("#circle-review").onclick = () => { $("#setup").classList.add("hidden"); openReviewHome(); Sound.click(); };
  $("#circle-bg").onclick = () => { cycleBackground(); Sound.click(); };
  $("#bgm-upload").onclick = uploadBgm;
  $("#config-body").addEventListener("change", (e) => {
    if (e.target && e.target.id === "cfg-total") {
      const total = clampInt(e.target.value, 2, 8);
      if (scope === "online") renderSeatConfig(total);
      if (currentMode === "single" || currentMode === "dual") renderCfgJobs();
    }
    if (e.target && e.target.id === "cfg-random") {
      $("#cfg-jobs").classList.toggle("hidden", e.target.checked);
      if (!e.target.checked) renderCfgJobs();
    }
  });
  fetchBgm();
  applySavedBackground();

  const sess = loadSession();
  if (sess && sess.token) {
    S.mode = "online";
    S.seat = sess.seat;
    S.token = sess.token;
    $("#setup").classList.add("hidden");
    startPolling();
    const d = await api("/api/room/state?token=" + encodeURIComponent(S.token));
    apply(d);
  } else {
    showSetup();
  }
});
