// The online version has no server: it runs the same Python app inside the browser.
// Opened through app.py, the page is at "/" and this file does nothing.
if (location.pathname.includes("/web/")) {
  const loading = document.getElementById("loading");
  const worker = new Worker("worker.js", { type: "module" });
  const waiting = new Map();
  let next = 0;
  loading.hidden = false;

  worker.onmessage = ({ data }) => {
    if (data.ready) { loading.hidden = true; return; }
    if (data.failed) {
      loading.textContent = "The app could not start in this browser. Please refresh, or try a newer browser.";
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
