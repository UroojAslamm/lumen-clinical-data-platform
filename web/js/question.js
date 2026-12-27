/* The research question as one sentence with controls, and its answer. */

import { byId, element } from "./dom.js";
import { DIABETES, HBA1C, formatNumber, optionName, refusalReason } from "./words.js";

const ANY = "";
const MAX_AGE = 90;

const OFFICIAL = {
  diagnosis: { code: DIABETES },
  drug: { ingredient: "metformin", form: "any" },
  min_age_at_drug_start: 18,
  lab: { code: HBA1C, op: ">", value: 5.7, when: "after_first_drug" },
};

/** Fewer than ten patients match, so the guard refuses this whatever was asked before. */
export const TOO_FEW = { ...OFFICIAL, lab: { ...OFFICIAL.lab, value: 6.5 } };

const EXAMPLES = [
  { label: "The official question", query: OFFICIAL },
  {
    label: "High blood pressure instead",
    query: {
      diagnosis: { code: "59621000" },
      drug: { ingredient: "lisinopril", form: "any" },
      min_age_at_drug_start: 18,
      lab: { code: "8480-6", op: ">", value: 140, when: "after_first_drug" },
    },
  },
  { label: "Too few people", query: TOO_FEW },
];

const form = byId("question");
const fields = Object.fromEntries(
  ["diagnosis", "drug", "age", "lab", "operator", "limit", "timing"].map((id) => [id, byId(id)]));

let latestRequest = 0; // an answer to an older question is ignored
let waiting = false;

/** `onRefused` is called with the refusal, so that the page can freeze, and `onAnswered` after a count. */
export function startQuestion({ client, options, officialAnswer, onRefused, onAnswered }) {
  fillSelect(fields.diagnosis, "any diagnosis or none", options.diagnoses.map((option) => [option.code, optionName(option)]));
  fillSelect(fields.drug, "any drug or none", options.drugs.map(({ name }) => [name, name]));
  fillSelect(fields.lab, "any lab result or none", options.labs.map((option) => [option.code, optionName(option)]));

  const ask = () => submit(client, onRefused, onAnswered);
  const possible = EXAMPLES.filter(({ query }) => isOffered(query));
  byId("examples").replaceChildren(...possible.map(({ label, query }) => {
    const button = element("button", { type: "button", class: "quiet" }, label);
    button.addEventListener("click", () => {
      if (waiting) return;
      showQuery(query);
      ask();
    });
    return button;
  }));

  form.onsubmit = (event) => {
    event.preventDefault();
    ask();
  };
  form.oninput = (event) => {
    if (event.target === fields.lab) fields.limit.value = "";
    fitSentence();
    forgetAnswer();
  };

  if (isOffered(OFFICIAL)) showQuery(OFFICIAL);
  else fitSentence();
  showResult(officialAnswer, "match the research question", true);
}

/** Another data folder can lack a diagnosis, drug or lab test, or have too few patients with it. */
function isOffered({ diagnosis, drug, lab }) {
  const has = (select, value) => [...select.options].some((option) => option.value === value);
  return has(fields.diagnosis, diagnosis.code) && has(fields.drug, drug.ingredient)
    && has(fields.lab, lab.code);
}

function fillSelect(select, anyLabel, choices) {
  choices.sort(([, a], [, b]) => a.localeCompare(b, "en", { sensitivity: "base" }));
  select.replaceChildren(
    new Option(anyLabel, ANY), ...choices.map(([value, label]) => new Option(label, value)));
}

function showQuery({ diagnosis, drug, min_age_at_drug_start: age, lab }) {
  fields.diagnosis.value = diagnosis.code;
  fields.drug.value = drug.ingredient;
  fields.age.value = age;
  fields.lab.value = lab.code;
  fields.operator.value = lab.op;
  fields.limit.value = lab.value;
  fields.timing.value = lab.when;
  fitSentence();
}

/** Show only the parts of the sentence that the chosen drug and lab test need. */
function fitSentence() {
  const present = {
    drug: fields.drug.value !== ANY,
    "no-drug": fields.drug.value === ANY,
    lab: fields.lab.value !== ANY,
  };
  for (const part of form.querySelectorAll("[data-when]")) {
    part.hidden = !part.dataset.when.split(" ").every((condition) => present[condition]);
  }
  const labName = fields.lab.selectedOptions[0].text;
  byId("article").textContent = /^([aeiou]|HbA1c|MCH|MCV|NT-|RBC|FEV)/i.test(labName) ? "an" : "a";
}

/** Return { query } or { problem }. The API accepts numbers only, not text that looks like one. */
function readQuery() {
  const query = {};
  if (fields.diagnosis.value !== ANY) query.diagnosis = { code: fields.diagnosis.value };
  if (fields.drug.value !== ANY) {
    query.drug = { ingredient: fields.drug.value, form: "any" };
    const age = fields.age.valueAsNumber;
    if (!Number.isInteger(age) || age < 0 || age > MAX_AGE) {
      return { problem: `Type an age from 0 to ${MAX_AGE}.`, field: fields.age };
    }
    query.min_age_at_drug_start = age;
  }
  if (fields.lab.value !== ANY) {
    const value = fields.limit.valueAsNumber;
    if (Number.isNaN(value)) {
      return { problem: "Type a limit for this test, in its standard unit.", field: fields.limit };
    }
    query.lab = {
      code: fields.lab.value,
      op: fields.operator.value,
      value,
      when: query.drug ? fields.timing.value : "any",
    };
  }
  if (Object.keys(query).length === 0) {
    return { problem: "Choose at least a diagnosis, a drug or a lab test.", field: fields.diagnosis };
  }
  return { query };
}

async function submit(client, onRefused, onAnswered) {
  if (waiting) return;
  const { query, problem, field } = readQuery();
  byId("problem").textContent = problem ?? "";
  if (problem) {
    field.focus();
    return;
  }

  const request = ++latestRequest;
  setWaiting(true);
  showAnswer("waiting", "", "Counting, then asking the guard");
  try {
    const result = await client.count(query);
    if (request !== latestRequest) return;
    showResult(result, "match your question", JSON.stringify(query) === JSON.stringify(OFFICIAL));
    if (result.status === "refused") onRefused(result);
    else onAnswered();
  } catch (error) {
    if (request === latestRequest) showAnswer("failed", "", error.message);
  } finally {
    setWaiting(false);
  }
}

/* aria-disabled instead of disabled, so the button keeps the keyboard focus. */
function setWaiting(value) {
  waiting = value;
  byId("ask").setAttribute("aria-disabled", String(value));
}

/** The steps under the answer belong to the official question, so they are hidden for any other one. */
function showResult(result, meaning, isOfficial) {
  byId("answer-beat").dataset.official = isOfficial;
  if (result.status === "answered") {
    showAnswer("answered", formatNumber(result.count), `patients ${meaning}`);
  } else if (result.status === "refused") {
    showAnswer("refused", "", `No number was sent. ${refusalReason(result.message)}`);
  } else {
    showAnswer("unrecorded", "", "This demo has no recorded answer for that question. Try an example.");
  }
}

function showAnswer(state, count, caption) {
  byId("answer").dataset.state = state;
  byId("count").textContent = count;
  byId("caption").textContent = caption;
}

/** The number on the page must always belong to the question on the page. */
function forgetAnswer() {
  latestRequest += 1;
  byId("problem").textContent = "";
  showAnswer("changed", "", "The question has changed. Ask the data to see its answer.");
}
