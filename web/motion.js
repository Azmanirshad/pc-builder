// The moving parts of the page: the PC drawing, the circuit background, and the pause button.
// Everything here is decoration. With motion off, the page shows the finished state straight away.

// --- Motion on or off: follows the device setting until the visitor chooses ---
const root = document.documentElement;
const motionButton = document.getElementById("motion");
const prefersStill = matchMedia("(prefers-reduced-motion: reduce)");
const moving = () => root.dataset.motion !== "off";

function setMotion(on) {
  root.dataset.motion = on ? "on" : "off";
  motionButton.textContent = on ? "Pause motion" : "Play motion";
  window.dispatchEvent(new Event("motionchange"));
}
function savedMotion() {
  try { return localStorage.getItem("motion"); } catch { return null; }
}
motionButton.addEventListener("click", () => {
  setMotion(!moving());
  try { localStorage.setItem("motion", root.dataset.motion); } catch { /* private window: lasts for this visit */ }
});
prefersStill.addEventListener("change", () => { if (!savedMotion()) setMotion(!prefersStill.matches); });

// --- The PC drawing. Each part is a group, so it can be dropped in, lit up or used alone as an icon ---
const PC_ORDER = ["case", "motherboard", "cpu", "cooler", "ram", "storage", "psu", "gpu"]; // the order people fit them
const ICON_BOX = { case: "0 0 340 400", motherboard: "26 24 212 252", cpu: "84 74 52 52", cooler: "58 48 104 104",
  ram: "168 44 60 112", storage: "62 164 92 28", psu: "26 292 122 84", gpu: "32 196 232 72" };

const fan = (x, y, r) => `<circle class="line" cx="${x}" cy="${y}" r="${r}"/><g class="fan">${
  [0, 60, 120, 180, 240, 300].map((turn) =>
    `<path d="M${x} ${y} q${r * .55} ${-r * .12} ${r * .5} ${-r * .72} q${-r * .42} ${r * .05} ${-r * .5} ${r * .72}z" transform="rotate(${turn} ${x} ${y})"/>`).join("")
}<circle class="hub" cx="${x}" cy="${y}" r="${r * .2}"/></g>`;

const ART = {
  case: `<rect class="line body" x="8" y="8" width="324" height="376" rx="10"/><path class="line" d="M8 284H266M266 8V384M40 384v8h34v-8M266 384v8h34v-8"/>
    ${fan(299, 72, 25)}${fan(299, 142, 25)}${fan(299, 212, 25)}<circle class="lamp" cx="299" cy="346" r="6"/>`,
  motherboard: `<rect class="line board" x="30" y="28" width="204" height="244" rx="4"/>
    <path class="trace" d="M136 92h20l10-10M136 100h30M136 108h20l10 10M110 126v22l-10 10v8M98 126v14l-30 30v28M122 126v30l14 14v28M84 92H62l-10-10V52M84 108H66l-14 14v60"/>
    <path class="line" d="M42 240h150M42 254h110"/><rect class="line" x="36" y="36" width="20" height="12"/><rect class="line" x="200" y="206" width="22" height="22"/>`,
  cpu: `<path class="line" d="M92 78v-3M101 78v-3M110 78v-3M119 78v-3M128 78v-3M92 122v3M101 122v3M110 122v3M119 122v3M128 122v3M88 82h-3M88 91h-3M88 100h-3M88 109h-3M88 118h-3M132 82h3M132 91h3M132 100h3M132 109h3M132 118h3"/>
    <rect class="line body" x="88" y="78" width="44" height="44" rx="3"/><rect class="core" x="98" y="88" width="24" height="24" rx="2"/>`,
  cooler: `<rect class="line glass" x="62" y="52" width="96" height="96" rx="8"/>${fan(110, 100, 43)}`,
  ram: [174, 187, 200, 213].map((x) => `<rect class="line body" x="${x}" y="48" width="8" height="104" rx="1"/><path class="chips" d="M${x + 4} 58v84"/>`).join(""),
  storage: `<rect class="line body" x="66" y="168" width="84" height="20" rx="2"/><path class="chips" d="M76 178h14M96 178h14M116 178h14"/><circle class="line" cx="143" cy="178" r="3"/>`,
  psu: `<rect class="line body" x="30" y="296" width="114" height="76" rx="4"/>${fan(72, 334, 28)}<path class="line" d="M112 318h20M112 334h20M112 350h20"/>`,
  gpu: `<rect class="line body" x="36" y="200" width="224" height="64" rx="6"/>${fan(86, 232, 25)}${fan(148, 232, 25)}<path class="line" d="M190 214h56M190 232h56M190 250h56"/>`,
};

// `on` is the list of parts already fitted; the rest show as faint outlines.
function drawPC(box, on = PC_ORDER) {
  box.innerHTML = `<svg class="pc" viewBox="0 0 340 400" aria-hidden="true" focusable="false">${
    PC_ORDER.map((part) => `<g class="part${on.includes(part) ? " on" : ""}" data-part="${part}">${ART[part]}</g>`).join("")
  }<path class="cable" d="M144 318h44l14-14v-20"/><path class="cable to-gpu" d="M144 350h92l12-12v-74"/></svg>`;
  const group = (part) => box.querySelector(`[data-part="${part}"]`);
  return {
    fit: (part) => group(part).classList.add("on"),
    remove: (part) => { group(part).remove(); box.querySelector(`.to-${part}`)?.remove(); },
    light: (parts) => PC_ORDER.forEach((part) => group(part)?.classList.toggle("hot", parts.includes(part))),
    power: () => box.firstElementChild.classList.add("powered"),
  };
}

const partIcon = (part) => `<svg class="pc icon" viewBox="${ICON_BOX[part]}" aria-hidden="true" focusable="false"><g class="part on">${ART[part]}</g></svg>`;

// --- Small helpers ---
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

// Numbers run up to their value. The real text is always the last thing written.
function countUp(node, value, show, ms = 1100) {
  const final = show(value);
  node.textContent = final;
  if (!moving()) return;
  const begin = performance.now();
  (function step(now) {
    const t = Math.min(1, Math.max(0, (now - begin) / ms));
    node.textContent = t < 1 && moving() ? show(Math.round(value * (1 - (1 - t) ** 4))) : final;
    if (t < 1 && moving()) requestAnimationFrame(step);
  })(begin);
}

// A slash across the whole screen. Resolves while the screen is covered, so the page can change behind it.
async function wipe() {
  if (!moving()) return;
  const cover = document.createElement("div");
  cover.className = "wipe";
  cover.setAttribute("aria-hidden", "true");
  cover.innerHTML = "<i></i><i></i>";
  document.body.append(cover);
  if (cover.showPopover) { cover.popover = "manual"; cover.showPopover(); } // above an open dialog
  setTimeout(() => cover.remove(), 1000);
  await wait(430);
}

// Things with class "reveal" wait until they are scrolled into view.
const seen = new IntersectionObserver((entries) => entries.forEach((entry) => {
  if (!entry.isIntersecting) return;
  entry.target.classList.add("seen");
  seen.unobserve(entry.target);
}), { threshold: .12 });
const reveal = (node) => { node.classList.add("reveal"); seen.observe(node); return node; };

// Drawings stop moving while they are off the screen.
const onScreen = new IntersectionObserver((entries) => entries.forEach((e) => e.target.classList.toggle("resting", !e.isIntersecting)));

// --- Circuit board background: fixed tracks with signals running along them ---
(function circuit() {
  const canvas = document.getElementById("circuit");
  const ctx = canvas.getContext("2d");
  const board = document.createElement("canvas");
  let tracks = [], signals = [], scale = 1, frame = 0, last = 0;

  function makeTrack(width, height) {
    const step = 28;
    const points = [[Math.round(Math.random() * width / step) * step, Math.round(Math.random() * height / step) * step]];
    let turn = Math.floor(Math.random() * 4) * 2; // eight directions, starting on a straight one
    for (let i = 0; i < 5; i++) {
      const length = step * (1 + Math.floor(Math.random() * 5));
      const [x, y] = points.at(-1);
      points.push([x + Math.round(Math.cos(turn * Math.PI / 4)) * length, y + Math.round(Math.sin(turn * Math.PI / 4)) * length]);
      turn += Math.random() < .5 ? 1 : -1; // 45 degree bends, like a real board
    }
    const lengths = points.slice(1).map(([x, y], i) => Math.hypot(x - points[i][0], y - points[i][1]));
    return { points, lengths, total: lengths.reduce((a, b) => a + b, 0) };
  }

  function at(track, distance) {
    let i = 0;
    while (i < track.lengths.length - 1 && distance > track.lengths[i]) distance -= track.lengths[i++];
    const [a, b] = [track.points[i], track.points[i + 1]];
    const t = Math.min(1, Math.max(0, distance / track.lengths[i]));
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
  }

  const newSignal = () => ({ track: tracks[Math.floor(Math.random() * tracks.length)], gone: -Math.random() * 500, speed: 90 + Math.random() * 130 });

  function layOut() {
    const { innerWidth: width, innerHeight: height } = window;
    scale = Math.min(devicePixelRatio || 1, 1.5);
    for (const c of [canvas, board]) { c.width = width * scale; c.height = height * scale; }
    tracks = Array.from({ length: Math.round(width * height / 26000) + 6 }, () => makeTrack(width, height));
    signals = Array.from({ length: width < 700 ? 6 : 14 }, newSignal);
    const b = board.getContext("2d");
    b.scale(scale, scale);
    b.strokeStyle = b.fillStyle = "rgba(43, 255, 78, .13)";
    for (const { points } of tracks) {
      b.beginPath();
      points.forEach(([x, y]) => b.lineTo(x, y));
      b.stroke();
      for (const [x, y] of [points[0], points.at(-1)]) { b.beginPath(); b.arc(x, y, 3, 0, 7); b.fill(); }
    }
    paint(0);
  }

  function paint(seconds) {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(board, 0, 0);
    ctx.scale(scale, scale);
    if (!moving()) return;
    signals.forEach((signal, i) => {
      signal.gone += signal.speed * seconds;
      if (signal.gone > signal.track.total + 60) signals[i] = signal = newSignal();
      for (let tail = 0; tail < 9; tail++) {
        const spot = signal.gone - tail * 6;
        if (spot < 0 || spot > signal.track.total) continue;
        const [x, y] = at(signal.track, spot);
        ctx.fillStyle = `rgba(43, 255, 78, ${.75 * (1 - tail / 9)})`;
        ctx.fillRect(x - 1, y - 1, 2, 2);
      }
    });
  }

  function loop(now) {
    frame = requestAnimationFrame(loop);
    if (now - last < 32) return; // 30 frames a second is plenty here, and kinder to phones
    paint(Math.min(.1, (now - last) / 1000));
    last = now;
  }
  function run() {
    cancelAnimationFrame(frame);
    if (moving() && !document.hidden) frame = requestAnimationFrame(loop);
    else paint(0);
  }

  let timer, width = innerWidth;
  addEventListener("resize", () => {
    if (innerWidth === width && innerHeight <= canvas.height / scale) return; // a phone hiding its address bar
    width = innerWidth;
    clearTimeout(timer);
    timer = setTimeout(layOut, 200);
  });
  addEventListener("motionchange", run);
  document.addEventListener("visibilitychange", run);
  setMotion(savedMotion() ? savedMotion() === "on" : !prefersStill.matches);
  layOut();
})();
