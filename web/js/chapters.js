/* Fills the chapters that tell what the pipeline did. Every number comes from the report. */

import { byId, element } from "./dom.js";
import { formatNumber, plainLabel, refusalReason, ruleName } from "./words.js";

const FILE_NAMES = {
  patients: "Patients",
  conditions: "Conditions",
  medications: "Medications",
  observations: "Lab results",
};
const STREAMS = {
  patients: "patients",
  conditions: "conditions",
  medications: "prescriptions",
  observations: "lab results",
};
const ACTIONS = ["removed", "rejected", "repaired", "flagged"];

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
      element("span", { class: "label" }, STREAMS[file] ?? file))));
}

function fillVerdicts(rules) {
  const totals = ACTIONS.map((action) => ({
    action, rows: sum(rules.filter((rule) => rule.action === action).map((rule) => rule.rows)),
  }));
  byId("verdicts").replaceChildren(...totals.filter(({ rows }) => rows > 0).map(({ action, rows }) =>
    element("div", { "data-action": action },
      element("dt", {}, action),
      element("dd", { class: "figure" }, formatNumber(rows)))));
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
  const steps = [
    { label: "All patients", status: "answered", count: patientsKept(report) },
    ...report.waterfall.map((step) => ({ ...step, label: plainLabel(step.label, options) })),
  ];
  byId("narrowing").replaceChildren(...steps.map((step) => element("li", {},
    element("span", { class: "figure" }, step.status === "answered" ? formatNumber(step.count) : "Hidden"),
    element("span", { class: "label" }, step.label))));
}

function hiddenNote({ message }) {
  return element("span", { class: "hidden-note" },
    element("strong", {}, "Hidden"), ` ${refusalReason(message)}`);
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
