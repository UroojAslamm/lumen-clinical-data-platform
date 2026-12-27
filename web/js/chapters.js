/* Fills the chapters that tell what the pipeline did. Every number comes from the report. */

import { byId, element } from "./dom.js";
import { formatNumber, plainLabel, refusalReason, ruleName } from "./words.js";

const FILE_NAMES = {
  patients: "Patients",
  conditions: "Conditions",
  medications: "Medications",
  observations: "Lab results",
};
const ACTIONS = ["removed", "rejected", "repaired", "flagged"];
const SVG = "http://www.w3.org/2000/svg";

const fileName = (file) => FILE_NAMES[file] ?? file;
const sum = (values) => values.reduce((total, value) => total + value, 0);

export function fillChapters(report, options) {
  fillStreams(report.files);
  fillVerdicts(report.rules);
  fillLedger(report.rules);
  fillBalance(report.files);
  fillChecks(report.checks);
  fillNarrowing(report, options);
  fillStability(report);
}

/** Patients that were kept. Every step of the official question is a share of them. */
export const patientsKept = (report) =>
  report.files.find(({ file }) => file === "patients").kept;

/** The share of all rows that the valve took out, for the scene. */
export const shareTakenOut = ({ files }) =>
  sum(files.map(({ rejected, removed }) => rejected + removed)) / sum(files.map(({ read }) => read));

function fillStreams(files) {
  byId("streams").replaceChildren(...files.map(({ file, read }) =>
    element("li", { "data-file": file },
      element("span", { class: "figure" }, formatNumber(read)),
      element("span", { class: "label" }, `${fileName(file)}, rows read`))));
}

function fillVerdicts(rules) {
  byId("verdicts").replaceChildren(...ACTIONS.map((action) => {
    const rows = sum(rules.filter((rule) => rule.action === action).map((rule) => rule.rows));
    return element("div", { "data-action": action },
      element("dt", {}, action),
      element("dd", { class: "figure" }, formatNumber(rows)));
  }));
}

function fillLedger(rules) {
  const bySize = rules.filter(({ rows }) => rows > 0).sort((a, b) => b.rows - a.rows);
  byId("ledger").replaceChildren(...bySize.map(({ rule, reason, file, action, rows }) => {
    const row = element("tr", {},
      element("th", { scope: "row" },
        ruleName(rule), element("span", { class: "reason" }, reason)),
      element("td", {}, fileName(file)),
      element("td", { "data-action": action }, action),
      element("td", { class: "number" }, formatNumber(rows)));
    row.style.setProperty("--share", rows / bySize[0].rows);
    return row;
  }));

  const quiet = rules.filter(({ rows }) => rows === 0);
  const fold = byId("quiet-rules");
  fold.querySelector("summary").textContent = `${quiet.length} more rules found nothing`;
  fold.querySelector("ul").replaceChildren(...quiet.map(({ rule, reason }) =>
    element("li", {}, element("strong", {}, ruleName(rule)), ` ${reason}`)));
}

function fillBalance(files) {
  byId("balance").replaceChildren(...files.map(({ file, read, kept, rejected, removed }) => {
    const balances = read === kept + rejected + removed;
    const term = (value, label) =>
      element("span", { class: "term" }, element("b", {}, formatNumber(value)), ` ${label} `);
    return element("li", {},
      element("span", { class: "label" }, fileName(file)),
      element("span", { class: "equation" },
        term(read, "read"), "= ", term(kept, "kept"), "+ ",
        term(rejected, "rejected"), "+ ", term(removed, "removed")),
      element("span", { class: balances ? "good" : "bad" },
        balances ? "Balances" : "Does not balance"));
  }));
}

/* The pipeline stops when a check fails, so a report only ever lists checks that passed. */
function fillChecks(checks) {
  byId("checks").replaceChildren(...checks.map(({ name, detail }) =>
    element("li", {},
      element("strong", {}, name),
      element("span", { class: "good" }, "Passed"),
      element("p", {}, detail))));
}

function fillNarrowing(report, options) {
  const kept = patientsKept(report);
  const steps = [
    { label: "All patients", status: "answered", count: kept },
    ...report.waterfall.map((step) => ({ ...step, label: plainLabel(step.label, options) })),
  ];
  const list = element("ol", {}, ...steps.map((step) => element("li", {},
    element("span", { class: "label" }, step.label),
    step.status === "answered"
      ? element("span", { class: "figure" }, formatNumber(step.count))
      : hiddenNote(step))));
  byId("narrowing").replaceChildren(
    vessel(steps.map((step) => (step.status === "answered" ? step.count / kept : null))), list);
}

function hiddenNote({ message }) {
  return element("span", { class: "hidden-note" },
    element("strong", {}, "Hidden"), ` ${refusalReason(message)}`);
}

/** Draw a vessel that is as wide as the share at each step. A hidden step (null) leaves a gap. */
function vessel(shares) {
  const drawing = document.createElementNS(SVG, "svg");
  drawing.setAttribute("viewBox", `0 0 100 ${shares.length}`);
  drawing.setAttribute("preserveAspectRatio", "none");
  drawing.setAttribute("aria-hidden", "true");
  drawing.append(glassGradient());
  for (const run of visibleRuns(shares)) {
    const path = document.createElementNS(SVG, "path");
    path.setAttribute("fill", "url(#glass)");
    path.setAttribute("d", outline(run));
    drawing.append(path);
  }
  return drawing;
}

/** Dark at the walls and bright in the middle, like a glass tube. The colours are in the CSS. */
function glassGradient() {
  const gradient = document.createElementNS(SVG, "linearGradient");
  gradient.id = "glass";
  for (const [offset, name] of [[0, "wall"], [0.18, "body"], [0.4, "light"], [0.8, "body"], [1, "wall"]]) {
    const stop = document.createElementNS(SVG, "stop");
    stop.setAttribute("offset", offset);
    stop.setAttribute("class", name);
    gradient.append(stop);
  }
  return gradient;
}

function visibleRuns(shares) {
  const runs = [[]];
  shares.forEach((share, step) => {
    if (share === null) runs.push([]);
    else runs.at(-1).push({ share, step });
  });
  return runs.filter((run) => run.length > 0);
}

/** Down the right wall and back up the left one, with a straight piece at each step. */
function outline(run) {
  const wall = (side) => run.flatMap(({ share, step }) => {
    const x = 50 + side * 50 * share;
    return [[x, step + 0.08], [x, step + 0.36]];
  });
  const curve = (points) => points.map(([x, y], index) => {
    if (index === 0) return `${x} ${y}`;
    const [fromX, fromY] = points[index - 1];
    const middle = (fromY + y) / 2;
    return `C${fromX} ${middle} ${x} ${middle} ${x} ${y}`;
  }).join(" ");
  return `M${curve(wall(1))} L${curve(wall(-1).reverse())} Z`;
}

function fillStability({ stability, answer }) {
  byId("stability").replaceChildren(...stability.map((variant) => {
    const label = element("span", { class: "label" }, variant.label);
    if (variant.status !== "answered") return element("li", {}, label, hiddenNote(variant));
    const same = variant.count === answer.count;
    return element("li", {}, label,
      element("span", {},
        element("span", { class: "figure" }, formatNumber(variant.count)),
        element("span", { class: same ? "good" : "changed" }, same ? "Same answer" : "Different answer")));
  }));
}
