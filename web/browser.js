// The online version has no server: it runs the same Python app inside the browser.
// Opened through app.py, the page is at "/" and this file does nothing.
if (location.pathname.includes("/web/")) {
  const loading = document.getElementById("loading");
  const worker = new Worker("worker.js", { type: "module" });
  const waiting = new Map();
  let next = 0;
  const step = document.getElementById("boot-step");
  const bar = document.getElementById("boot-bar");
  const number = document.getElementById("boot-number");
  const pc = drawPC(document.getElementById("boot-pc"), []);
  let booted;
  window.booted = new Promise((done) => { booted = done; });
  const behind = [document.querySelector("header"), document.querySelector("main")];
  const cover = (on) => behind.forEach((node) => { node.inert = on; }); // keep the keyboard off the covered page
  loading.hidden = false;
  cover(true);

  // Each eighth of the way fits another part to the drawing.
  function showProgress(percent, text) {
    if (step.textContent !== text) step.textContent = text;
    bar.setAttribute("aria-valuenow", percent);
    number.textContent = Math.round(percent);
    bar.firstElementChild.style.transform = `scaleX(${percent / 100})`;
    PC_ORDER.slice(0, Math.floor(percent / 100 * PC_ORDER.length)).forEach(pc.fit);
  }
  async function finish() {
    showProgress(100, "Ready");
    pc.power();
    if (moving()) {
      await wait(500);
      if (!loading.classList.contains("small")) await wipe();
    }
    loading.hidden = true;
    cover(false);
    booted();
  }
  document.getElementById("boot-peek").addEventListener("click", () => { loading.classList.add("small"); cover(false); });

  worker.onmessage = ({ data }) => {
    if (data.progress) return showProgress(data.progress, data.step);
    if (data.ready) return finish();
    if (data.failed) {
      loading.classList.add("small", "stopped");
      cover(false);
      document.getElementById("boot-hint").hidden = true;
      step.textContent = "The app could not start in this browser. Please refresh, or try a newer browser.";
      waiting.forEach((done) => done(new Response('{"error":"The app could not start. Please refresh the page."}', { status: 503 })));
      waiting.clear();
      return;
    }
    waiting.get(data.id)(new Response(data.body, { status: data.status, headers: { "Content-Type": "application/json" } }));
    waiting.delete(data.id);
  };

  window.browserApi = (url, options = {}) => new Promise((done) => {
    waiting.set(++next, done);
    worker.postMessage({ id: next, url, method: options.method || "GET", body: options.body || "" });
  });
}
