/* The only module that fetches data.

Live mode talks to the local API. Static mode (<html data-mode="static">) reads recorded files:

  demo/report.json   the same content as /api/report
  demo/options.json  the same content as /api/options
  demo/attacks.json  [{ name, title, description, result: { input, outcome, rule, reason } }]
  demo/answers.json  [{ query, result }], where query is a body for /api/count and result its answer

A question that was not recorded gives { status: "unrecorded" }. That is not a refusal.
*/

const isStatic = document.documentElement.dataset.mode === "static";

const FAILURES = {
  offline: isStatic
    ? "The recorded files could not be loaded. Check your connection, then try again."
    : "The server does not answer. Start it with “python run.py serve”, then try again.",
  invalid: "The question is not valid. Check the numbers.",
  server: "The server could not answer.",
};

export class ClientError extends Error {
  constructor(kind, detail) {
    super(detail || FAILURES[kind]);
    this.kind = kind;
  }
}

async function fetchJson(url, body) {
  const request = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  let response;
  try {
    response = await fetch(url, request);
  } catch {
    throw new ClientError("offline");
  }
  const content = await response.json().catch(() => ({}));
  if (response.status === 422) throw new ClientError("invalid", content.message);
  if (!response.ok) throw new ClientError("server", content.detail);
  return content;
}

/* Two bodies that mean the same question get the same key, whatever the order of their fields. */
function questionKey({ diagnosis, drug, min_age_at_drug_start: age, lab }) {
  return JSON.stringify([
    diagnosis?.code, drug?.ingredient, drug && (drug.form ?? "any"), age,
    lab?.code, lab?.op, lab && Number(lab.value), lab && (lab.when ?? "any"),
  ]);
}

const live = {
  mode: "live",
  report: () => fetchJson("api/report"),
  options: () => fetchJson("api/options"),
  count: (query) => fetchJson("api/count", query),
  attacks: () => fetchJson("api/attacks"),
  runAttack: (name) => fetchJson(`api/attacks/${encodeURIComponent(name)}`, {}),
};

const recorded = {
  mode: "static",
  report: () => fetchJson("demo/report.json"),
  options: () => fetchJson("demo/options.json"),
  async count(query) {
    const answers = await fetchJson("demo/answers.json");
    const match = answers.find((answer) => questionKey(answer.query) === questionKey(query));
    return match ? match.result : { status: "unrecorded" };
  },
  attacks: () => fetchJson("demo/attacks.json"),
  async runAttack(name) {
    const attacks = await fetchJson("demo/attacks.json");
    return attacks.find((attack) => attack.name === name).result;
  },
};

export const client = isStatic ? recorded : live;
