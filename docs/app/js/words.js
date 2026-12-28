/* Plain words for the names and codes that the API uses. */

export const DIABETES = "44054006";
export const HBA1C = "4548-4";

const NAMES = {
  [DIABETES]: "type 2 diabetes",
  [HBA1C]: "HbA1c",
};

const RULES = {
  after_death: "Dated after death",
  bad_date: "Not a real date",
  bad_death_date: "Impossible death date",
  bad_stop_date: "Stop date is not real",
  before_birth: "Dated before birth",
  blank_value: "Blank result",
  conflicting_patient: "Same patient ID twice",
  exact_duplicate: "Exact copy of a row",
  future_date: "Dated in the future",
  future_stop: "Stops in the future",
  impossible_value: "Impossible value",
  malformed_row: "Wrong number of fields",
  missing_required: "Required field is blank",
  no_generic_name: "Brand name only",
  not_a_number: "Number expected, text found",
  patient_rejected: "Patient was rejected",
  same_key_different_value: "Same moment, different content",
  signal_payload: "Image or waveform",
  stop_before_start: "Stops before it starts",
  unit_converted: "Converted to the standard unit",
  unit_mislabelled: "Wrong unit label",
  unit_not_in_table: "Test without a known unit",
  unit_spelling: "Unit spelled differently",
  unknown_patient: "Unknown patient",
  unknown_unit: "Unknown unit",
  unusual_value: "Unusual value",
  withheld_result: "Withheld for privacy",
  small_count: "Too few people",
  small_remainder: "Almost everyone",
  differencing: "Too close to an earlier answer",
  extra_forbidden: "Unknown field in the query",
  string_pattern_mismatch: "Not a valid code",
};

/* The query checker answers in technical English, so the page says the same in plain words. */
const QUERY_PROBLEMS = {
  extra_forbidden: "The question has no place for this field, so it is refused before any data is read.",
  string_pattern_mismatch: "A code may hold only letters, digits and hyphens.",
};

/* Units that belong to a test beyond doubt. Any other test is shown without one. */
const UNITS = { [HBA1C]: "%" };

const OPERATORS = { ">=": "at or above", "<=": "at or below", ">": "above", "<": "below" };

const REFUSALS = {
  small_count: "A small group is almost a name, so the count stays here.",
  small_remainder: "The few people who are left out would stand out, so the count stays here.",
  differencing: "The guard remembers every group it has counted, and this group differs from an earlier one by so few people that comparing the two answers could point to them.",
  guard_unavailable: "Without its memory the guard cannot check a question, so it answers none.",
};

const TIMES = {
  after_first_drug: "on a later day",
  same_day_or_after_first_drug: "on the same day or later",
  any: "at any time",
};

/** The filters of a question in the order in which they are applied, each one as a few plain words. */
export function filterNames({ diagnosis, drug, min_age_at_drug_start: age, lab }, names) {
  const filters = [];
  if (diagnosis) filters.push(`with ${names.diagnosis}`);
  if (drug) filters.push(`started ${names.drug}`);
  if (drug) filters.push(`${age} or over at that time`);
  if (lab) filters.push(`${names.lab} ${OPERATORS[lab.op]} ${lab.value}${UNITS[lab.code] ?? ""}${drug ? `, ${TIMES[lab.when]}` : ""}`);
  return filters;
}

/** What a count stands for, as one sentence. */
export function meaningOf({ diagnosis, drug, min_age_at_drug_start: age, lab }, names) {
  const who = diagnosis ? `patients with ${names.diagnosis}` : "patients";
  const parts = [];
  if (drug) parts.push(`${diagnosis ? "who " : ""}were ${age} or over when they started ${names.drug}`);
  if (lab) {
    const limit = `${lab.value}${UNITS[lab.code] ?? ""}`;
    const test = `had ${names.article} ${names.lab} ${OPERATORS[lab.op]} ${limit}`;
    parts.push(`${diagnosis && !drug ? "who " : ""}${test}${drug ? ` ${TIMES[lab.when]}` : ""}`);
  }
  const start = !diagnosis && parts.length > 0 ? `${who} who` : who;
  return [start, parts.join(", and ")].filter(Boolean).join(" ");
}

const numbers = new Intl.NumberFormat("en-US");

export const formatNumber = (value) => numbers.format(value);

/** "bad_rule_name" becomes "Bad rule name" when no better words are known. */
export function ruleName(rule) {
  const words = rule.replaceAll("_", " ");
  return RULES[rule] ?? words.charAt(0).toUpperCase() + words.slice(1);
}

export const refusalDetail = (rule) => REFUSALS[rule] ?? "";

/** "Refused: fewer than ten..." becomes "Fewer than ten...", because the page already says who refused. */
export function refusalReason(message) {
  const reason = message.replace(/^Refused:\s*/, "");
  return reason.charAt(0).toUpperCase() + reason.slice(1);
}

/** The reason of an attack result. */
export const attackReason = ({ rule, reason }) => QUERY_PROBLEMS[rule] ?? refusalReason(reason);

/** The name of a diagnosis or lab test, without the type that the source adds in brackets. */
export const optionName = ({ code, name }) =>
  NAMES[code] ?? name.replace(/ \((disorder|finding|situation)\)$/, "");

/** Replace the codes and signs in a label such as "Lab 4548-4 > 5.7 after drug start". */
export function plainLabel(label, options) {
  const known = [...options.diagnoses, ...options.labs];
  return label
    .replace(/^(?:Diagnosis|Lab) (\S+)/, (all, code) => {
      const option = known.find((candidate) => candidate.code === code);
      return option ? optionName(option) : all;
    })
    .replace(/ ([<>]=?) /, (_, sign) => ` ${OPERATORS[sign]} `)
    .replace(/^./, (first) => first.toUpperCase());
}
