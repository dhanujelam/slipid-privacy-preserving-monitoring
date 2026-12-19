const canvas = document.getElementById("skeletonCanvas");
const ctx = canvas.getContext("2d");

const CONNECTIONS = [
  [11, 12], [11, 23], [12, 24], [23, 24],
  [11, 13], [13, 15], [12, 14], [14, 16],
  [23, 25], [25, 27], [24, 26], [26, 28],
  [0, 11], [0, 12]
];

let demoTimer = null;
let ws = null;
let demoT = 0;
let lastStatus = "";

function logEvent(msg, isAlert = false) {
  const ul = document.getElementById("eventLog");
  const li = document.createElement("li");
  li.className = isAlert ? "text-rose-400 font-semibold" : "text-slate-400";
  li.textContent = `[${new Date().toLocaleTimeString()}] ${msg}`;
  ul.prepend(li);
  while (ul.children.length > 20) ul.removeChild(ul.lastChild);
}

function drawScene(scene) {
  ctx.fillStyle = "#020617";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Subtle radar-grid backdrop
  ctx.strokeStyle = "#0f172a";
  ctx.lineWidth = 1;
  for (let x = 0; x < canvas.width; x += 40) {
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, canvas.height); ctx.stroke();
  }
  for (let y = 0; y < canvas.height; y += 40) {
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(canvas.width, y); ctx.stroke();
  }

  let primary = scene.persons?.[0];
  for (const p of (scene.persons || [])) {
    const color =
      p.status === "FALL_ALERT" ? "#fb7185" :
      p.status === "DISTRESS_ALERT" ? "#facc15" :
      p.status === "WARNING" ? "#fb923c" : "#34d399";

    const kps = p.keypoints;
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    for (const [a, b] of CONNECTIONS) {
      if (!kps[a] || !kps[b]) continue;
      ctx.beginPath();
      ctx.moveTo(kps[a].x * canvas.width, kps[a].y * canvas.height);
      ctx.lineTo(kps[b].x * canvas.width, kps[b].y * canvas.height);
      ctx.stroke();
    }
    ctx.fillStyle = color;
    for (const idx of [0, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]) {
      if (!kps[idx]) continue;
      ctx.beginPath();
      ctx.arc(kps[idx].x * canvas.width, kps[idx].y * canvas.height, idx === 0 ? 10 : 4, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  document.getElementById("crowdCount").textContent = scene.crowd_count ?? 0;
  if (primary) {
    document.getElementById("torsoAngle").textContent = `${primary.metrics.torso_angle_deg.toFixed(1)}°`;
    document.getElementById("vertVel").textContent = primary.metrics.vertical_velocity.toFixed(2);
    const badge = document.getElementById("statusBadge");
    badge.textContent = primary.status;
    badge.className = "px-2.5 py-0.5 rounded text-xs font-bold " + (
      primary.status === "FALL_ALERT" ? "bg-rose-950 text-rose-300 border border-rose-700" :
      primary.status === "DISTRESS_ALERT" ? "bg-amber-950 text-amber-300 border border-amber-700" :
      "bg-emerald-900/60 text-emerald-300"
    );
    if (primary.status !== lastStatus) {
      logEvent(`Person #${primary.id} -> ${primary.status}`, primary.status.includes("ALERT"));
      lastStatus = primary.status;
    }
  }
  if (scene.privacy) {
    document.getElementById("rgbTx").textContent = `${scene.privacy.raw_rgb_transmitted_bytes} B`;
    document.getElementById("rgbDiscarded").textContent = `${scene.privacy.raw_rgb_discarded_mb} MB`;
    document.getElementById("bwSaved").textContent = `${scene.privacy.bandwidth_reduction_pct}%`;
  }
}

function buildDemoFrame(t) {
  const m = t % 20;
  let cx = 0.5, hipY = 0.56, tilt = 2, handsUp = false, status = "NORMAL", vy = 0;
  if (m < 5) { cx = 0.35 + 0.06 * m; }
  else if (m < 6.2) { const f = (m - 5) / 1.2; cx = 0.65 + 0.04 * f; hipY = 0.54 + 0.27 * f; tilt = 80 * f; vy = 0.27 / 1.2; status = "WARNING"; }
  else if (m < 10) { cx = 0.69; hipY = 0.81; tilt = 82; status = "FALL_ALERT"; }
  else if (m < 15) { cx = 0.5; hipY = 0.56; tilt = 2; handsUp = true; status = "DISTRESS_ALERT"; }

  const rad = (tilt * Math.PI) / 180;
  const pt = (dy, dx = 0) => ({ x: cx + dx * Math.cos(rad) + dy * Math.sin(rad), y: hipY - dy * Math.cos(rad) + dx * Math.sin(rad) });
  const kps = {};
  kps[0] = pt(0.28); kps[11] = pt(0.19, -0.06); kps[12] = pt(0.19, 0.06);
  const wv = handsUp ? 0.03 * Math.sin(m * 8) : 0;
  kps[13] = handsUp ? pt(0.27, -0.11) : pt(0.10, -0.09);
  kps[14] = handsUp ? pt(0.27, 0.11) : pt(0.10, 0.09);
  kps[15] = handsUp ? pt(0.37 + wv, -0.14) : pt(0.01, -0.10);
  kps[16] = handsUp ? pt(0.37 - wv, 0.14) : pt(0.01, 0.10);
  kps[23] = { x: cx - 0.04, y: hipY }; kps[24] = { x: cx + 0.04, y: hipY };
  kps[25] = { x: cx - 0.045, y: Math.min(0.90, hipY + 0.14) };
  kps[26] = { x: cx + 0.045, y: Math.min(0.90, hipY + 0.14) };
  kps[27] = { x: cx - 0.05, y: Math.min(0.95, hipY + 0.28) };
  kps[28] = { x: cx + 0.05, y: Math.min(0.95, hipY + 0.28) };

  const frames = Math.floor(t * 20) + 1;
  return {
    crowd_count: 1,
    persons: [{ id: 1, status, keypoints: kps, metrics: { torso_angle_deg: tilt, vertical_velocity: vy } }],
    privacy: {
      raw_rgb_transmitted_bytes: 0,
      raw_rgb_discarded_mb: ((frames * 640 * 480 * 3) / 1e6).toFixed(1),
      bandwidth_reduction_pct: 94.6
    }
  };
}

function stopAll() {
  if (demoTimer) { clearInterval(demoTimer); demoTimer = null; }
  if (ws) { ws.close(); ws = null; }
}

document.getElementById("btnDemo").addEventListener("click", () => {
  stopAll();
  demoT = 0;
  document.getElementById("streamMode").textContent = "Offline Synthetic Demo";
  logEvent("Started offline synthetic demo (fall + distress sequence)");
  demoTimer = setInterval(() => { demoT += 0.05; drawScene(buildDemoFrame(demoT)); }, 50);
});

document.getElementById("btnWs").addEventListener("click", () => {
  stopAll();
  ws = new WebSocket("ws://127.0.0.1:8765");
  ws.onopen = () => {
    document.getElementById("streamMode").textContent = "Live WebSocket (ws://127.0.0.1:8765)";
    logEvent("Connected to SLIPID edge telemetry WebSocket");
  };
  ws.onmessage = (ev) => drawScene(JSON.parse(ev.data));
  ws.onerror = () => logEvent("WebSocket error — run `python edge_node/server.py --demo`", true);
});

// Start in Offline Demo automatically so opening index.html works immediately
document.getElementById("btnDemo").click();
