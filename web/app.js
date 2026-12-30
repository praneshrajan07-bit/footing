// Footing's page. It loads ready-made answers and shows them; it sends nothing anywhere.
// Add ?names=off to the address to hide every name, for a talk or a screenshot.

const HIDE = new URLSearchParams(location.search).get("names") === "off";
const YEARLY_INTEREST = 0.16; // Banking Law 14-a, as applied in the State's own rulings
const SENATE = "https://www.nysenate.gov/legislation/laws";
const REVIEW_RULE = "https://www.law.cornell.edu/regulations/new-york/12-NYCRR-221.1";
const PROJECT_PAGE = "https://apps.labor.ny.gov/wpp/doFindProject.do?method=doIt&prcNumber=";

const $ = (id) => document.getElementById(id);
const answer = $("answer");
const files = new Map();

async function load(path) {
  if (!files.has(path)) {
    const reply = await fetch(`data/${path}`);
    if (!reply.ok) throw new Error(reply.status === 404 ? "missing" : "unreachable");
    files.set(path, await reply.json());
  }
  return files.get(path);
}

// Answers come in 256 groups, so whoever hosts this page cannot tell which firm was looked up.
function group(key) {
  let h = 2166136261;
  for (const byte of new TextEncoder().encode(key)) h = Math.imul(h ^ byte, 16777619) >>> 0;
  return ((h ^ (h >>> 16)) & 255).toString(16).padStart(2, "0");
}

async function find(kind, key) {
  const body = (await load(`${kind}/${group(key)}.json`))[key];
  if (!body) throw new Error("missing");
  return body;
}

function el(tag, props, ...inside) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === false || v == null) continue;
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k === "cls" ? "class" : k, v === true ? "" : v);
  }
  node.append(...inside.flat(3).filter((x) => x != null && x !== false));
  return node;
}

const money = (n) => n.toLocaleString("en-US", { style: "currency", currency: "USD" });
// A rate is shown with every decimal it has, so that a calculator gives the same sum.
const rate = (n) => (Math.abs(n * 100 - Math.round(n * 100)) < 1e-6 ? money(n) : `$${+n.toFixed(4)}`);
const count = (n) => n.toLocaleString("en-US");
const many = (n, one, more = `${one}s`) => `${count(n)} ${n === 1 ? one : more}`;
const day = (iso) => new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-US",
  { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 6e4).toISOString().slice(0, 10); // here, not in London
const hours = (h) => `${+h.toFixed(2)} ${h === 1 ? "hour" : "hours"}`;

const hidden = new Map();
function name(real, kind = "Firm") {
  if (!HIDE) return real;
  const key = `${kind}|${real}`;
  if (!hidden.has(key)) hidden.set(key, `${kind} ${[...hidden.keys()].filter((k) => k.startsWith(`${kind}|`)).length + 1}`);
  return hidden.get(key);
}

// ---- the answers a contractor records ----
//
// The public record says what was filed. Only the firm can say why, and only its contractor
// hears it. Each answer covers the lines it was given for: a line filed later is a new question.
// The book is kept in this browser and nowhere else.

const BOOK = "footing.answers";
const RESULTS = { asked: "Asked, no answer yet", explained: "The firm explained it", corrected: "The form was wrong and is corrected", paid: "The workers were paid the difference" };
const SETTLES = ["explained", "corrected", "paid"];
// Nothing is ever erased. Asking again about lines that were settled opens them again.

// For each job and firm, every entry in the order it was made.
function readBook() {
  try {
    const book = JSON.parse(localStorage.getItem(BOOK)) || {};
    return Object.fromEntries(Object.entries(book).map(([k, a]) => [k, Array.isArray(a) ? a : [a]]));
  } catch { return {}; }
}
function writeBook(book) {
  try { localStorage.setItem(BOOK, JSON.stringify(book)); return true; } catch { return false; }
}
const job = (prc) => (prc.match(/^20[0-3]\d{7}(?!\d)/) || [prc])[0];
const page = (i) => `${job(i.project)}|${i.firm}`;
const lineKey = (i) => [i.week, i.trade, i.st_hours, i.st_rate, i.ot_hours, i.ot_rate, i.week_pay, ...(i.times > 1 ? [`x${i.times}`] : [])].join("|");

function settled(i, book = readBook()) {
  const last = (book[page(i)] || []).findLast((a) => a.lines.includes(lineKey(i)));
  return Boolean(last && SETTLES.includes(last.result));
}

// The same pay for the same week is one person's, on whatever job it was filed. A total counts it once.
function once(short) {
  const weeks = new Map();
  for (const i of short) {
    const person = [i.firm, i.week, i.trade, i.st_rate, i.ot_rate, i.week_pay || `${i.st_hours}|${i.ot_hours}|${i.project}`].join("|");
    weeks.set(person, Math.max(weeks.get(person) || 0, i.owed));
  }
  return [...weeks.values()].reduce((t, n) => t + n, 0);
}

// What is still open among these lines, once the recorded answers are taken into account.
function open(items) {
  const book = readBook();
  const left = items.filter((i) => !settled(i, book));
  const short = left.filter((i) => i.kind === "short");
  return { short, asks: left.filter((i) => i.kind === "ask"), closed: items.length - left.length,
    owed: once(short), lines: (list) => list.reduce((t, i) => t + i.times, 0) };
}

// The same worker at the same rate comes back every week. All of those lines are one question.
function gather(items) {
  const groups = new Map();
  for (const i of items) {
    const both = i.kind === "short" || i.why === "benefits" || i.why === "overtime";
    const key = [i.kind, i.why, i.firm, i.project, i.trade, i.apprentice, i.st_rate, both && i.ot_rate, settled(i)].join("|");
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(i);
  }
  const total = (list, what) => list.reduce((t, i) => t + i[what], 0);
  return [...groups.values()].map((list) => {
    const ends = list.map((i) => i.week).sort();
    return { ...list[0], list, owed: total(list, "owed"), if_not: total(list, "if_not"), count: total(list, "times"),
      when: (list.length > 1 ? `${many(total(list, "times"), "line")}, ` : "") +
        (ends[0] === ends.at(-1) ? `week ending ${day(ends[0])}` : `weeks ending ${day(ends[0])} to ${day(ends.at(-1))}`) };
  }).sort((a, b) => (a.kind !== "short") - (b.kind !== "short") || b.owed - a.owed || b.if_not - a.if_not);
}

const answered = (a) => `${day(a.on)}, ${many(a.lines.length, "line")}: ${RESULTS[a.result] || "Opened again"}.${a.note ? ` "${a.note}"` : ""}`;

// With names hidden, links carry a number instead of the name.
const shy = [];
const to = (kind, id) => {
  if (!HIDE) return `#/${kind}/${id}`;
  if (!shy.includes(`${kind}|${id}`)) shy.push(`${kind}|${id}`);
  return `#/${kind}/hidden-${shy.indexOf(`${kind}|${id}`)}`;
};
const from = (id) => (/^hidden-\d+$/.test(id || "") ? shy[+id.slice(7)]?.split("|")[1] : id);

const interest = (items) => items.reduce((sum, i) => {
  const days = Math.max(0, (Date.now() - Date.parse(`${i.week}T00:00:00Z`)) / 864e5);
  return sum + i.owed * YEARLY_INTEREST * (days / 365);
}, 0);

function status(row) {
  if (row.short) return { cls: "short", text: `${money(row.owed)} missing` };
  if (row.ask) return { cls: "ask", text: `Ask ${many(row.ask, "question")}` };
  if (row.closed) return { cls: "ok", text: "Answered" };
  if (!row.judged) return { cls: "none", text: "Not judged" };
  if (row.judged < 0.9 * row.lines) return { cls: "ok", text: `Nothing found in ${count(row.judged)} of ${count(row.lines)} lines` };
  return { cls: "ok", text: "Nothing found" };
}
const statusOf = (items, judged, lines) => {
  const o = open(items);
  return status({ short: o.short.length, ask: gather(o.asks).length, owed: o.owed, closed: o.closed, judged, lines });
};
const judgedOf = (body) => body.lines - body.kinds.unknown;
const tag = (s) => el("span", { cls: `tag ${s.cls}` }, s.text);
const out = (href, text) => el("a", { href, target: "_blank", rel: "noopener" }, text);

// ---- one payroll line, in words ----

const place = (i) => (i.counties.length > 3 ? `the ${i.counties.length} counties named for this job`
  : i.counties.map((c) => `${c} County`).join(" or "));
const TOPIC = { title: "the worker's title", county: "the county", residential: "the kind of job", trade: "the trade",
  benefits: "benefits on overtime", overtime: "the overtime rate", forty: "the hours above 40", rate: "the rate", week: "the rate",
  slip: "a number on the form", box: "the overtime hours", corrected: "a corrected form" };

// Why a line is a question: what the form shows, and what would settle it.
function question(i, owed = i.if_not) {
  const law = i.law;
  const otherwise = `at least ${money(owed)} is owed.`;
  const paid = `Paid ${rate(i.st_rate)} an hour.`;
  return {
    title: () => [`${paid} That is ${law.label}. The form says ${i.apprentice ? "apprentice" : "journeyworker"}.`,
      `If this is a registered apprentice, correct the title on the form${i.still ? `, and at least ${money(i.still)} is still missing for overtime` : ""}. If not, ${otherwise}`],
    county: () => [`${paid} That is exactly the wage listed for this trade in ${law.county} County. The State's record and the form put this job in ${place(i)}.`,
      `If the firm used the wage of the wrong county, ${otherwise}`],
    residential: () => [`${paid} That is exactly the State's wage for this trade on residential work.`,
      `If the job is residential, correct the trade on the form. If not, ${otherwise}`],
    trade: () => [`${paid} That is exactly the wage listed for another trade there: ${law.title}. The form says ${i.trade}.`,
      `If the work was that of the other trade, correct the form. If not, ${otherwise}`],
    benefits: () => [`The overtime rate of ${rate(i.ot_rate)} leaves out the cash benefits that are part of the ordinary rate of ${rate(i.st_rate)}.`,
      `Benefits are owed for overtime hours too. If they were paid another way, add them to the form. If not, ${otherwise}`],
    overtime: () => [`The overtime rate of ${rate(i.ot_rate)} is ${i.ot_rate > i.st_rate ? `only ${rate(i.ot_rate - i.st_rate)} above` : "no higher than"} the ordinary rate of ${rate(i.st_rate)}. ` +
      "In total the line still pays the least the law allows, but it does not show overtime pay.",
      `Ask how the overtime was paid. If it was paid as filed, ${otherwise}`],
    forty: () => [`${hours(i.st_hours)} are filed at the ordinary rate. Above 40 in one week, every hour is overtime.`,
      `If the line covers two weeks, file each by itself. If some hours are holiday pay, or were paid as overtime, show it. If not, ${otherwise}`],
    rate: () => [`The ordinary rate of ${rate(i.st_rate)} is below the lowest wage listed for this trade, ${rate(i.lowest.rate)}. In total the line still pays enough.`,
      `Check the rate that was typed. If it is right, ${otherwise}`],
    week: () => [`At these rates the line pays ${money(i.total.paid)}, less than the least the law allows for these hours (${money(i.total.least)}). ` +
      `But the form's total for the week is ${money(i.week_pay)}. That is enough, if it is for this project only, as the State asks.`,
      `Ask which number is right. If the total includes other work, ${otherwise}`],
    slip: () => [law.label, `Ask for the rate that was paid. If the form is right, ${otherwise}`],
    box: () => [`${hours(i.ot_hours)} are filed as overtime, at a rate too low for overtime. The whole week has only ${hours(i.st_hours + i.ot_hours)}.`,
      `If they were ordinary hours, move them on the form. If they were overtime, ${otherwise}`],
    corrected: () => ["The same pay is also filed for that week on this project at a lawful rate. This looks like a form that was corrected, or one person's week on two lines.",
      `Ask whether the first form was replaced. If both stand, ${otherwise}`],
  }[i.why]();
}

// The sum for a short line shows every number it uses, so that a reader can repeat it.
function sum(i) {
  const t = i.total;
  const paid = [i.st_hours && `${hours(i.st_hours)} × ${rate(i.st_rate)}`, i.ot_hours && `${hours(i.ot_hours)} × ${rate(i.ot_rate)}`];
  const least = [t.ordinary && `${hours(t.ordinary)} × ${rate(t.wage)}`, t.late && `${hours(t.late)} overtime × ${rate(t.overtime)}`];
  const add = (parts) => parts.filter(Boolean).join(" + ");
  return [
    [`The line pays: ${add(paid)} = `, money(t.paid)],
    [`The least the State allows for these hours: ${add(least)} = `, money(t.least)],
    t.counted > t.paid && [`But the form says that ${money(i.week_pay)} was paid for the week. That is more than its rates add up to, so it is counted instead: `, money(t.counted)],
    ["Missing: at least ", money(i.owed)],
    `${rate(t.wage)} is the lowest wage it lists for ${i.apprentice ? "an apprentice in " : ""}this trade in ${place(i)}.` +
      (t.late ? " Overtime is that wage and a half." : ""),
    i.kept_old_rate && "The firm paid this same rate before 1 July 2026, when the State's wages went up.",
    "An innocent reason would be on the form: " + (i.st_rate < t.wage && !i.apprentice ? "an apprentice filed as a journeyworker, " : "") +
      "a wrong trade, address, rate or number of hours. Then correct the form.",
  ].filter(Boolean);
}

const filed = (i) => [i.st_hours ? `${hours(i.st_hours)} at ${rate(i.st_rate)}` : `ordinary rate ${rate(i.st_rate)}`,
  i.ot_hours ? `${hours(i.ot_hours)} overtime at ${rate(i.ot_rate)}` : null].filter(Boolean).join(", ");
const record = (i, text) => (HIDE ? null : out(i.source, text));

function card(g, showProject) {
  const i = g.list[0]; // the line with the most at stake speaks for the rest
  const closed = settled(i);
  const short = g.kind === "short";
  const several = g.list.length > 1;
  const heading = [short ? `At least ${money(g.owed)} short` : `Ask about ${TOPIC[g.why]}`, i.trade, i.apprentice && "Apprentice",
    g.when, showProject && `project ${i.project}`].filter(Boolean).join(" · ");
  const words = short ? sum(i) : question(i, g.if_not);
  return el("article", { cls: `line ${closed ? "closed" : g.kind}` },
    closed ? el("p", { cls: "note" }, "Closed by the answer you recorded.") : null,
    el("h4", {}, heading),
    several ? el("p", {}, `${short ? "The largest," : "For example, the"} week ending ${day(i.week)}: ${short ? "" : `${filed(i)}.`}`) : short ? null : el("p", {}, `Filed: ${filed(i)}.`),
    words.map((w) => (Array.isArray(w) ? el("p", { cls: "sum" }, w[0], el("b", {}, w[1])) : el("p", { cls: short ? "maybe" : null }, w))),
    several ? each(g, short) : i.times > 1 ? el("p", {}, twice(i)) : null,
    el("p", { cls: "sources" }, several ? null : record(i, "This line at the State"),
      [i.law, i.lowest].filter((e, n) => !n || e.page !== i.law.page).map((e) => [
        out(`${stats.law.source}#page=${e.page}`, `The State's wage schedule, page ${e.page}`),
        el("span", {}, `${e.title}, ${e.county} County. ${many(e.confirmed_by, "other firm")} filed exactly the wages listed there.`)])));
}

const twice = (i) => `${count(i.times)} lines with the same pay for the same week were filed: as many workers, or one filed more than once. The amount is counted once.`;

// Every line behind a card, each with its own sum and its own link to the State.
function each(g, short) {
  const head = ["Week ending", "Ordinary", "Overtime", ...(short ? ["Paid", "Least allowed", "Missing"] : ["Owed if not"]), HIDE ? null : "At the State"].filter(Boolean);
  const num = (text) => el("td", { cls: "num" }, text);
  return el("details", {}, el("summary", {}, `All ${many(g.list.length, "line")}`), el("div", { cls: "wide" }, el("table", { cls: "small" },
    el("thead", {}, el("tr", {}, head.map((h, n) => el("th", { scope: "col", cls: n && n < head.length - (HIDE ? 0 : 1) ? "num" : null }, h)))),
    el("tbody", {}, [...g.list].sort((a, b) => a.week.localeCompare(b.week)).map((i) => el("tr", {},
      el("td", {}, day(i.week), i.times > 1 ? ` (${i.times} with the same pay, counted once)` : null),
      num(i.st_hours ? `${+i.st_hours.toFixed(2)} h × ${rate(i.st_rate)}` : ""), num(i.ot_hours ? `${+i.ot_hours.toFixed(2)} h × ${rate(i.ot_rate)}` : ""),
      short ? [num(money(i.total.paid)), num(money(i.total.least)), num(money(i.owed))] : num(money(i.if_not)),
      HIDE ? null : el("td", {}, record(i, "record"))))))));
}

function cards(items, showProject, first = 8) {
  const all = gather(items);
  const box = el("div", {}, all.slice(0, first).map((g) => card(g, showProject)));
  if (all.length > first) {
    box.append(el("p", { cls: "more" }, el("button", { type: "button", cls: "quiet", onclick: (e) => {
      e.target.parentNode.replaceWith(...all.slice(first).map((g) => card(g, showProject)));
    } }, `Show ${count(all.length - first)} more`)));
  }
  return box;
}

// ---- things a person takes away ----

function csv(items) {
  const head = ["firm", "project", "week_ending", "trade", "identical_lines", "hours", "rate", "overtime_hours", "overtime_rate",
    "result", "at_least_short", "owed_if_no_innocent_reason", "lowest_lawful_wage", "schedule_page", "state_record"];
  const cell = (v) => `"${String(v).replace(/"/g, '""').replace(/^([=+@-])/, "'$1")}"`;
  const rows = items.map((i) => [name(i.firm), HIDE ? "" : i.project, i.week, i.trade, i.times, i.st_hours, i.st_rate, i.ot_hours, i.ot_rate,
    i.kind === "short" ? "below the law as filed" : `ask about ${TOPIC[i.why]}`, i.owed.toFixed(2), i.if_not.toFixed(2),
    i.lowest.rate, i.lowest.page, HIDE ? "" : i.source]);
  return [head, ...rows].map((r) => r.map(cell).join(",")).join("\r\n");
}

function save(filename, text, type = "text/csv") {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = el("a", { href: url, download: filename });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function letter(firm, project, items) {
  const all = gather(items);
  const short = all.filter((g) => g.kind === "short");
  const asks = all.filter((g) => g.kind === "ask");
  const point = (g) => `- ${g.trade}, ${rate(g.st_rate)} an hour, ${g.when}. ` +
    (g.kind === "short" ? `At least ${money(g.owed)} below the State's wage schedule (page ${g.law.page}).`
      : `${question(g.list[0], g.if_not).at(-1)}`);
  return [
    `To: ${name(firm)}`,
    `Project: ${project}`,
    "",
    "We checked the payroll you filed with the State for this project against the State's wage schedule." +
    " As main contractor we are responsible for it (Labor Law, section 223), so we ask you to look at the points below.",
    "",
    ...(short.length ? [`Below the schedule as filed, at least ${money(short.reduce((t, g) => t + g.owed, 0))} in total:`, ...short.map(point), ""] : []),
    ...(asks.length ? ["Questions about the form:", ...asks.map(point), ""] : []),
    "For each point please either correct the filing, or pay the difference and send us proof of payment.",
    "If something is right as it stands, tell us why and we will correct our own records.",
    "",
    "Please answer by: [date]",
  ].join("\n");
}

function showLetter(firm, project, items) {
  const text = el("textarea", { "aria-label": "Letter to the subcontractor" });
  text.value = letter(firm, project, items);
  const said = el("span", { role: "status", cls: "note" });
  const box = el("dialog", { "aria-label": "Letter" },
    el("h3", {}, "A letter you can change and send"),
    el("p", { cls: "note" }, "Nothing is sent from here. Check your subcontract before you hold back any money."),
    text,
    el("div", { cls: "actions" },
      el("button", { type: "button", onclick: async () => {
        try { await navigator.clipboard.writeText(text.value); said.textContent = "Copied."; }
        catch { text.select(); said.textContent = "Press Ctrl+C to copy."; }
      } }, "Copy the letter"),
      el("button", { type: "button", cls: "quiet", onclick: () => box.remove() }, "Close"), said));
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
}

// New York may cut a main contractor's penalty when it reviewed its subcontractors' payrolls.
// So the page can be kept as a dated record of what was checked, and against what.
function proof(body, what) {
  const short = (print) => print.slice(0, 16).replace(/(.{4})(?=.)/g, "$1 ");
  return el("section", { cls: "proof" },
    el("h3", {}, "Keep this as proof that you checked"),
    el("p", {}, "One of the things New York may weigh when it sets a main contractor's penalty is whether it reviewed its subcontractors' certified payrolls (",
      out(REVIEW_RULE, "12 NYCRR 221.1"), "). Print this page and keep it with the job. "),
    el("p", {}, el("b", {}, "It also shows what you knew, and when."), " So write to the firm first, record what it says, and ask your lawyer before you send it to anyone."),
    el("p", { cls: "note" }, `${what}: ${many(body.lines, "line")} filed, ${count(judgedOf(body))} of them judged, on ${day(today())}. ` +
      `State's record of ${day(stats.published)}, fingerprint ${short(stats.fingerprint)}. ` +
      `Wage schedule of ${stats.law.published}, fingerprint ${short(stats.law.sha256)}.`),
    el("p", { cls: "sign" }, "Checked by: ______________________   Signature: ______________________"),
    el("div", { cls: "actions" }, el("button", { type: "button", cls: "quiet", onclick: () => print() }, "Print this record")));
}

function recordAnswer(project, firm, items, done) {
  const key = `${project}|${firm}`;
  const left = items.filter((i) => !settled(i));
  const also = el("input", { type: "checkbox", id: "also" });
  const note = el("textarea", { id: "said", rows: 3 });
  const choices = Object.entries(RESULTS).map(([value, text]) =>
    el("label", { cls: "choice" }, el("input", { type: "radio", name: "result", value, checked: value === "asked" }), text));
  const said = el("span", { role: "status", cls: "note" });
  const box = el("dialog", { "aria-label": "Record the answer" },
    el("h3", {}, `What did ${name(firm)} say?`),
    el("fieldset", {}, el("legend", {}, `About ${many(gather(left.length ? left : items).length, "point")}, ${many(left.length || items.length, "line")} on this job`), choices),
    left.length && left.length < items.length ? el("label", { cls: "choice", for: "also" }, also, `Also the ${many(items.length - left.length, "line")} answered before`) : null,
    el("label", { for: "said" }, "In their words, with any proof they sent (optional)"), note,
    el("p", { cls: "note" }, "Added to the history of this firm on this job. Earlier entries stay as they are. Kept in this browser, for this address only: save them to a file under Check a list."),
    el("div", { cls: "actions" },
      el("button", { type: "button", onclick: () => {
        const result = box.querySelector("input:checked").value;
        const book = readBook();
        book[key] = [...(book[key] || []), { on: today(), at: new Date().toISOString(), result, note: note.value.trim(), lines: (left.length && !also.checked ? left : items).map(lineKey) }];
        if (writeBook(book)) { box.remove(); done(); } else said.textContent = "This browser does not keep data. Print the page instead.";
      } }, "Save"),
      el("button", { type: "button", cls: "quiet", onclick: () => box.remove() }, "Close"), said));
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
}

// ---- pages ----

function notJudged(body) {
  if (!body.kinds.unknown) return null;
  return el("details", {}, el("summary", {}, `${many(body.kinds.unknown, "line")} could not be judged from the public record`),
    el("ul", { cls: "prose" }, Object.entries(body.unsure).map(([why, n]) => el("li", {}, `${count(n)}: ${why}`))));
}

function summary(body, who) {
  const o = open(body.items);
  const asks = gather(o.asks).length;
  const maybe = o.asks.reduce((t, i) => t + i.if_not, 0);
  const firms = new Set(o.short.map((i) => i.firm)).size;
  const askMore = asks ? `Ask ${many(asks, "question")} about ${many(o.lines(o.asks), o.short.length ? "more line" : "line")}. The pay is lawful if the form is wrong in the way it seems to be. If it is not, at least ${money(maybe)} is owed.` : null;
  const closed = o.closed ? el("p", {}, `${many(o.closed, "line")} closed by the answers you recorded.`) : null;
  if (o.short.length) {
    return el("div", { cls: "decision short" },
      el("strong", { cls: "big" }, `At least ${money(o.owed)} is missing, as filed`),
      el("p", {}, `On ${many(o.lines(o.short), "line")}${who === "project" ? ` from ${many(firms, "firm")}` : ""}, everything the line pays is less than the least the State allows anyone in that trade there for those hours.`),
      askMore && el("p", {}, askMore), closed,
      el("p", {}, `If the State finds it first, interest runs at 16% a year (${money(interest(o.short))} so far) and a penalty can add up to 25%. The main contractor that hired the firm answers for all of it, whether it knew or not.`),
      who === "project" ? el("p", {}, el("b", {}, "Ask before you pay."), " A form can be wrong where the pay was right. You have ", out(`${SENATE}/STF/139-F`, "seven days"),
        " after you are paid to pay your subcontractors, less what is needed to settle claims against them. What a firm cannot explain is what to settle first; your subcontract says how much you may hold back.") : null);
  }
  const judged = judgedOf(body);
  const rest = `${count(body.kinds.right)} of ${many(body.lines, "line")} pay a wage the State lists for that trade there, to the cent. Another ${count(body.kinds.clear)} show nothing below the law.` +
    (body.kinds.unknown ? ` ${count(body.kinds.unknown)} could not be judged.` : "");
  if (asks) {
    return el("div", { cls: "decision ask" },
      el("strong", { cls: "big" }, `Nothing missing for certain. ${many(asks, "question")} to ask.`),
      el("p", {}, askMore), closed, el("p", {}, rest));
  }
  return el("div", { cls: "decision" },
    el("strong", { cls: "big" }, o.closed ? "Every question has an answer" : !judged ? "Nothing here could be judged"
      : judged < 0.9 * body.lines ? `Nothing below the law in the ${count(judged)} lines that could be judged` : "Nothing below the law in what was filed"),
    closed, el("p", {}, rest));
}

// Counts the pages asked for. An answer that arrives after a newer page was asked for is dropped,
// or a person clicking quickly could read the wrong firm.
let turn = 0;

async function showProject(key) {
  const mine = turn;
  const body = await find("project", key);
  if (mine !== turn) return;
  const title = HIDE ? name(key, "Project") : body.name || `Project ${key}`;
  document.title = `${title}: Footing`;
  const flagged = body.firms.filter((f) => f.short || f.ask);
  const of = (f) => body.items.filter((i) => i.firm === f.key);
  const book = readBook();
  answer.replaceChildren(
    el("h2", {}, title),
    el("p", { cls: "meta" }, [HIDE ? null : `Project ${key}`, HIDE ? null : body.agency || null, many(body.firms.length, "firm"),
      many(body.lines, "payroll line"), `weeks ending ${day(body.first)} to ${day(body.last)}`].filter(Boolean).join(" · "),
      HIDE ? null : [" · ", out(PROJECT_PAGE + key, "this project at the State")]),
    summary(body, "project"),
    body.items.length ? el("div", { cls: "actions" },
      el("button", { type: "button", cls: "quiet", onclick: () => save(`footing-${HIDE ? "project" : key}.csv`, csv(body.items)) }, "Save the lines (CSV)")) : "",
    el("h3", {}, "Firms on this project"),
    el("table", {},
      el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Firm"), el("th", { scope: "col", cls: "num" }, "Lines"), el("th", { scope: "col" }, "Last week filed"), el("th", { scope: "col" }, "Result"))),
      el("tbody", {}, body.firms.map((f) => el("tr", {},
        el("td", { cls: "name" }, el("a", { href: to("firm", f.id) }, name(f.key))),
        el("td", { cls: "num", "data-label": "Lines" }, count(f.lines)),
        el("td", { cls: "when", "data-label": "Last week filed" }, day(f.last)),
        el("td", {}, tag(statusOf(of(f), f.judged, f.lines)), book[`${key}|${f.key}`] ? el("span", { cls: "note" }, ` ${RESULTS[book[`${key}|${f.key}`].at(-1).result]}`) : null))))),
    ...flagged.map((f) => {
      const items = of(f);
      const history = book[`${key}|${f.key}`] || [];
      const fresh = history.length ? items.filter((i) => !history.some((a) => a.lines.includes(lineKey(i)))) : [];
      const left = items.filter((i) => !settled(i, book));
      return el("section", {},
        el("h3", {}, name(f.key)),
        history.map((a) => el("p", { cls: "answer" }, answered(a))),
        fresh.length ? el("p", {}, `${many(fresh.length, "line")} filed since then.`) : null,
        el("div", { cls: "actions" },
          el("button", { type: "button", cls: "quiet",
            onclick: () => showLetter(f.key, HIDE ? title : `${body.name || ""} (${key})`, left.length ? left : items) }, "Write to this firm"),
          el("button", { type: "button", cls: "quiet", onclick: () => recordAnswer(key, f.key, items, () => showProject(key)) },
            history.length ? "Add to the history" : "Record the answer")),
        cards(items, false));
    }),
    notJudged(body) || "", proof(body, HIDE ? title : `Project ${key}`));
}

async function showFirm(id) {
  const mine = turn;
  const body = await find("firm", id);
  if (mine !== turn) return;
  document.title = `${name(body.firm)}: Footing`;
  answer.replaceChildren(
    el("h2", {}, name(body.firm)),
    el("p", { cls: "meta" }, [many(body.lines, "payroll line"), `on ${many(body.projects.length, "project")}`,
      `weeks ending ${day(body.first)} to ${day(body.last)}`].join(" · ")),
    summary(body, "firm"),
    body.items.length ? el("div", { cls: "actions" },
      el("button", { type: "button", cls: "quiet", onclick: () => save("footing-firm.csv", csv(body.items)) }, "Save the lines (CSV)")) : "",
    body.items.length ? el("h3", {}, "What to look at") : "",
    body.items.length ? cards(body.items, !HIDE) : "",
    notJudged(body) || "",
    body.projects.length ? el("h3", {}, "Projects") : "",
    body.projects.length ? el("table", {},
      el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Project"), el("th", { scope: "col", cls: "num" }, "Lines"), el("th", { scope: "col" }, "Result"))),
      el("tbody", {}, body.projects.slice(0, 200).map((p) => el("tr", {},
        el("td", { cls: "name" }, el("a", { href: to("project", p.key) }, HIDE ? name(p.key, "Project") : p.name || p.key)),
        el("td", { cls: "num", "data-label": "Lines" }, count(p.lines)),
        el("td", {}, tag(statusOf(body.items.filter((i) => job(i.project) === p.key), p.judged, p.lines))))))) : "", proof(body, name(body.firm)));
}

const plain = (s) => s.toLowerCase().replace(/&/g, " and ").replace(/[^a-z0-9 ]+/g, " ")
  .replace(/\b(the|inc|incorporated|llc|corp|corporation|co|company|ltd|lp|llp)\b/g, " ").replace(/\s+/g, " ").trim();

async function showList() {
  document.title = "Check a list: Footing";
  const box = el("textarea", { id: "names", rows: 8, spellcheck: "false" });
  try { box.value = localStorage.getItem("footing.names") || ""; } catch { /* private window */ }
  const result = el("div", { role: "status" });
  const run = async () => {
    const typed = [...new Set(box.value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean))];
    try { localStorage.setItem("footing.names", box.value); } catch { /* private window */ }
    if (!typed.length) { result.replaceChildren(el("p", { cls: "note" }, "Paste at least one name.")); return; }
    const all = await load("firms.json");
    const index = new Map();
    for (const f of all) index.set(plain(f[0]), [...(index.get(plain(f[0])) || []), f]);
    const rows = [];
    for (const t of typed) {
      const number = t.match(/20[0-3]\d{7}/);
      if (number) {
        const body = await find("project", number[0]).catch(() => null);
        rows.push({ typed: t, body, href: to("project", number[0]), text: name(`${number[0]} ${body?.name || ""}`, "Project") });
        continue;
      }
      const p = plain(t);
      let found = index.get(p) || [];
      if (!found.length && p.length > 3) found = all.filter((f) => plain(f[0]).startsWith(p)).slice(0, 5);
      if (!found.length) rows.push({ typed: t });
      const unsure = found.length > 1 ? ` (one of ${found.length} that fit "${t}")` : "";
      for (const f of found) rows.push({ typed: t, body: await find("firm", f[1]), href: to("firm", f[1]), text: name(f[0]), unsure });
    }
    const firms = rows.filter((r) => r.href?.startsWith("#/firm") && !r.unsure);
    for (const r of rows) r.owed = r.body ? open(r.body.items).owed : -1;
    const owed = (firms.length ? firms : rows.filter((r) => !r.unsure)).reduce((s, r) => s + Math.max(0, r.owed), 0); // a job and its firms overlap
    rows.sort((a, b) => b.owed - a.owed);
    const row = (r) => {
      const s = r.body ? statusOf(r.body.items, judgedOf(r.body), r.body.lines)
        : { cls: "none", text: "No paid payroll line found since 1 July" };
      return el("tr", {}, el("td", { cls: "name" }, r.body ? [el("a", { href: r.href }, r.text), r.unsure] : r.typed),
        el("td", { cls: "num", "data-label": "Lines" }, r.body ? count(r.body.lines) : "0"), el("td", {}, tag(s)));
    };
    result.replaceChildren(
      el("h3", {}, owed ? `Across this list, at least ${money(owed)} is missing as filed` : "Nothing below the law was found for this list"),
      el("table", {}, el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Firm or project"), el("th", { scope: "col", cls: "num" }, "Lines"), el("th", { scope: "col" }, "Result"))),
        el("tbody", {}, rows.map(row))),
      el("p", { cls: "note" }, "A name that fits several firms is not in the sum above. A firm's amount covers all its public work, not only yours. Paste a project number to see one job. " +
        "A name that is not found may be filed under another spelling, or may not have filed."));
  };
  answer.replaceChildren(
    el("h2", {}, "Check a list"),
    el("p", { cls: "meta" }, "Paste subcontractors' names or project numbers from your accounting system, one on each line. The list stays in this browser."),
    el("label", { for: "names" }, "Names or project numbers"), box,
    el("div", { cls: "actions" }, el("button", { type: "button", onclick: run }, "Check the list")), result, carryBook());
}

// The answers belong to whoever recorded them, so they can be saved, moved and shared as one file.
function carryBook() {
  const size = Object.values(readBook()).flat().length;
  const said = el("span", { role: "status", cls: "note" });
  const pick = el("input", { type: "file", accept: "application/json", "aria-label": "Answers saved earlier", hidden: true, onchange: async () => {
    try {
      const theirs = JSON.parse(await pick.files[0].text());
      const mine = readBook();
      let added = 0;
      const same = (a) => [a.at || a.on, a.result, a.note, a.lines.join()].join("\n");
      for (const [k, list] of Object.entries(theirs)) {
        for (const a of [list].flat()) {
          if (!RESULTS[a?.result] || !Array.isArray(a.lines) || !/^\d{4}-\d\d-\d\d$/.test(a.on)) throw new Error("not a book");
          const entry = { on: a.on, at: String(a.at || a.on), result: a.result, note: String(a.note || ""), lines: a.lines.map(String) };
          if ((mine[k] || []).some((b) => same(b) === same(entry))) continue;
          mine[k] = [...(mine[k] || []), entry].sort((x, y) => (x.at || x.on).localeCompare(y.at || y.on));
          added += 1;
        }
      }
      if (!writeBook(mine)) { said.textContent = "This browser does not keep data."; return; }
      const next = carryBook();
      next.querySelector("[role=status]").textContent = `${many(added, "answer")} added.`;
      pick.closest("section").replaceWith(next);
    } catch { said.textContent = "That file holds no answers saved from here."; }
  } });
  return el("section", {}, el("h3", {}, "Answers you recorded"),
    el("p", { cls: "note" }, size ? `${many(size, "answer")}, kept in this browser, for this address only. Save them to a file to keep them safe, move them or share them with a colleague.`
      : "None yet. Open a job, write to a firm, and record what it says. The question then closes, and the printed page shows that you asked."),
    el("div", { cls: "actions" },
      size ? el("button", { type: "button", cls: "quiet", onclick: () => save("footing-answers.json", JSON.stringify(readBook(), null, 1), "application/json") }, "Save the answers") : null,
      el("button", { type: "button", cls: "quiet", onclick: () => pick.click() }, "Load answers"), pick, said));
}

function showAbout() {
  document.title = "How it works: Footing";
  const k = stats.kinds;
  const total = stats.lines_judged;
  const part = (n) => `${((100 * n) / total).toFixed(1)}%`;
  const rows = [["right", k.right, "pay a wage the State lists for that trade there, to the cent"], ["clear", k.clear, "show nothing below the law"],
    ["ask", k.ask, "need a question answered"], ["short", k.short, `are below the law as filed, by at least ${money(stats.owed)} in all`],
    ["unknown", k.unknown, "cannot be judged from the public record"]];
  const bar = el("div", { cls: "bar", role: "img", "aria-label": rows.map(([, n, t]) => `${part(n)} ${t}`).join("; ") });
  for (const [cls, n] of rows) { const i = el("i", { cls }); i.style.width = `${Math.max(0.6, (100 * n) / total)}%`; bar.append(i); }
  answer.replaceChildren(
    el("h2", {}, "How it works"),
    el("div", { cls: "prose" },
      el("p", {}, `Contractors on New York public work must file their payroll with the State, under oath, and the State publishes it without workers' names (Labor Law 220-j). Footing has read the ${count(stats.law.pages)}-page wage schedule and compares the two, line by line.`),
      el("h3", {}, `${count(total)} payroll lines since 1 July 2026`), bar,
      el("ul", { cls: "key" }, rows.map(([cls, n, t]) => el("li", {}, el("span", { cls: "bar" }), el("b", {}, count(n)), t))),
      stats.kept_old_rate.lines ? el("p", {}, `${count(stats.kept_old_rate.lines)} of the ${count(k.short)} short lines, from ${many(stats.kept_old_rate.firms, "firm")}, pay exactly what the same firm paid before 1 July. ` +
        "The State raised the wage that day, and the firm did not. Sending every subcontractor the new schedule each July prevents these.") : null,
      el("h3", {}, "What counts as below the law"),
      el("p", {}, "A line is short when everything it pays is less than the least the State allows anyone in that trade in that county for those hours: the lowest listed wage for the first 40, and time and a half of it for the rest. If even the sum is too small, no other class in that trade and no benefit plan makes it lawful. Only a different form could: an apprentice's title, another trade, another place. That is why the first step is to ask."),
      el("p", {}, "A line is a question when it breaks a rule on its face but pays enough in total, or when its own numbers point to an innocent reason."),
      el("h3", {}, "How it avoids accusing the innocent"),
      el("ul", {},
        el("li", {}, "It uses the lowest wage of the whole trade, because the record does not say which class a worker is in. So it misses much, and accuses little."),
        el("li", {}, "It first looks for an innocent reading: an apprentice under the wrong title, the wrong county or trade, benefits left out of the overtime rate, hours in the wrong box, a form that was corrected. More than 40 ordinary hours is always a question, because the form cannot say whether it was two weeks, a holiday or unpaid overtime."),
        el("li", {}, "It says nothing about a line until the State's own record of that project has been read. That record decides which counties count, and whether the contract is for construction or for services such as mowing or cleaning, which have a wage law of their own."),
        el("li", {}, "It uses no entry of the schedule against a firm unless another firm's sworn payroll matches that very entry to the cent."),
        el("li", {}, "If several firms file the same low rate, it assumes that it has misread the schedule, not that they broke the law.")),
      el("h3", {}, "What it cannot see"),
      el("ul", {},
        el("li", {}, "Hours that were never filed, or cash that changed hands. It checks what was sworn, not what happened."),
        el("li", {}, "Who hired whom. Many public jobs have ", out(`${SENATE}/GMU/101`, "separate main contractors"), " for plumbing, heating and electrical work, and each answers only for the firms it hired. A job's total covers them all."),
        el("li", {}, "The latest weeks. Payrolls are due every thirty days, so about half of a week's lines are here after two weeks, and nine in ten after two months. A job shows the last week each firm has filed."),
        el("li", {}, "Whether benefits were paid, unless they are part of the hourly rate. A line can pay the right wage and still lack them. Nor daily overtime within a 40-hour week, or Sunday and holiday rates. Real shortfalls can be larger."),
        el("li", {}, "Contracts for services (Article 9 of the Labor Law). They are not judged."),
        el("li", {}, "Weeks before July 2026, and New York City's own projects, which the City publishes separately.")),
      el("h3", {}, "What happens to what you type"),
      el("p", {}, "What you type and the answers you record are never sent anywhere. The results come in files that each hold several firms or many projects. Whoever hosts this page sees which files your browser reads, and by putting them together could often work out the firm. If that matters to you, run the program on your own computer. A link to the State carries the firm's name there. There is no account, no cookie, no tracking and no code from anyone else."),
      el("h3", {}, "Why the main contractor should look"),
      el("p", {}, "If a subcontractor pays too little, the main contractor that hired it is ", out(`${SENATE}/LAB/223`, "responsible"),
        " for the wages, the interest and the penalty, whether it knew or not. In one case the State's hearing officer ",
        out("https://statistics.labor.ny.gov/legal/adjudication/pdf/public-work/leo-construction-report-recommendation.pdf", "held three main contractors responsible"),
        " for shortfalls of $66.68, $255.08, $533.91 and $1,108.29. The rules let it reduce the penalty for a contractor who, among other things, ",
        out(REVIEW_RULE, "reviewed the certified payrolls"), ". In that case it gave no reduction for that. The officer did cut the penalty asked for from 25% to 5%, and waived about five years of interest."),
      el("p", {}, "Sources: ", out("https://data.ny.gov/d/w2zp-sf2x", "the State's payroll record"), " and ",
        out(stats.law.source, "the State's wage schedule"), " and its page for each project.")));
  document.querySelectorAll(".key .bar").forEach((n, x) => { n.className = ""; const i = el("i", {}); i.style.background = getComputedStyle(bar.children[x]).backgroundColor; n.append(i); });
}

// ---- the search box ----

const box = $("q");
const hits = $("hits");
let found = [];
let at = -1;

async function search() {
  const typed = box.value.trim();
  $("hint").textContent = "";
  if (typed.length < 2) { close(); return; }
  const [firms, projects] = await Promise.all([load("firms.json"), load("projects.json")]);
  if (box.value.trim() !== typed) return; // something newer was typed
  const p = plain(typed) || typed.toLowerCase();
  const score = (s) => (s === p ? 0 : s.startsWith(p) ? 1 : s.includes(` ${p}`) ? 2 : s.includes(p) ? 3 : 9);
  const f = firms.map((r) => [score(plain(r[0])), r]).filter((x) => x[0] < 9).sort((a, b) => a[0] - b[0] || b[1][2] - a[1][2]).slice(0, 7)
    .map(([, r]) => ({ href: to("firm", r[1]), text: name(r[0]), more: many(r[2], "line") }));
  const digits = typed.replace(/\D/g, "");
  const j = projects.filter((r) => (digits.length > 3 && r[0].startsWith(digits.slice(0, 10))) || (p.length > 4 && plain(r[1]).includes(p)))
    .sort((a, b) => b[3] - a[3]).slice(0, digits.length > 3 ? 7 : 4)
    .map((r) => ({ href: to("project", r[0]), text: HIDE ? name(r[0], "Project") : `${r[0]} ${r[1]}`, more: many(r[2], "firm") }));
  found = digits.length > 3 ? [...j, ...f] : [...f, ...j];
  at = -1;
  hits.replaceChildren(...found.map((h, n) => el("li", { role: "option", id: `hit${n}`, "aria-selected": "false",
    onmousedown: (e) => { e.preventDefault(); choose(n); } }, el("span", {}, h.text), el("span", {}, h.more))));
  hits.hidden = !found.length;
  box.setAttribute("aria-expanded", String(!!found.length));
  box.removeAttribute("aria-activedescendant");
  if (!found.length) $("hint").textContent = "No filing found under that name or number since 1 July 2026. Try part of the name.";
}

function close() {
  hits.hidden = true;
  box.setAttribute("aria-expanded", "false");
  box.removeAttribute("aria-activedescendant");
}

function choose(n) {
  close();
  box.blur();
  if (location.hash === found[n].href) route();
  else location.hash = found[n].href;
}

function mark(n) {
  at = n;
  [...hits.children].forEach((li, x) => li.setAttribute("aria-selected", String(x === n)));
  if (n >= 0) box.setAttribute("aria-activedescendant", `hit${n}`);
}

box.addEventListener("input", search);
box.addEventListener("blur", close);
box.addEventListener("keydown", (e) => {
  if (e.key === "Escape") close();
  if (hits.hidden || !found.length) return;
  if (e.key === "ArrowDown") { e.preventDefault(); mark((at + 1) % found.length); }
  if (e.key === "ArrowUp") { e.preventDefault(); mark((at + found.length - 1) % found.length); }
});
$("search").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!hits.hidden && at >= 0) { choose(at); return; } // the match the person has marked
  await search();
  if (found.length) choose(0);
});

// ---- start ----

let stats;

async function route() {
  const [, page, given] = location.hash.split("/");
  const id = from(given);
  const mine = ++turn;
  const inside = page && page !== "";
  for (const part of [$("ask").querySelector("h1"), $("ask").querySelector(".lead"), $("example")]) part.hidden = Boolean(inside);
  document.title = "Footing: check the payroll you answer for";
  try {
    if (page === "project") await showProject(id);
    else if (page === "firm") await showFirm(id);
    else if (page === "list") await showList();
    else if (page === "about") showAbout();
    else { answer.replaceChildren(); return; }
    if (mine !== turn) return;
    answer.focus({ preventScroll: true });
    scrollTo(0, 0);
  } catch (problem) {
    if (mine !== turn) return;
    answer.replaceChildren(el("p", { cls: "note" }, problem.message === "missing"
      ? "Nothing has been filed there in the weeks checked. Look for another name or number above."
      : "The answers could not be loaded. Check that the page is still being served, then try again."));
  }
}

// A printed record must be whole: nothing folded away, nothing left behind a button.
addEventListener("beforeprint", () => {
  document.querySelectorAll(".more button").forEach((b) => b.click());
  document.querySelectorAll("#answer details").forEach((d) => { d.open = true; });
});

$("masked").hidden = !HIDE;
document.querySelector(".skip").addEventListener("click", (e) => { e.preventDefault(); answer.focus(); });
try {
  stats = await load("stats.json");
  $("dated").textContent = `The State's record of ${day(stats.published)}, against its wage schedule of ${stats.law.published}. ` +
    `${count(stats.lines_judged)} payroll lines from ${count(stats.firms)} firms, weeks since 1 July 2026.`;
  addEventListener("hashchange", route);
  await route();
} catch {
  $("hint").textContent = "The answers are not here yet. Run  python -m footing build  and reload this page.";
}
