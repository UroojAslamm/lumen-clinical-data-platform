/* The research question as one sentence with controls, and its answer. */

import { byId, element } from "./dom.js";
import { cancelFilters, drawIce, playFilters } from "./sequence.js";
import { DIABETES, HBA1C, filterNames, formatNumber, meaningOf, optionName, refusalReason } from "./words.js";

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

/* The time condition as a picture under the sentence. */
const TIMELINE = {
  after_first_drug: {
    when: "on a later day",
    why: "Why it matters: a test from before the start, or from the first day, says nothing about the time after it.",
  },
  same_day_or_after_first_drug: {
    when: "on the same day or later",
    why: "A test from the first day itself counts too, although the drug has had no time to work.",
  },
  any: {
    when: "at any time",
    why: "Tests from before the first prescription count too, so the result may not come from the time after it.",
  },
};
const FROST_MS = 1500; // the disc freezes first, then the whole screen

const form = byId("question");
const fields = Object.fromEntries(
  ["diagnosis", "drug", "age", "lab", "operator", "limit", "timing"].map((id) => [id, byId(id)]));

let latestRequest = 0; // an answer to an older question is ignored
let waiting = false;
let played = false;
let show = null; // what startQuestion was given: how to show an answer

/**
 * `onRefused` is called with the refusal, so that the page can freeze, and `onAsked` when a question is sent.
 * `counts` holds the known number after each step of the official question, or null. `cohorts` are its rings.
 * `animated` says whether the way to the answer is shown.
 */
export function startQuestion({ client, options, officialAnswer, counts, cohorts, setCohorts, animated, onRefused, onAsked }) {
  show = { counts, cohorts, setCohorts, animated };
  drawIce();
  fillSelect(fields.diagnosis, "any diagnosis or none", options.diagnoses.map((option) => [option.code, optionName(option)]));
  fillSelect(fields.drug, "any drug or none", options.drugs.map(({ name }) => [name, name]));
  fillSelect(fields.lab, "any lab result or none", options.labs.map((option) => [option.code, optionName(option)]));

  const ask = () => submit(client, onRefused, onAsked);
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
  showResult(officialAnswer, OFFICIAL);
  playOnFirstVisit(officialAnswer);
}

/** Whoever scrolls to the answer without asking sees once how the group got smaller. */
function playOnFirstVisit(officialAnswer) {
  const watcher = new IntersectionObserver(async ([entry]) => {
    if (!entry.isIntersecting) return;
    watcher.disconnect();
    if (played || !show.animated() || byId("answer").dataset.state !== "answered") return;
    const request = ++latestRequest;
    showAnswer("waiting", "", "");
    await playWay(OFFICIAL);
    if (request === latestRequest) showResult(officialAnswer, OFFICIAL);
  }, { threshold: 0.8 });
  watcher.observe(byId("answer"));
}

const isOfficial = (query) => JSON.stringify(query) === JSON.stringify(OFFICIAL);

/** The names in the sentence. They always belong to the query, because every change starts a new question. */
function chosenNames() {
  const text = (select) => select.selectedOptions[0].text;
  return { diagnosis: text(fields.diagnosis), drug: text(fields.drug), lab: text(fields.lab), article: byId("article").textContent };
}

/** Only the official question has published steps. Any other one shows its filters without a number. */
function playWay(query) {
  played = true;
  byId("answer-beat").dataset.official = isOfficial(query);
  const filters = filterNames(query, chosenNames());
  const { counts, setCohorts } = show;
  const known = isOfficial(query) && counts?.length === filters.length + 1 && !counts.includes(null);
  return playFilters({ filters, counts: known ? counts : null, setCohorts });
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
  const timing = fields.timing.value || "after_first_drug";
  byId("timeline").dataset.timing = timing;
  byId("timeline-drug").textContent = `First ${fields.drug.selectedOptions[0].text}`;
  byId("timeline-lab").textContent = `${labName} measured`;
  byId("timeline-when").textContent = TIMELINE[timing].when;
  byId("timeline-why").textContent = TIMELINE[timing].why;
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

async function submit(client, onRefused, onAsked) {
  if (waiting) return;
  const { query, problem, field } = readQuery();
  byId("problem").textContent = problem ?? "";
  if (problem) {
    field.focus();
    return;
  }

  const request = ++latestRequest;
  setWaiting(true);
  showAnswer("waiting", "", "");
  try {
    const answer = client.count(query);
    const way = show.animated() ? playWay(query) : Promise.resolve();
    onAsked();
    const result = await answer;
    if (result.status !== "unrecorded") await way;
    if (request !== latestRequest) return;
    cancelFilters();
    showResult(result, query);
    if (result.status === "refused") {
      if (show.animated()) await new Promise((next) => setTimeout(next, FROST_MS));
      if (request === latestRequest) onRefused(result);
    }
  } catch (error) {
    if (request !== latestRequest) return;
    cancelFilters();
    showAnswer("failed", "", error.message);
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
function showResult(result, query) {
  byId("answer-beat").dataset.official = isOfficial(query);
  if (isOfficial(query)) show.setCohorts(show.cohorts);
  else if (result.status === "refused") show.setCohorts([{ share: 1 }, { share: null }]);
  if (result.status === "answered") {
    showAnswer("answered", formatNumber(result.count), meaningOf(query, chosenNames()));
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
  cancelFilters();
  byId("problem").textContent = "";
  showAnswer("changed", "", "The question has changed. Ask the data to see its answer.");
}
