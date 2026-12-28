"""Checks of the public pages in docs/: same app as web/, recorded answers only, nothing private."""

import csv
import json
import re
from pathlib import Path

import pytest

from redteam.attacks import ATTACKS
from tests.conftest import DATA
from tools.film.record import HERE as FILM
from tools.film.record import PATCHES
from tools.make_demo import APP, ROOT, front_page, questions, static_page

WEB = ROOT / "web"
DOCS = ROOT / "docs"
MIN_GROUP = 10
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
PSEUDONYM = re.compile(r"\bP-[0-9A-Za-z]{20}\b")


def recorded(name: str):
    return json.loads((APP / "demo" / f"{name}.json").read_text(encoding="utf-8"))


def files(folder: Path) -> set[Path]:
    return {path.relative_to(folder) for path in folder.rglob("*") if path.is_file()}


def test_demo_is_the_same_app_as_web():
    app = {path for path in files(APP) if path.parts[0] != "demo"}
    assert app == {path for path in files(WEB) if not path.name.startswith("dev.")}
    for path in app - {Path("index.html")}:
        assert (APP / path).read_bytes() == (WEB / path).read_bytes(), path
    page = (WEB / "index.html").read_text(encoding="utf-8")
    assert (APP / "index.html").read_text(encoding="utf-8") == static_page(page)
    assert 'data-mode="static"' in static_page(page)
    assert (DOCS / "index.html").read_text(encoding="utf-8") == front_page(page)


def test_every_recorded_answer_is_a_safe_count_or_a_refusal():
    for entry in recorded("answers"):
        result = entry["result"]
        if result["status"] == "answered":
            assert result["count"] >= MIN_GROUP
        else:
            assert set(result) == {"status", "rule", "message"}


def test_every_question_and_attack_is_recorded():
    answers = recorded("answers")
    assert [entry["query"] for entry in answers] == questions(answers[0]["query"])
    attacks = recorded("attacks")
    assert [attack["name"] for attack in attacks] == [attack.name for attack in ATTACKS]
    assert {attack["result"]["outcome"] for attack in attacks} <= {
        "blocked",
        "removed",
        "repaired",
        "flagged",
        "refused",
    }


def test_public_files_hold_no_patient_id():
    for path in DOCS.rglob("*"):
        if path.suffix in (".json", ".html", ".md", ".js"):
            text = path.read_text(encoding="utf-8")
            assert not UUID.search(text), path
            assert not PSEUDONYM.search(text), path


def test_no_original_patient_id_is_public():
    if not DATA.is_dir():
        pytest.skip("The given files are not here.")
    with (DATA / "patients.csv").open(encoding="utf-8", newline="") as source:
        ids = {row["Id"] for row in csv.DictReader(source)}
    text = " ".join(p.read_text("utf-8") for p in (APP / "demo").glob("*.json"))
    assert not any(patient in text for patient in ids)


@pytest.mark.parametrize("name", ["index.html", "video.html", "app/index.html"])
def test_links_of_the_public_pages_lead_somewhere(name):
    page = (DOCS / name).read_text(encoding="utf-8")
    base = re.search(r'<base href="([^"]+)"', page)
    folder = (DOCS / name).parent
    if base:
        folder /= base[1]
        page = page.replace(base[0], "")
    for target in re.findall(r'(?:href|src|poster)="([^"]+)"', page):
        if not target.startswith(("https:", "data:", "#")):
            path = folder / target
            assert (path / "index.html" if target.endswith("/") else path).is_file(), target


def test_the_film_still_fits_the_app():
    for name, patches in PATCHES.items():
        text = (WEB / name).read_text(encoding="utf-8")
        for old, _ in patches:
            assert text.count(old) == 1, f"{name}: {old}"


def test_every_moment_of_the_film_has_a_time():
    cues = json.loads((FILM / "cues.json").read_text())
    stage = (FILM / "stage.js").read_text(encoding="utf-8")
    score = (FILM / "score.py").read_text(encoding="utf-8")
    named = set(re.findall(r"\bC\.(\w+)", stage)) | set(re.findall(r'\bq\["(\w+)"\]', score))
    assert named <= set(cues)
