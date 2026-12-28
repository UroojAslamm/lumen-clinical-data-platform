"""Record the static demo for GitHub Pages: python tools/make_demo.py [data folder]

The demo never holds a patient row. It is recorded on a test folder made from the given files: all
rows of 1,500 patients, with new random IDs and no identity, and some rows repeated. The real
pipeline, guard and attacks run on it. Only the report, the guarded answers and the attack results
are written to docs/app/demo.
"""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DATA = ROOT / "data" / "coherent-clinical-data-csv"
APP = ROOT / "docs" / "app"
PATIENTS = 1500
SEED = 2026
REPEATED_ROWS = 0.002
LIVE_APP = "https://lumen.uroojaslam.me/"
SHARED_PAGES = ("video.html", "proposal.pdf")  # in docs/, one folder above the demo

HYPERTENSION = {
    "diagnosis": {"code": "59621000"},
    "drug": {"ingredient": "lisinopril", "form": "any"},
    "min_age_at_drug_start": 18,
    "lab": {"code": "8480-6", "op": ">", "value": 140, "when": "after_first_drug"},
}


def questions(official: dict) -> list[dict]:
    """The example questions first, then the official question with one part changed or left out."""

    def lab(**changes) -> dict:
        return {**official, "lab": {**official["lab"], **changes}}

    def without(*parts: str) -> dict:
        return {name: part for name, part in official.items() if name not in parts}

    asked = [official, HYPERTENSION, lab(value=6.5), lab(op=">=")]
    asked += [lab(value=limit) for limit in (5, 5.5, 6, 6.2, 6.4, 7, 8)]
    asked += [lab(when=when) for when in ("any", "same_day_or_after_first_drug")]
    asked += [{**official, "min_age_at_drug_start": age} for age in (0, 30, 40, 50, 60, 65, 70)]
    asked += [without("lab"), without("diagnosis"), without("diagnosis", "lab")]
    asked += [{"diagnosis": official["diagnosis"]}, {"diagnosis": HYPERTENSION["diagnosis"]}]
    asked += [{"drug": HYPERTENSION["drug"], "min_age_at_drug_start": 18}]
    return asked


def record(data: Path, workspace: Path) -> dict[str, object]:
    """Run everything on the test folder and return the content of each demo file."""
    os.environ["LUMEN_KEY_FILE"] = str(workspace / "secret.key")  # read on import
    from fastapi.testclient import TestClient

    from api.app import create_app
    from pipeline.answers import RESEARCH_QUESTION
    from pipeline.build import build
    from redteam.sample import rewrite, sample

    sample(data, workspace / "sample", PATIENTS, SEED)
    rewrite(workspace / "sample", workspace / "test", duplicate=REPEATED_ROWS)
    out = workspace / "out"
    build(workspace / "test", out)

    app = create_app(out / "release", out / "private")
    with TestClient(app, base_url="http://localhost") as client:

        def answer(query: dict) -> dict:
            response = client.post("/api/count", json=query)
            response.raise_for_status()
            return {"query": query, "result": response.json()}

        official = yaml.safe_load(RESEARCH_QUESTION.read_text(encoding="utf-8"))
        del official["title"]
        attacks = client.get("/api/attacks").json()
        for attack in attacks:
            attack["result"] = client.post(f"/api/attacks/{attack['name']}", json={}).json()
        return {
            "report": client.get("/api/report").json(),
            "options": client.get("/api/options").json(),
            "answers": [answer(query) for query in questions(official)],
            "attacks": attacks,
        }


def copy_app() -> None:
    """The demo is the same web app. Only the mode and the links to other pages differ."""
    if APP.exists():
        shutil.rmtree(APP)
    shutil.copytree(ROOT / "web", APP, ignore=shutil.ignore_patterns("dev.*", "demo"))
    page = APP / "index.html"
    text = page.read_text(encoding="utf-8")
    page.write_text(static_page(text), encoding="utf-8", newline="\n")
    (APP.parent / "index.html").write_text(front_page(text), encoding="utf-8", newline="\n")


def front_page(text: str) -> str:
    """The public address shows the app itself. A redirect would cost the visitor a second."""
    charset = '<meta charset="utf-8">'
    return static_page(text).replace(charset, f'{charset}\n  <base href="app/">', 1)


def static_page(text: str) -> str:
    text = text.replace('data-mode="live"', 'data-mode="static"', 1)
    for name in SHARED_PAGES:
        text = text.replace(f'href="./{name}"', f'href="../{name}"')
    return text.replace('class="live" href="#question"', f'class="live" href="{LIVE_APP}"')


def main() -> None:
    data = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA
    with tempfile.TemporaryDirectory(prefix="lumen-") as folder:
        content = record(data.resolve(), Path(folder))
    copy_app()
    (APP / "demo").mkdir()
    for name, value in content.items():
        path = APP / "demo" / f"{name}.json"
        path.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8", newline="\n")
    refused = sum(entry["result"]["status"] == "refused" for entry in content["answers"])
    print(f"Recorded {len(content['answers'])} questions, {refused} of them refused.")


if __name__ == "__main__":
    main()
