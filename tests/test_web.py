"""Quick checks of the web files, without a browser. They also run in a clean clone."""

import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from api.app import PUBLIC_FILES

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
DOCS = ROOT / "docs"
REPORT = ROOT / "out" / "release" / "report.json"
PAGE = WEB / "index.html"
CONTROLS = ("select", "input")
SVG_NAMESPACE = "http://www.w3.org/2000/svg"  # a name that browsers require, never requested


class Page(HTMLParser):
    """Collects the elements and the visible text of the page."""

    def __init__(self) -> None:
        super().__init__()
        self.elements: list[tuple[str, dict]] = []
        self.text: list[str] = []
        self.inside = ""

    def handle_starttag(self, tag, attrs) -> None:
        self.elements.append((tag, dict(attrs)))
        self.inside = tag

    def handle_endtag(self, tag) -> None:
        self.inside = ""

    def handle_data(self, data) -> None:
        if self.inside not in ("script", "style"):
            self.text.append(data)


@pytest.fixture(scope="module")
def page() -> Page:
    parsed = Page()
    parsed.feed(PAGE.read_text(encoding="utf-8"))
    return parsed


def own_files(*suffixes: str) -> list[Path]:
    return [
        path
        for path in WEB.rglob("*")
        if path.suffix in suffixes and path.relative_to(WEB).parts[0] not in ("vendor", "demo")
    ]


def test_page_text_has_no_numbers(page):
    text = " ".join(page.text).replace("HbA1c", "")  # the name of a test, not a number
    assert re.findall(r"\d+", text) == []


def test_no_result_is_written_into_the_page_or_its_modules():
    if not REPORT.exists():
        pytest.skip("No report found. Run the pipeline first.")
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    counts = {row[key] for row in report["files"] for key in ("read", "kept", "removed")}
    counts |= {rule["rows"] for rule in report["rules"]}
    counts |= {step["count"] for step in report["waterfall"] if step["status"] == "answered"}
    source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in [PAGE, *(WEB / "js").glob("*.js")]
        if path.name != "frost.js"  # it holds sizes and times, and knows no data
    )
    source = re.sub(r"<svg.*?</svg>", "", source, flags=re.DOTALL)  # coordinates of a drawing
    numbers = {int(text.replace(",", "")) for text in re.findall(r"\b\d[\d,]*\b", source)}
    assert not {count for count in counts if count >= 10} & numbers


def test_nothing_is_loaded_from_other_sites():
    for path in own_files(".html", ".css", ".js"):
        text = path.read_text(encoding="utf-8").replace(SVG_NAMESPACE, "")
        text = re.sub(r'<a href="https://github\.com/[\w/-]+">', "", text)  # a link loads nothing
        assert not re.search(r"https?://|[\"'(]//\w", text), path.name


def test_every_referenced_file_exists(page):
    found = [
        (DOCS if attributes[name][2:] in PUBLIC_FILES else WEB) / attributes[name]
        for _, attributes in page.elements
        for name in ("href", "src")
        if attributes.get(name, "").startswith("./")
    ]
    css = (WEB / "style.css").read_text(encoding="utf-8")
    found += [WEB / url for url in re.findall(r'url\("([^"]+)"\)', css)]
    for module in (WEB / "js").glob("*.js"):
        imports = re.findall(r'(?:from |import\()"([^"]+)"', module.read_text(encoding="utf-8"))
        found += [module.parent / name for name in imports]
    assert len(found) > 10
    assert [str(path) for path in found if not path.is_file()] == []


def test_import_map_points_to_the_local_library():
    maps = re.findall(r'<script type="importmap">(.*?)</script>', PAGE.read_text(encoding="utf-8"))
    assert [json.loads(text) for text in maps] == [
        {"imports": {"three": "./vendor/three.module.js"}}
    ]


def test_content_security_policy_is_respected(page):
    for tag, attributes in page.elements:
        assert not [name for name in attributes if name.startswith("on")], tag
        if tag == "script":
            assert "src" in attributes or attributes.get("type") == "importmap"


def test_controls_sections_and_dialogs_have_a_name(page):
    ids = {attributes.get("id") for _, attributes in page.elements}
    for tag, attributes in page.elements:
        if tag in (*CONTROLS, "section", "dialog", "nav"):
            assert attributes.get("aria-label") or attributes.get("aria-labelledby") in ids, tag


def test_modules_only_look_up_elements_that_exist(page):
    ids = {attributes["id"] for _, attributes in page.elements if "id" in attributes}
    for module in (WEB / "js").glob("*.js"):
        used = set(re.findall(r'byId\("([^"]+)"\)', module.read_text(encoding="utf-8")))
        assert used <= ids, module.name


def test_wording(page):
    text = " ".join(" ".join(page.text).split())
    assert "adult" not in text.lower()  # the question says "18 or over"
    assert text.count("Pearls are illustrative. None of them stands for a patient.") == 1
    assert "It is not anonymous." in text.replace("\xa0", " ")
