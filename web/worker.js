// Runs app.py in the browser with Pyodide (Python for the web). See browser.js.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
const PARTS = ["cpu", "gpu", "motherboard", "ram", "storage", "psu", "case", "cooler"];
const FILES = [
  "app.py",
  ...["__init__", "catalogue", "engine", "live", "points", "prices", "rules"].map((n) => `pcbuilder/${n}.py`),
  ...PARTS.map((n) => `data/parts/${n}.csv`),
  ...["chipset_support", "cpu_scores", "cpu_scores_older", "gpu_scores", "gpu_scores_older", "launch_prices",
    "manual_prices", "offers"].map((n) => `data/${n}.csv`),
  "data/exchange.json",
];

// Tells the page how far we are, so its loading bar shows real steps.
const tell = (progress, step) => postMessage({ progress, step });

async function boot() {
  let fetched = 0;
  let python;
  const files = Promise.all(FILES.map(async (name) => {
    const response = await fetch(`../${name}`);
    if (!response.ok) throw new Error(`Missing ${name}`);
    const content = new Uint8Array(await response.arrayBuffer());
    if (python) return [name, content];
    tell(Math.round(++fetched / FILES.length * 30), "Getting the parts list");
    if (fetched === FILES.length) tell(30, "Starting the build engine");
    return [name, content];
  }));
  files.catch(() => {}); // reported below, where it is awaited
  const { loadPyodide } = await import(`${PYODIDE}pyodide.mjs`);
  python = await loadPyodide({ indexURL: PYODIDE });
  tell(60, "Adding the tools it needs");
  await python.loadPackage(["micropip", "certifi", "jinja2", "click"]);
  await python.runPythonAsync('import micropip\nawait micropip.install(["flask==3.1.3", "werkzeug==3.1.9"])');
  tell(85, "Loading parts, prices and points");
  python.FS.mkdirTree("/app/pcbuilder");
  python.FS.mkdirTree("/app/data/parts");
  for (const [name, content] of await files) python.FS.writeFile(`/app/${name}`, content);
  return python.runPython(`
import sys
sys.path.insert(0, "/app")
from app import app

def ask(url, method, body):
    reply = app.test_client().open(url, method=method, data=body or None, content_type="application/json")
    return [reply.status_code, reply.get_data(as_text=True)]
ask`);
}

const started = boot();
started.then(() => postMessage({ ready: true }), (error) => { console.error(String(error)); postMessage({ failed: true }); });

onmessage = async ({ data }) => {
  const ask = await started.catch(() => null);
  if (!ask) return postMessage({ failed: true });
  const reply = ask(data.url, data.method, data.body);
  const [status, body] = reply.toJs();
  reply.destroy();
  postMessage({ id: data.id, status, body });
};
