const form = document.querySelector("#search");
const input = document.querySelector("#ids");
const button = form.querySelector("button");
const status = document.querySelector("#status");
const reports = document.querySelector("#reports");

const CATEGORIES = {
  VFR: "Visual flight rules", MVFR: "Marginal visual flight rules",
  IFR: "Instrument flight rules", LIFR: "Low instrument flight rules",
};

const ICONS = {
  "clear-day": "☀️", "clear-night": "🌙", "partly-day": "⛅", "partly-night": "☁️", cloudy: "☁️",
  rain: "🌧️", snow: "❄️", storm: "⛈️", fog: "🌫️", dust: "💨",
};

// Report text goes in through textContent only, never innerHTML.
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function age(seconds) {
  const minutes = Math.max(0, Math.round(Date.now() / 60000 - seconds / 60));
  const ago = minutes < 60 ? `${minutes} min ago` : `${Math.floor(minutes / 60)} h ${minutes % 60} min ago`;
  const time = new Date(seconds * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
  // Routine reports are at least hourly, so 90 minutes means one was missed.
  return el("p", `Observed ${ago} (${time} your time)`, minutes > 90 ? "age old" : "age");
}

function card(r) {
  const article = el("article", "", r.theme);
  const icon = el("span", ICONS[r.theme], "icon");
  icon.setAttribute("aria-hidden", "true");
  const text = el("div");
  text.append(el("h2", `${r.name ?? "Unknown airport"} (${r.id})`), el("p", r.summary, "summary"));
  if (r.observed) text.append(age(r.observed));
  const banner = el("div", "", "banner");
  banner.append(icon, text);

  const body = el("div", "", "body");
  article.append(banner, body);
  body.append(rows([
    ["Temperature", r.temperature], ["Visibility", r.visibility], ["Clouds", r.clouds.join("\n")],
  ]));

  const details = el("details");
  const category = r.category && `${r.category} (${CATEGORIES[r.category] ?? "unknown"})`;
  details.append(el("summary", "Pilot details and original METAR"), rows([
    ["Flight category", category], ["Wind", r.wind], ["Dew point", r.dewpoint], ["Altimeter", r.altimeter],
  ]), el("code", r.raw));
  body.append(details);
  return article;
}

function rows(pairs) {
  const list = el("dl");
  for (const [name, value] of pairs) {
    if (value) list.append(el("dt", name), el("dd", value));
  }
  return list;
}

async function load(ids) {
  button.disabled = true;
  status.textContent = "Loading…";
  reports.replaceChildren();
  try {
    const response = await fetch(`/api/metar?ids=${encodeURIComponent(ids)}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    reports.replaceChildren(...data.reports.map(card));
    status.textContent = data.missing.length ? `No current report for ${data.missing.join(", ")}.` : "";
    history.replaceState(null, "", `?ids=${encodeURIComponent(ids)}`);
  } catch (error) {
    status.textContent = error instanceof TypeError ? "Could not reach the METAR Reader server." : error.message;
  } finally {
    button.disabled = false;
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  load(input.value);
});

const saved = new URLSearchParams(location.search).get("ids");
if (saved) {
  input.value = saved;
  load(saved);
}
