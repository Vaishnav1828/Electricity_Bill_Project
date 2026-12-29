"use strict";
// Charts and small page helpers. The app's maths stays in Python.

const rupee = (n) => "₹" + Math.round(n).toLocaleString("en-IN");
const NS = "http://www.w3.org/2000/svg";

function draw(parent, tag, attributes, text) {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  return parent.appendChild(node);
}

function niceStep(top) {
  const rough = (top || 1) / 5, power = 10 ** Math.floor(Math.log10(rough));
  return [1, 2, 2.5, 5, 10].map((m) => m * power).find((step) => step >= rough);
}

function frame(box, top, format, label) {
  const width = Math.max(280, box.clientWidth), height = 260;
  const area = { left: 52, right: width - 12, top: 26, bottom: height - 28 };
  box.replaceChildren();
  const svg = draw(box, "svg", { viewBox: `0 0 ${width} ${height}`, height, role: "group", "aria-label": label });
  const step = niceStep(top), max = Math.ceil((top || 1) / step) * step;
  const y = (value) => area.bottom - (value / max) * (area.bottom - area.top);
  for (let value = 0; value <= max + step / 2; value += step) {
    draw(svg, "line", { class: "gridline", x1: area.left, x2: area.right, y1: y(value), y2: y(value) });
    draw(svg, "text", { x: area.left - 8, y: y(value) + 4, "text-anchor": "end" }, format(value));
  }
  const tip = document.createElement("div");
  tip.className = "tip";
  tip.hidden = true;
  box.append(tip);
  const showTip = (x, main, detail) => {
    const strong = document.createElement("b");
    strong.textContent = main;
    tip.replaceChildren(strong, detail);
    tip.hidden = false;
    const half = tip.offsetWidth / 2;
    tip.style.left = Math.min(width - half, Math.max(half, x)) + "px";
  };
  return { svg, area, y, tip, showTip };
}

function monthChart(box, data) {
  const start = data.actual.length - 1, end = data.expected.at(-1);
  const { svg, area, y, tip, showTip } = frame(box, Math.max(end, data.budget || 0) * 1.05, rupee,
    `The bill is ${rupee(data.actual.at(-1))} so far and heading for ${rupee(end)}.`);
  const x = (day) => area.left + (day / data.days) * (area.right - area.left);
  const path = (values, from) => values.map((v, i) => `${i ? "L" : "M"}${x(from + i)},${y(v)}`).join("");
  draw(svg, "path", { class: "wash", d: `${path(data.actual, 0)}L${x(start)},${y(0)}L${x(0)},${y(0)}Z` });
  if (data.budget !== null) {
    draw(svg, "line", { class: "limit", x1: area.left, x2: area.right, y1: y(data.budget), y2: y(data.budget) });
    draw(svg, "text", { class: "strong", x: area.left + 4, y: y(data.budget) - 7 }, `Budget ${rupee(data.budget)}`);
  }
  draw(svg, "path", { class: "expected", d: path(data.expected, start) });
  draw(svg, "path", { class: "actual", d: path(data.actual, 0) });
  draw(svg, "circle", { class: "dot", cx: x(start), cy: y(data.actual.at(-1)), r: 5 });
  if (start < data.days) draw(svg, "circle", { class: "dot", cx: x(data.days), cy: y(end), r: 5 });
  for (const day of [1, 8, 15, 22, data.days]) {
    draw(svg, "text", { x: x(day), y: area.bottom + 19, "text-anchor": day === data.days ? "end" : "middle" }, `${day} ${data.month}`);
  }
  const cross = draw(svg, "line", { class: "cross", y1: area.top, y2: area.bottom });
  const hit = draw(svg, "rect", { class: "hit", x: area.left, y: 0, width: area.right - area.left, height: area.bottom });
  hit.addEventListener("pointermove", (event) => {
    const left = event.clientX - box.getBoundingClientRect().left;
    const day = Math.min(data.days, Math.max(1, Math.round((left - area.left) / (area.right - area.left) * data.days)));
    const known = day <= start;
    cross.setAttribute("x1", x(day));
    cross.setAttribute("x2", x(day));
    cross.style.visibility = "visible";
    showTip(x(day), rupee(known ? data.actual[day] : data.expected[day - start]), `${day} ${data.month}, ${known ? "so far" : "expected"}`);
  });
  hit.addEventListener("pointerleave", () => { tip.hidden = true; cross.style.visibility = "hidden"; });
}

function billsChart(box, data, measure) {
  const format = measure === "cost" ? rupee : (n) => n.toLocaleString("en-IN");
  const { svg, area, y, tip, showTip } = frame(box, Math.max(...data.map((d) => d[measure])) * 1.05, format, "Bills by month");
  const slot = (area.right - area.left) / data.length, wide = Math.min(24, slot - 2);
  const every = Math.ceil(52 / slot);
  data.forEach((d, i) => {
    const middle = area.left + slot * (i + 0.5), top = y(d[measure]);
    const value = measure === "cost" ? rupee(d.cost) : `${d.units.toLocaleString("en-IN")} units`;
    const other = measure === "cost" ? `${d.units.toLocaleString("en-IN")} units` : rupee(d.cost);
    const about = `${d.month}${d.forecast ? " forecast" : ""}, ${other}${d.unusual ? ", unusual" : ""}`;
    const group = draw(svg, "g", { tabindex: 0, role: "img", "aria-label": `${value}, ${about}` });
    draw(group, "path", { class: d.forecast ? "column pale" : "column",
      d: columnPath(middle - wide / 2, wide, top, area.bottom) });
    if (d.unusual) draw(group, "text", { class: "strong", x: middle, y: top - 7, "text-anchor": "middle" }, "▲");
    draw(group, "rect", { class: "hit", x: middle - slot / 2, y: area.top, width: slot, height: area.bottom - area.top });
    if ((data.length - 1 - i) % every === 0) {
      draw(svg, "text", { x: middle, y: area.bottom + 19, "text-anchor": "middle" }, d.month.replace(/ 20(\d\d)$/, " $1"));
    }
    hoverable(group, tip, () => showTip(middle, value, about));
  });
}

const amount = (n) => n.toLocaleString("en-IN");

function columnPath(left, wide, top, bottom) {
  const r = Math.max(0, Math.min(4, bottom - top, wide / 2));
  return `M${left},${bottom}V${top + r}q0,${-r} ${r},${-r}h${wide - 2 * r}q${r},0 ${r},${r}V${bottom}Z`;
}

function hoverable(node, tip, show) {
  for (const on of ["pointerenter", "focus"]) node.addEventListener(on, show);
  for (const off of ["pointerleave", "blur"]) node.addEventListener(off, () => { tip.hidden = true; });
}

// Two columns a month: a year earlier, then this period.
function yearsChart(box, data) {
  const compare = data.some((d) => d.before !== null);
  const { svg, area, y, tip, showTip } = frame(box, Math.max(...data.map((d) => Math.max(d.units, d.before || 0))) * 1.05, amount, "Units by month");
  const slot = (area.right - area.left) / data.length;
  const wide = Math.min(compare ? 16 : 24, (slot - 4) / (compare ? 2 : 1) - 1), every = Math.ceil(52 / slot);
  data.forEach((d, i) => {
    const middle = area.left + slot * (i + 0.5), start = compare ? middle - wide - 1 : middle - wide / 2;
    const about = d.before === null ? d.month : `${d.month}. ${d.beforeMonth}: ${amount(d.before)}`;
    const group = draw(svg, "g", { tabindex: 0, role: "img", "aria-label": `${amount(d.units)} units, ${about}` });
    if (d.before !== null) draw(group, "path", { class: "column before", d: columnPath(start, wide, y(d.before), area.bottom) });
    draw(group, "path", { class: "column", d: columnPath(compare ? middle + 1 : start, wide, y(d.units), area.bottom) });
    draw(group, "rect", { class: "hit", x: middle - slot / 2, y: area.top, width: slot, height: area.bottom - area.top });
    if ((data.length - 1 - i) % every === 0) draw(svg, "text", { x: middle, y: area.bottom + 19, "text-anchor": "middle" }, d.month.replace(/ 20(\d\d)$/, " $1"));
    hoverable(group, tip, () => showTip(middle, `${amount(d.units)} units`, about));
  });
}

// One column per gap between readings, as wide as the days it covers.
function dailyChart(box, data) {
  const { svg, area, y, tip, showTip } = frame(box, Math.max(...data.map((d) => d.perDay)) * 1.05, amount, "Units a day between readings");
  const days = data.reduce((sum, d) => sum + d.days, 0);
  let left = area.left;
  data.forEach((d, i) => {
    const wide = d.days / days * (area.right - area.left), about = `a day, ${d.from} to ${d.to}`, middle = left + wide / 2;
    const group = draw(svg, "g", { tabindex: 0, role: "img", "aria-label": `${amount(d.perDay)} units ${about}` });
    draw(group, "path", { class: "column", d: columnPath(left + 1, Math.max(1, wide - 2), y(d.perDay), area.bottom) });
    draw(group, "rect", { class: "hit", x: left, y: area.top, width: wide, height: area.bottom - area.top });
    hoverable(group, tip, () => showTip(middle, `${amount(d.perDay)} units`, about));
    left += wide;
  });
  draw(svg, "text", { x: area.left, y: area.bottom + 19 }, data[0].from);
  draw(svg, "text", { x: area.right, y: area.bottom + 19, "text-anchor": "end" }, data.at(-1).to);
}

for (const box of document.querySelectorAll("[data-chart]")) {
  const data = JSON.parse(box.dataset.values);
  let measure = "cost", lastWidth = 0;
  const charts = { month: monthChart, bills: billsChart, years: yearsChart, daily: dailyChart };
  const redraw = () => charts[box.dataset.chart](box, data, measure);
  new ResizeObserver(() => {
    if (box.clientWidth !== lastWidth) { lastWidth = box.clientWidth; redraw(); }
  }).observe(box);
  const buttons = box.closest("figure")?.querySelectorAll("[data-measure]") ?? [];
  for (const button of buttons) button.addEventListener("click", () => {
    measure = button.dataset.measure;
    for (const b of buttons) b.setAttribute("aria-pressed", b === button);
    box.closest("figure").querySelector("figcaption").textContent = measure === "cost" ? "Cost by month" : "Units by month";
    redraw();
  });
}

// Ask Python what some units would cost. Older answers that arrive late are ignored.
function estimator(show) {
  let latest = 0, timer;
  return (units, month = "") => {
    const mine = ++latest;
    clearTimeout(timer);
    timer = setTimeout(async () => {
      let total = null;
      try {
        const reply = await fetch(`/api/estimate?units=${encodeURIComponent(units)}&month=${encodeURIComponent(month)}`);
        if (reply.ok) total = (await reply.json()).total;
      } catch { /* offline: show nothing */ }
      if (mine === latest) show(total);
    }, 120);
  };
}

for (const input of document.querySelectorAll("[data-estimate]")) {
  const output = document.getElementById(input.dataset.estimate), empty = output.textContent;
  const ask = estimator((total) => { output.textContent = total === null ? empty : `Should cost about ${rupee(total)}`; });
  const { month } = input.form.elements;
  for (const field of [input, month]) field.addEventListener("input", () => ask(input.value, month.value));
}

const savings = document.querySelector("[data-savings]");
if (savings) {
  const sliders = [...document.querySelectorAll("[data-per-hour]")];
  const base = Number(savings.dataset.base), before = Number(savings.dataset.total);
  let less = 0;
  const ask = estimator((total) => {
    if (total === null) return;
    const saved = before - total;
    document.getElementById("saved").textContent = rupee(saved);
    document.getElementById("saved-note").textContent = less
      ? `saved a month, from ${Math.round(less)} fewer units. That's ${rupee(saved * 12)} over 12 months like this one.` : "saved a month";
  });
  const update = () => {
    less = sliders.reduce((sum, s) => sum + (s.dataset.hours - s.value) * s.dataset.perHour, 0);
    ask(Math.max(0, base - less).toFixed(3));
  };
  for (const slider of sliders) slider.addEventListener("input", () => {
    slider.parentElement.querySelector("output").textContent = Number(Number(slider.value).toFixed(1));
    update();
  });
}

const preset = document.querySelector("[data-preset]");
if (preset) preset.addEventListener("input", () => {
  const match = [...document.querySelectorAll("#presets option")].find((option) => option.value === preset.value);
  if (!match) return;
  preset.form.elements.watts.value = match.dataset.watts;
  preset.form.elements.hours.value = match.dataset.hours;
});

const slabs = document.getElementById("slabs");
if (slabs) {
  document.querySelector("[data-add-slab]").addEventListener("click", () => {
    const row = slabs.insertRow(slabs.rows.length - 1);
    for (const [name, label] of [["limit", "Up to, units"], ["rate", "Rupees per unit"]]) {
      const input = Object.assign(document.createElement("input"), { name, required: true, inputMode: "decimal" });
      input.setAttribute("aria-label", label);
      row.insertCell().append(input);
    }
    const remove = Object.assign(document.createElement("button"), { type: "button", className: "link", textContent: "Remove" });
    remove.dataset.removeSlab = "";
    row.insertCell().append(remove);
    row.querySelector("input").focus();
  });
  slabs.addEventListener("click", (event) => {
    if (event.target.matches("[data-remove-slab]")) event.target.closest("tr").remove();
  });
}

const monthPicker = document.querySelector("[data-go-to-month] select");
if (monthPicker) monthPicker.addEventListener("change", () => { location.href = monthPicker.value; });

for (const button of document.querySelectorAll("[data-copy]")) button.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(button.dataset.copy);
    button.textContent = "Copied";
  } catch {
    button.textContent = "Couldn't copy";
  }
  setTimeout(() => { button.textContent = "Copy"; }, 2000);
});

// Google's own button. Its answer goes to Python, which checks it.
const googleBox = document.querySelector("[data-google-client]");
if (googleBox) {
  const showButton = () => {
    google.accounts.id.initialize({
      client_id: googleBox.dataset.googleClient,
      nonce: googleBox.dataset.nonce,
      callback: ({ credential }) => {
        const form = document.getElementById("google-form");
        form.elements.credential.value = credential;
        form.submit();
      },
    });
    google.accounts.id.renderButton(googleBox, { theme: "outline", size: "large", text: googleBox.dataset.text, width: 280 });
  };
  if (window.google?.accounts?.id) showButton();
  else window.onGoogleLibraryLoad = showButton;
}
