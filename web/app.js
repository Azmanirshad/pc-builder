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

function showBuild(build) {
  const money = (n) => format(n, build.currency);
  result.replaceChildren();
  const top = el("div", "top");
  const left = el("div");
  left.append(el("h2", "", `Your ${build.purpose.toLowerCase()} PC`),
    el("div", "points", `${build.points} of 1,000 points. Level: ${build.level}`),
    el("div", "soft", build.budget === null ? "The cheapest we found that reaches this level"
      : `${money(build.budget - build.total)} under your ${money(build.budget)} budget`));
  top.append(left, el("div", "total", money(build.total)));
  result.append(top);

  if (build.parts.some((p) => p.kind === "estimate")) {
    result.append(el("p", "warn", `Prices marked "estimate" are ${build.estimate}. ` +
      `Local shops may charge more or less, so compare before you buy.`));
  }
  if (build.stale) result.append(el("p", "warn", "Our prices have not updated for over two weeks. Check them before you buy."));
  const list = el("ul", "parts");
  for (const part of build.parts) {
    const row = el("li");
    row.dataset.id = part.id;
    const price = el("span", "price", money(part.price));
    price.append(el("span", "soft", KINDS[part.kind]));
    const why = el("p", "", part.reason);
    if (part.kind === "shop") {
      why.append(` Cheapest we found: ${part.store}, ${day(part.checked_on)}. `, part.url ? link("See price", part.url) : "");
    }
    const where = el("details");
    const shops = el("div", "shops");
    part.others.forEach((o) => shops.append(link(`${o.store} ${money(o.price)}`, o.url)));
    part.shops.forEach((s) => shops.append(link(s.shop, s.url)));
    where.append(el("summary", "", "Compare shops"), shops);
    const label = el("span", "kind", `${part.label} `);
    if (part.out_of) label.append(el("span", "points", `${part.points} of ${part.out_of} points`));
    row.append(label, el("span", "name", part.name), price, why, where);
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
  result.append(list);
  if (build.elsewhere.length) {
    const table = el("table");
    for (const place of build.elsewhere) {
      const row = table.insertRow();
      row.insertCell().textContent = place.country;
      row.insertCell().textContent = format(place.total, place.currency) + (place.estimate ? " estimate" : "")
        + (place.missing ? `, plus ${place.missing} part${place.missing > 1 ? "s" : ""} with no price` : "");
      row.insertCell().textContent = `about ${money(place.converted)}`;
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

async function runBuild(query) {
  const button = form.querySelector("button");
  button.disabled = true;
  try {
    showBuild(await getJSON(`/api/build?${query}`));
  } catch (error) {
    showError(result, error);
  }
  result.hidden = false;
  button.disabled = false;
  result.focus({ preventScroll: true });
  result.scrollIntoView({ block: "start" });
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

  let current = country.value;
  country.addEventListener("change", () => {
    // Same money, new currency, rounded to two figures: £1,500 becomes ₹180,000.
    const same = budget.value / countries[current].rate * countries[country.value].rate;
    if (same > 0) budget.value = Number(same.toPrecision(2));
    current = country.value;
    showSymbol();
    if (!result.hidden) form.requestSubmit();
  });
  if (saved.has("purpose")) runBuild(readForm());
}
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
  const scores = Object.entries(part.points).map(([label, n]) => `${label}: ${n} of 100`).join(", ");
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
  found.replaceChildren(el("h3", "", part.name), el("div", "points", scores || "No speed score for this one yet"),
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
