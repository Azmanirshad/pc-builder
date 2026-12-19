const form = document.getElementById("form");
const result = document.getElementById("result");
const checker = document.getElementById("checker");
const answer = document.getElementById("answer");

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

function link(text, url) {
  const a = el("a", "", text);
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener";
  return a;
}

const day = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long" });

async function getJSON(url, options) {
  const response = await (window.browserApi || fetch)(url, options);
  const data = await response.json();
  if (!response.ok) throw Object.assign(new Error(data.error), { friendly: true });
  return data;
}

function showError(box, error) {
  box.replaceChildren(el("p", "warn", error.friendly ? error.message : "Something went wrong. Please try again."));
}

function format(n, currency) {
  const whole = currency === "INR" || currency === "LKR"; // nobody uses the small coins for these
  return n.toLocaleString(currency === "INR" ? "en-IN" : "en-GB",
    { style: "currency", currency, currencyDisplay: "narrowSymbol", ...(whole && { maximumFractionDigits: 0 }) });
}

const KINDS = { shop: "", estimate: " estimate", maker: " estimate from the maker's price", similar: " estimate from similar cards", guess: " rough guess" };

const partOf = (label) => [...document.getElementById("finder").elements.category.options].find((o) => o.text === label).value;

// --- The PC at the top of the page lights up the parts that earn the most points for each purpose ---
const LEANS = {
  gaming: [["gpu", "cpu"], "For gaming, most points come from the graphics card and processor."],
  video: [["cpu", "gpu"], "For video editing, most points come from the processor and graphics card."],
  coding: [["cpu", "ram"], "For coding, most points come from the processor and memory."],
  content: [["cpu", "gpu"], "For content creation, the processor and graphics card count almost equally."],
};
const heroBox = document.getElementById("hero-pc");
const hero = drawPC(heroBox, moving() ? [] : PC_ORDER);
onScreen.observe(heroBox);

function showLeans() {
  const [parts, words] = LEANS[form.elements.purpose.value];
  hero.light(parts);
  document.getElementById("leans").textContent = words;
}
form.elements.purpose.forEach((radio) => radio.addEventListener("change", showLeans));

// The drawing is swapped for the 3D PC once that has loaded. Without 3D, or with motion off, the drawing stays.
function load3D() {
  const view = document.getElementById("hero-view");
  if (!moving() || navigator.connection?.saveData || view.querySelector("iframe")) return;
  const frame = el("iframe");
  frame.src = "machine.html?auto";
  frame.title = "A gaming PC coming apart and going back together";
  frame.tabIndex = -1;
  frame.setAttribute("aria-hidden", "true");
  addEventListener("message", (event) => {
    if (event.source === frame.contentWindow && event.data === "pc-ready") view.classList.add("in-3d");
  });
  view.append(frame);
}
addEventListener("motionchange", () => { if (heroBuilt) load3D(); });
let heroBuilt = false;

async function assembleHero() {
  for (const part of PC_ORDER) {
    hero.fit(part);
    if (moving()) await wait(130);
  }
  hero.power();
  showLeans();
  heroBuilt = true;
  load3D();
}

// --- The "Building your PC" screen: fits the real chosen parts one by one. It can be skipped ---
const maker = document.getElementById("maker");
document.getElementById("maker-skip").addEventListener("click", () => maker.close());

async function makeBuild(asking) {
  if (!moving()) return asking;
  const step = document.getElementById("maker-step");
  const list = document.getElementById("maker-list");
  const score = document.getElementById("maker-points");
  const pc = drawPC(document.getElementById("maker-pc"), []);
  const number = document.getElementById("maker-number");
  const bar = document.getElementById("maker-bar").firstElementChild;
  let percent = 0;
  const progress = (to) => {
    const from = percent;
    percent = to;
    bar.style.transform = `scaleX(${to / 100})`;
    countUp(number, to, (n) => String(Math.max(from, n)), 260);
  };
  list.replaceChildren();
  bar.style.transform = "scaleX(0)";
  number.textContent = "0";
  score.textContent = "0";
  step.textContent = "Comparing parts that fit together";
  maker.classList.add("thinking");
  maker.showModal();
  // Closing the screen (the button or Esc) jumps straight to the result.
  const skipped = new Promise((done) => maker.addEventListener("close", done, { once: true }));
  const pause = (ms) => Promise.race([wait(ms), skipped]);
  try {
    const [build] = await Promise.all([asking, pause(700)]);
    maker.classList.remove("thinking");
    const chosen = new Map(build.parts.map((p) => [partOf(p.label), p]));
    if (!chosen.has("gpu")) pc.remove("gpu");
    step.textContent = "Fitting the parts";
    let points = 0;
    for (const [i, id] of PC_ORDER.entries()) {
      if (!maker.open) break;
      progress(Math.round((i + 1) / PC_ORDER.length * 100));
      const part = chosen.get(id);
      if (!part && id !== "cooler") continue;
      pc.fit(id);
      const row = el("li");
      row.append(el("span", "kind", part ? part.label : "CPU cooler"), el("span", "name", part ? part.name : "Comes with the processor"));
      list.append(row);
      const before = points;
      points += part ? part.points : build.box_cooler;
      countUp(score, points, (n) => String(Math.max(before, n)), 260);
      await pause(300);
    }
    pc.power();
    step.textContent = "Everything fits";
    await pause(750);
    if (maker.open) await wipe();
    return build;
  } finally {
    maker.close();
  }
}

// A half circle that fills up to the points, with a mark at each level.
function gauge(points) {
  const spot = (n, r) => [110 - r * Math.cos(n / 1000 * Math.PI), 110 - r * Math.sin(n / 1000 * Math.PI)].map((x) => x.toFixed(1)).join(" ");
  const marks = [450, 600, 700, 800].map((n) => `<path class="mark${points >= n ? " passed" : ""}" d="M${spot(n, 76)}L${spot(n, 84)}"/>`).join("");
  const box = el("div", "gauge");
  box.setAttribute("aria-hidden", "true");
  box.innerHTML = `<svg viewBox="0 0 220 118"><path class="track" d="M14 110a96 96 0 0 1 192 0"/><path class="fill" pathLength="1000" d="M14 110a96 96 0 0 1 192 0"/>${marks}</svg>`;
  box.querySelector(".fill").style.setProperty("--left", 1000 - Math.min(1000, points));
  const number = el("span", "gauge-number");
  countUp(number, points, String);
  box.append(number);
  return box;
}

function meter(share) {
  const bar = el("div", "meter");
  bar.setAttribute("aria-hidden", "true"); // the number is always written next to it
  const fill = el("i");
  fill.style.transform = `scaleX(${Math.min(1, share)})`;
  bar.append(fill);
  return bar;
}

function showBuild(build) {
  const money = (n) => format(n, build.currency);
  result.replaceChildren();
  const top = el("div", "top panel");
  const left = el("div");
  left.append(el("h2", "", `Your ${build.purpose.toLowerCase()} PC`),
    el("div", "points", `${build.points} of 1,000 points. Level: ${build.level}`),
    el("div", "soft", build.budget === null ? "The cheapest we found that reaches this level"
      : `${money(build.budget - build.total)} under your ${money(build.budget)} budget`));
  const total = el("div", "total");
  countUp(total, build.total, money);
  top.append(gauge(build.points), left, total);
  result.append(top);

  if (build.parts.some((p) => p.kind === "estimate")) {
    result.append(el("p", "warn", `Prices marked "estimate" are ${build.estimate}. ` +
      `Local shops may charge more or less, so compare before you buy.`));
  }
  if (build.stale) result.append(el("p", "warn", "Our prices have not updated for over two weeks. Check them before you buy."));
  const list = el("ul", "parts");
  const drawing = el("div", "built plate");
  const pc = drawPC(drawing);
  pc.power();
  onScreen.observe(drawing);
  if (!build.parts.some((p) => partOf(p.label) === "gpu")) pc.remove("gpu");
  for (const part of build.parts) {
    const row = reveal(el("li"));
    row.dataset.id = part.id;
    const id = partOf(part.label);
    for (const event of ["pointerenter", "focusin"]) row.addEventListener(event, () => pc.light([id]));
    for (const event of ["pointerleave", "focusout"]) row.addEventListener(event, () => pc.light([]));
    const icon = el("span", "part-icon");
    icon.innerHTML = partIcon(id);
    // Closed: icon, name and price. Everything else is in the drop-down.
    const price = el("span", "price", money(part.price));
    if (part.kind !== "shop") price.append(el("span", "soft", part.kind === "guess" ? " rough guess" : " estimate"));
    const why = el("p", "", part.reason);
    if (part.kind === "shop") {
      why.append(` Cheapest we found: ${part.store}, ${day(part.checked_on)}. `, part.url ? link("See price", part.url) : "");
    }
    const shops = el("div", "shops");
    part.others.forEach((o) => shops.append(link(`${o.store} ${money(o.price)}`, o.url)));
    part.shops.forEach((s) => shops.append(link(s.shop, s.url)));
    const label = el("div", "kind", `${part.label} `);
    if (part.out_of) label.append(el("span", "points", `${part.points} of ${part.out_of} points`));
    const summary = el("summary");
    summary.append(icon, el("span", "unseen", `${part.label}: `), el("span", "name", part.name), price);
    const more = el("div", "more");
    more.append(label);
    if (part.out_of) more.append(meter(part.points / part.out_of));
    more.append(why);
    if (!["shop", "estimate", "guess"].includes(part.kind)) more.append(el("p", "", `The price is an${KINDS[part.kind]}.`));
    more.append(el("strong", "", "Compare shops"), shops);
    const fold = el("details");
    fold.append(summary, more);
    row.append(fold);
    list.append(row);
  }
  const notes = el("ul", "soft");
  [...build.notes, ...(build.box_cooler ? [`The cooler in the CPU's box adds ${build.box_cooler} points.`] : []), `Oldest price used: ${day(build.oldest)}.`].forEach((note) => notes.append(el("li", "", note)));

  const copy = el("button", "plain", "Copy parts list");
  copy.type = "button";
  copy.addEventListener("click", async () => {
    const lines = build.parts.map((p) => `${p.label}: ${p.name} - ${money(p.price)}${KINDS[p.kind]}`);
    try {
      await navigator.clipboard.writeText([...lines, `Total: ${money(build.total)}, ${build.points} points`].join("\n"));
      copy.textContent = "Copied";
    } catch {
      copy.textContent = "Couldn't copy";
    }
  });
  const bench = el("div", "bench");
  bench.append(drawing, list);
  result.append(bench);
  if (build.elsewhere.length) {
    const table = reveal(el("table", "places"));
    const most = Math.max(build.total, ...build.elsewhere.map((p) => p.converted));
    const here = { country: form.elements.country.selectedOptions[0].text, total: build.total, currency: build.currency,
      converted: build.total, missing: 0, estimate: build.parts.some((p) => p.kind !== "shop") };
    for (const place of [here, ...build.elsewhere]) {
      const row = table.insertRow();
      row.insertCell().textContent = place.country;
      row.insertCell().textContent = format(place.total, place.currency) + (place.estimate ? " estimate" : "")
        + (place.missing ? `, plus ${place.missing} part${place.missing > 1 ? "s" : ""} with no price` : "");
      const cost = row.insertCell();
      cost.append(place === here ? "your country" : `about ${money(place.converted)}`, meter(place.converted / most));
    }
    result.append(el("h3", "", "The same PC in other countries"), 
      el("p", "soft", `It scores ${build.points} points in every country. Only the price changes.`), table);
  }
  result.append(notes, copy);
  if (liveReady) addLiveButton(build, list, money);
}

// --- Live prices: a paid search, so only when someone asks for it ---
let liveReady = false;
const country = () => form.elements.country.value;
const findLive = (parts, where) => getJSON("/api/live", {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ country: where, parts }),
});

function liveText(found, money) {
  const text = el("p", "good", `Live price: ${money(found.price)} at ${found.store}. `);
  text.append(link("See offer", found.url), el("br"), el("span", "soft", `Listed as: ${found.title}`));
  found.others.forEach((o) => text.append(el("br"), link(`${o.store} ${money(o.price)}`, o.url)));
  return text;
}

function addLiveButton(build, list, money) {
  const where = country();
  const box = el("div", "live");
  const button = el("button", "plain", "Check live prices now");
  button.type = "button";
  const message = el("p", "soft", "Searches shops in your country for these exact parts.");
  message.setAttribute("role", "status");
  box.append(button, message);
  list.before(box);
  button.addEventListener("click", async () => {
    button.disabled = true;
    message.textContent = "Searching shops. This can take up to 20 seconds.";
    try {
      const found = await findLive(build.parts.map((p) => p.id), where);
      let total = 0;
      let count = 0;
      for (const part of build.parts) {
        const live = found[part.id];
        const row = [...list.children].find((r) => r.dataset.id === part.id);
        row.querySelector(".good, .missed")?.remove();
        row.append(live ? liveText(live, money) : el("p", "missed", `No live price found, so we kept ${money(part.price)}.`));
        total += live ? live.price : part.price;
        count += live ? 1 : 0;
      }
      message.className = "points";
      const over = build.budget !== null && total > build.budget ? ` That is ${money(total - build.budget)} over your budget.` : "";
      message.textContent = `New total: ${money(total)}, using live prices for ${count} of ${build.parts.length} parts.${over} Delivery may cost extra.`;
    } catch (error) {
      message.textContent = error.friendly ? error.message : "Something went wrong. Please try again.";
    }
    button.disabled = false;
  });
}

async function runBuild(query, watch = true) {
  const button = form.querySelector("button");
  button.disabled = true;
  try {
    const asking = getJSON(`/api/build?${query}`);
    showBuild(await (watch ? makeBuild(asking) : asking));
  } catch (error) {
    showError(result, error);
  }
  result.hidden = false;
  button.disabled = false;
  result.focus({ preventScroll: true });
  result.scrollIntoView({ block: "start", behavior: moving() && !watch ? "smooth" : "auto" });
}

// Send only the starting point in use: a budget or a points level.
function readForm() {
  const data = new FormData(form);
  data.delete(data.get("start") === "level" ? "budget" : "level");
  return new URLSearchParams(data).toString();
}

function showStart() {
  const level = form.elements.start.value === "level";
  document.getElementById("budget-field").hidden = level;
  document.getElementById("level-field").hidden = !level;
  form.elements.budget.disabled = level;
}
form.elements.start.forEach((radio) => radio.addEventListener("change", showStart));

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const query = readForm();
  history.replaceState(null, "", `?${query}`); // so a build can be bookmarked or shared
  runBuild(query);
});

// Start with the visitor's own country, guessed from their clock and browser language. They can change it.
function guessCountry() {
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const byZone = { "Asia/Kolkata": "IN", "Asia/Calcutta": "IN", "Asia/Colombo": "LK", "Europe/London": "GB" }[zone];
  return byZone || (navigator.language === "en-US" ? "US" : "GB");
}

async function start() {
  const { country, budget } = form.elements;
  const [countries, live] = await Promise.all([getJSON("/api/countries"), getJSON("/api/live")]);
  liveReady = live.ready;
  for (const [code, info] of Object.entries(countries)) country.add(new Option(info.name, code));
  const showSymbol = () => { document.getElementById("symbol").textContent = countries[country.value].symbol.trim(); };

  country.value = guessCountry();
  const saved = new URLSearchParams(location.search);
  if (countries[saved.get("country")]) country.value = saved.get("country");
  budget.value = countries[country.value].budget;
  for (const [name, value] of saved) {
    const field = form.elements[name];
    if (!field || name === "country") continue;
    if (field.type === "checkbox") field.checked = value === "1";
    else field.value = value;
  }
  showSymbol();
  showStart();
  document.querySelectorAll("button[type=submit]").forEach((button) => { button.disabled = false; });

  let current = country.value;
  country.addEventListener("change", () => {
    // Same money, new currency, rounded to two figures: £1,500 becomes ₹180,000.
    const same = budget.value / countries[current].rate * countries[country.value].rate;
    if (same > 0) budget.value = Number(same.toPrecision(2));
    current = country.value;
    showSymbol();
    if (result.hidden || !form.reportValidity()) return;
    const query = readForm(); // same build, new prices: no need for the building screen again
    history.replaceState(null, "", `?${query}`);
    runBuild(query, false);
  });
  await window.booted; // the online version's loading screen, if there is one
  if (saved.has("purpose")) runBuild(readForm());
  await assembleHero();
}
document.querySelectorAll("button[type=submit]").forEach((button) => { button.disabled = true; });
document.querySelectorAll("#part, #check").forEach(reveal);
showLeans();
start().catch((error) => { showError(result, error); result.hidden = false; });

// --- Part names suggested while typing ---
function suggest(input, list, category) {
  let timer;
  input.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const names = await getJSON(`/api/parts/${category()}?q=${encodeURIComponent(input.value)}`).catch(() => []);
      document.getElementById(list).replaceChildren(...names.map((n) => new Option("", n)));
    }, 150);
  });
}

// --- Points and prices for one part ---
const finder = document.getElementById("finder");
const found = document.getElementById("found");
suggest(finder.elements.name, "name-list", () => finder.elements.category.value);
finder.elements.category.addEventListener("change", () => {
  finder.elements.name.value = "";
  document.getElementById("name-list").replaceChildren();
});

function showPart(part) {
  const scores = el("div", "points");
  for (const [label, n] of Object.entries(part.points)) scores.append(el("span", "", `${label}: ${n} of 100 `), meter(n / 100));
  if (!scores.children.length) scores.textContent = "No speed score for this one yet";
  const title = el("div", "part-title");
  title.innerHTML = `<span class="part-icon">${partIcon(finder.elements.category.value)}</span>`;
  title.append(el("h3", "", part.name));
  const table = el("table");
  for (const place of part.prices) {
    const row = table.insertRow();
    row.insertCell().textContent = place.country;
    row.insertCell().textContent = place.price === null ? "Price not found" : format(place.price, place.currency) + KINDS[place.kind];
    const where = row.insertCell();
    if (place.store) where.append(`${place.store}, ${day(place.checked_on)} `, place.url ? link("See price", place.url) : "");
  }
  const shops = el("div", "shops");
  part.shops.forEach((s) => shops.append(link(s.shop, s.url)));
  found.replaceChildren(title, scores,
    el("div", "soft", part.specs.join(", ")), table, el("strong", "", "Search shops near you"), shops);
  if (!liveReady) return;
  const where = country();
  const button = el("button", "plain", "Check live price now");
  const answerBox = el("div");
  button.type = "button";
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const live = (await findLive([part.id], where))[part.id];
      const currency = part.prices.find((p) => p.here).currency;
      answerBox.replaceChildren(live ? liveText(live, (n) => format(n, currency)) : el("p", "warn", "Price not found. Try the shop links."));
    } catch (error) {
      showError(answerBox, error);
    }
    button.disabled = false;
  });
  found.append(button, answerBox);
}

finder.addEventListener("submit", async (event) => {
  event.preventDefault();
  const query = new URLSearchParams(new FormData(finder));
  query.set("country", form.elements.country.value);
  try {
    showPart(await getJSON(`/api/part?${query}`));
  } catch (error) {
    showError(found, error);
  }
});

// --- Compatibility checker ---
suggest(checker.elements.motherboard, "motherboard-list", () => "motherboard");
suggest(checker.elements.cpu, "cpu-list", () => "cpu");

function showAnswer(data) {
  answer.replaceChildren();
  if (data.answer) {
    const fit = el("div", `fit ${data.answer}`);
    fit.innerHTML = `<svg class="pc" viewBox="0 0 240 92" aria-hidden="true"><g class="part on"><path class="trace" d="M0 46h92M148 46h92M120 0v18M120 74v18"/><rect class="line socket" x="92" y="18" width="56" height="56" rx="4"/><g class="chip"><rect class="line body" x="99" y="25" width="42" height="42" rx="3"/><rect class="core" x="109" y="35" width="22" height="22" rx="2"/></g></g></svg>`;
    answer.append(fit);
    const titles = { yes: "Yes, they work together.", update: "Maybe. It may need a BIOS update.", no: "No, they don't work together.", unknown: "We're not sure." };
    const box = el("p", { yes: "good", no: "bad" }[data.answer] || "warn");
    box.append(el("strong", "", titles[data.answer]), " ", data.reason);
    answer.append(box);
  }
  answer.append(el("p", "", `${data.board} takes ${data.ram} memory.`));
  for (const [kind, title] of [["yes", "Processors that work"], ["update", "May need a BIOS update first"]]) {
    if (!data.fits[kind].length) continue;
    const more = el("details");
    more.open = !data.answer && kind === "yes";
    const names = el("ul", "soft");
    data.fits[kind].forEach((n) => names.append(el("li", "", n)));
    more.append(el("summary", "", `${title} (${data.fits[kind].length})`), names);
    answer.append(more);
  }
}

checker.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    showAnswer(await getJSON(`/api/check?${new URLSearchParams(new FormData(checker))}`));
  } catch (error) {
    showError(answer, error);
  }
});
