"""Query schema, cohort rules and HTTP endpoints, on a small generated release."""

import json
import re
import shutil
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import duckdb
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api import app as app_module
from api.app import create_app
from api.cohort import cohort, waterfall
from api.spec import CohortSpec, load_spec

QUERIES = Path(__file__).resolve().parent.parent / "queries"
DIABETES, HBA1C = "44054006", "4548-4"
LOCAL = "http://127.0.0.1"  # the API answers only to local names
FULL_QUERY = {
    "title": "Research question",
    "diagnosis": {"code": DIABETES},
    "drug": {"ingredient": "metformin", "form": "any"},
    "min_age_at_drug_start": 18,
    "lab": {"code": HBA1C, "op": ">", "value": 5.7, "when": "after_first_drug"},
}
DAY_1, DAY_2, DAY_3 = date(2020, 1, 1), date(2020, 1, 2), date(2020, 1, 3)


# --- A small release ---------------------------------------------------------------------------


@pytest.fixture
def con():
    with duckdb.connect() as connection:
        create_tables(connection)
        yield connection


def create_tables(con):
    con.execute("""
        CREATE TABLE patients (pid VARCHAR, birth_date DATE, death_date DATE, gender VARCHAR);
        CREATE TABLE conditions (pid VARCHAR, start_date DATE, stop_date DATE, code VARCHAR,
            description VARCHAR, age INTEGER);
        CREATE TABLE medications (pid VARCHAR, start_date DATE, stop_date DATE, code VARCHAR,
            description VARCHAR, ingredients VARCHAR[], age INTEGER);
        CREATE TABLE observations (pid VARCHAR, obs_date DATE, code VARCHAR, description VARCHAR,
            value_num DECIMAL(18,6), value_text VARCHAR, unit VARCHAR, age INTEGER);
    """)


def add_patient(con, pid, diagnosis=DIABETES, drugs=(), labs=()):
    """drugs: (date, ingredients, age). labs: (date, value)."""
    con.execute("INSERT INTO patients (pid) VALUES (?)", [pid])
    if diagnosis:
        con.execute(
            "INSERT INTO conditions (pid, code, description) VALUES (?, ?, 'Diabetes')",
            [pid, diagnosis],
        )
    for start, ingredients, age in drugs:
        con.execute(
            "INSERT INTO medications (pid, start_date, ingredients, age) VALUES (?, ?, ?, ?)",
            [pid, start, ingredients, age],
        )
    for day, value in labs:
        con.execute(
            """INSERT INTO observations (pid, obs_date, code, description, value_num)
               VALUES (?, ?, ?, 'HbA1c', ?)""",
            [pid, day, HBA1C, Decimal(value)],
        )


def matches(con, **changes) -> bool:
    return bool(cohort(con, CohortSpec.model_validate(FULL_QUERY | changes)))


def lab(**changes) -> dict:
    return FULL_QUERY["lab"] | changes


# --- Cohort rules ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("op", "value", "expected"),
    [
        (">", "5.7", False),
        (">=", "5.7", True),
        ("<=", "5.7", True),
        ("<", "5.7", False),
        (">", "5.700001", True),
        ("<", "5.699999", True),
        (">=", "5.699999", False),
    ],
)
def test_the_limit_is_exact(con, op, value, expected):
    add_patient(con, "a", drugs=[(DAY_1, ["metformin"], 50)], labs=[(DAY_2, value)])
    assert matches(con, lab=lab(op=op)) is expected


def test_the_comparison_is_decimal_not_float(con):
    """As floats these two numbers would be equal."""
    drugs, labs = [(DAY_1, ["metformin"], 50)], [(DAY_2, "100000000000.000001")]
    add_patient(con, "a", drugs=drugs, labs=labs)
    assert matches(con, lab=lab(op=">", value=100000000000))


@pytest.mark.parametrize(
    ("day", "when", "expected"),
    [
        (DAY_1, "any", True),
        (DAY_1, "same_day_or_after_first_drug", False),
        (DAY_2, "after_first_drug", False),
        (DAY_2, "same_day_or_after_first_drug", True),
        (DAY_3, "after_first_drug", True),
    ],
)
def test_lab_timing(con, day, when, expected):
    add_patient(con, "a", drugs=[(DAY_2, ["metformin"], 50)], labs=[(day, "8")])
    assert matches(con, lab=lab(when=when)) is expected


def test_a_result_later_on_the_first_day_is_still_the_same_day(con):
    con.execute("ALTER TABLE observations ALTER obs_date TYPE TIMESTAMP")
    add_patient(con, "a", drugs=[(DAY_1, ["metformin"], 50)], labs=[("2020-01-01 18:00", "8")])
    assert not matches(con)


def test_the_first_of_several_drug_dates_sets_age_and_timing(con):
    drugs = [(DAY_3, ["metformin"], 18), (DAY_1, ["metformin"], 17), (DAY_1, ["aspirin"], 17)]
    add_patient(con, "a", drugs=drugs, labs=[(DAY_2, "8")])
    assert not matches(con)
    assert matches(con, min_age_at_drug_start=17)


def test_an_earlier_different_drug_does_not_count(con):
    drugs = [(DAY_1, ["aspirin"], 17), (DAY_2, ["metformin"], 18)]
    add_patient(con, "a", drugs=drugs, labs=[(DAY_3, "8")])
    assert matches(con)


def test_an_unknown_age_does_not_pass_the_age_limit(con):
    drugs = [(DAY_1, ["metformin"], None), (DAY_2, ["metformin"], 50)]
    add_patient(con, "a", drugs=drugs, labs=[(DAY_3, "8")])
    assert not matches(con)


def test_a_combination_drug_counts_only_for_any_form(con):
    combination = ["metformin", "sitagliptin"]
    add_patient(con, "a", drugs=[(DAY_1, combination, 50)], labs=[(DAY_2, "8")])
    single = {"ingredient": "metformin", "form": "single_ingredient"}
    assert matches(con)
    assert not matches(con, drug=single)

    con.execute(
        """INSERT INTO medications (pid, start_date, ingredients, age)
           VALUES ('a', DATE '2020-01-02', ['metformin'], 50)"""
    )
    assert not matches(con, drug=single)  # the lab is now on the first single-ingredient day
    assert matches(con, drug=single, lab=lab(when="same_day_or_after_first_drug"))


def test_all_conditions_must_hold_for_one_known_patient(con):
    drug, result = [(DAY_1, ["metformin"], 50)], [(DAY_2, "8")]
    add_patient(con, "no diagnosis", diagnosis=None, drugs=drug, labs=result)
    add_patient(con, "other diagnosis", diagnosis="440540061", drugs=drug, labs=result)
    add_patient(con, "no drug", labs=result)
    add_patient(con, "no lab", drugs=drug)
    add_patient(con, "not in patients", drugs=drug, labs=result)
    con.execute("DELETE FROM patients WHERE pid = 'not in patients'")
    add_patient(con, "match", drugs=drug, labs=result)
    assert cohort(con, CohortSpec.model_validate(FULL_QUERY)) == {"match"}


def test_the_waterfall_only_narrows_and_ends_with_the_full_query(con):
    add_patient(con, "diagnosis only")
    add_patient(con, "child", drugs=[(DAY_1, ["metformin"], 10)])
    add_patient(con, "adult", drugs=[(DAY_1, ["metformin"], 50)])
    add_patient(con, "all", drugs=[(DAY_1, ["metformin"], 50)], labs=[(DAY_2, "8")])
    spec = CohortSpec.model_validate(FULL_QUERY)
    steps = waterfall(spec)
    assert [len(cohort(con, step)) for _, step in steps] == [4, 3, 2, 1]
    assert steps[-1][1] == spec


# --- Query schema ------------------------------------------------------------------------------


@pytest.mark.parametrize("path", sorted(QUERIES.rglob("*.yaml")), ids=lambda path: path.stem)
def test_the_query_files_are_valid(path):
    load_spec(path)


def test_the_research_question_file(tmp_path):
    spec = load_spec(QUERIES / "research_question.yaml")
    assert spec == CohortSpec.model_validate(FULL_QUERY)
    assert spec.lab.value == Decimal("5.7")
    as_json = tmp_path / "query.json"
    as_json.write_text(json.dumps(FULL_QUERY), encoding="utf-8")
    assert load_spec(as_json) == spec


INJECTIONS = [
    "x' OR '1'='1",
    "x; DROP TABLE patients",
    'x" UNION SELECT pid FROM patients',
    "x\n",
    "x\x00",
    "<script>alert(1)</script>",
]
BAD_QUERIES = [
    {},
    {"title": "nothing to search for"},
    {"min_age_at_drug_start": 18},
    {"lab": lab()},  # this timing needs a drug
    {"lab": lab(when="same_day_or_after_first_drug")},
    *[FULL_QUERY | {"min_age_at_drug_start": age} for age in (-1, 91, 18.5, "18", True)],
    *[FULL_QUERY | {"lab": lab(value=v)} for v in ("5.7", True, None, [5.7], 1e300, 5.7000001)],
    FULL_QUERY | {"diagnosis": {"code": 44054006}},
    FULL_QUERY | {"diagnosis": {"code": ""}},
    FULL_QUERY | {"diagnosis": {"code": "1" * 21}},
    FULL_QUERY | {"surprise": 1},
    FULL_QUERY | {"diagnosis": {"code": DIABETES, "surprise": 1}},
    FULL_QUERY | {"drug": {"ingredient": "metformin", "surprise": 1}},
    FULL_QUERY | {"lab": lab(surprise=1)},
]
for text in INJECTIONS:
    BAD_QUERIES += [
        FULL_QUERY | {"title": text},
        FULL_QUERY | {"diagnosis": {"code": text}},
        FULL_QUERY | {"drug": {"ingredient": text}},
        FULL_QUERY | {"drug": {"ingredient": "metformin", "form": text}},
        FULL_QUERY | {"min_age_at_drug_start": text},
        *[FULL_QUERY | {"lab": lab(**{field: text})} for field in FULL_QUERY["lab"]],
    ]


@pytest.mark.parametrize("query", BAD_QUERIES)
def test_bad_queries_are_refused(query):
    with pytest.raises(ValidationError):
        CohortSpec.model_validate(query)


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity"])
def test_special_numbers_are_refused(client, number):
    with pytest.raises(ValidationError):
        CohortSpec.model_validate(FULL_QUERY | {"lab": lab(value=float(number))})
    body = json.dumps(FULL_QUERY).replace("5.7", number)
    response = client.post("/api/count", content=body, headers={"Content-Type": "application/json"})
    assert response.status_code == 422


# --- HTTP --------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def release_template(tmp_path_factory):
    """100 patients. All have the diagnosis, 40 match the full query and 5 have a rare drug."""
    release = tmp_path_factory.mktemp("template")
    with duckdb.connect(str(release / "lumen.duckdb")) as con:
        create_tables(con)
        for n in range(100):
            drugs = [(DAY_1, ["metformin"], 50)] if n < 50 else []
            if n >= 95:
                drugs = [(DAY_1, ["raredrug"], 50)]
            # Patients 40 to 44 have exactly 5.7.
            value = "8" if n < 40 else "5.7" if n < 45 else "5"
            add_patient(con, f"P-secret-{n:03}", drugs=drugs, labs=[(DAY_2, value)])
    (release / "report.json").write_text('{"dataset_id": "test-data", "x": [1]}', encoding="utf-8")
    return release


@pytest.fixture
def folders(release_template, tmp_path):
    """A fresh release folder and an empty private folder for each test."""
    shutil.copytree(release_template, tmp_path / "release")
    return tmp_path / "release", tmp_path / "private"


@pytest.fixture
def client(folders):
    return TestClient(create_app(*folders), base_url=LOCAL)


@pytest.fixture
def fake_attacks(monkeypatch, folders):
    """Stands in for redteam.attacks, with the sample folder it needs."""
    (folders[1] / "sample").mkdir(parents=True)

    def run_attack(name, sample):
        assert sample == folders[1] / "sample"
        if name == "broken":
            raise RuntimeError("P-secret-001")
        return SimpleNamespace(input="in", outcome="blocked", rule="a rule", reason="why", pids=[1])

    attacks = [
        SimpleNamespace(name=name, title="Title", description="Text", run=print)
        for name in ("works", "broken")
    ]
    fake = SimpleNamespace(ATTACKS=attacks, run_attack=run_attack)
    monkeypatch.setitem(sys.modules, "redteam", SimpleNamespace(attacks=fake))
    monkeypatch.setitem(sys.modules, "redteam.attacks", fake)


def test_count_answers_and_repeats(client):
    for _ in range(2):
        response = client.post("/api/count", json=FULL_QUERY)
        assert response.status_code == 200
        assert response.json() == {"status": "answered", "count": 40}


@pytest.mark.parametrize(
    ("query", "rule"),
    [
        ({"drug": {"ingredient": "raredrug"}}, "small_count"),
        ({"drug": {"ingredient": "nobodytakesthis"}}, "small_count"),
        (FULL_QUERY | {"lab": lab(op=">=")}, "differencing"),
    ],
)
def test_a_refusal_contains_no_number(client, query, rule):
    client.post("/api/count", json=FULL_QUERY)
    response = client.post("/api/count", json=query)
    assert response.json().keys() == {"status", "rule", "message"}
    assert response.json()["rule"] == rule
    assert not re.search(r"\d", response.text)


def test_the_history_survives_a_new_server(client, folders):
    client.post("/api/count", json=FULL_QUERY)
    restarted = TestClient(create_app(*folders), base_url=LOCAL)
    response = restarted.post("/api/count", json=FULL_QUERY | {"lab": lab(op=">=")})
    assert response.json()["rule"] == "differencing"


def test_a_damaged_history_refuses(client, folders):
    folders[1].mkdir()
    (folders[1] / "guard.duckdb").write_bytes(b"damaged" * 1000)
    response = client.post("/api/count", json=FULL_QUERY)
    assert response.json()["rule"] == "guard_unavailable"
    assert not re.search(r"\d", response.text)


def test_options_hide_rare_entries_and_counts(client):
    options = client.get("/api/options").json()
    assert options == {
        "diagnoses": [{"code": DIABETES, "name": "Diabetes"}],
        "drugs": [{"name": "metformin"}],
        "labs": [{"code": HBA1C, "name": "HbA1c"}],
    }


def test_every_option_can_be_queried(client, folders):
    codes = {DIABETES, "124171000119105", "QALY"}
    names = {"insulin isophane", "vitamin b12", "poly(lactic acid)", "st. john's wort", "omega-3"}
    with duckdb.connect(str(folders[0] / "lumen.duckdb")) as con:
        for n in range(10):
            for code in codes:
                pid = f"extra-{n}-{code}"
                add_patient(con, pid, diagnosis=code, drugs=[(DAY_1, sorted(names), 50)])
        con.execute(
            """INSERT INTO observations (pid, code, description, value_num)
               SELECT pid, 'QALY', 'QALY', 1 FROM patients"""
        )

    options = client.get("/api/options").json()
    assert {drug["name"] for drug in options["drugs"]} == names | {"metformin"}
    assert {diagnosis["code"] for diagnosis in options["diagnoses"]} == codes
    assert {entry["code"] for entry in options["labs"]} == {HBA1C, "QALY"}
    for drug in options["drugs"]:
        CohortSpec.model_validate({"drug": {"ingredient": drug["name"]}})
    for diagnosis in options["diagnoses"]:
        CohortSpec.model_validate({"diagnosis": {"code": diagnosis["code"]}})
    for entry in options["labs"]:
        CohortSpec.model_validate({"lab": {"code": entry["code"], "op": ">", "value": 0}})


@pytest.mark.parametrize(
    "query",
    [
        FULL_QUERY | {"canary777": "canary777"},
        FULL_QUERY | {"title": "<canary777>"},
        FULL_QUERY | {"diagnosis": {"code": "canary777'"}},
        FULL_QUERY | {"drug": {"ingredient": "CANARY777 canary777"}},
        FULL_QUERY | {"min_age_at_drug_start": "canary777"},
        *[FULL_QUERY | {"lab": lab(**{field: "canary777'"})} for field in FULL_QUERY["lab"]],
        ["canary777"],
        "canary777",
    ],
)
def test_invalid_queries_are_not_echoed(client, query):
    response = client.post("/api/count", json=query)
    assert response.status_code == 422
    assert "canary777" not in response.text.lower()


def test_broken_json_is_not_echoed(client):
    response = client.post(
        "/api/count", content='{"canary777": ', headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert "canary777" not in response.text


def test_no_endpoint_returns_patients(client, fake_attacks):
    responses = [
        client.get("/api/report"),
        client.get("/api/options"),
        client.get("/api/attacks"),
        client.post("/api/attacks/works"),
        client.post("/api/attacks/broken"),
        client.post("/api/count", json=FULL_QUERY),
        client.post("/api/count", json={"drug": {"ingredient": "raredrug"}}),
    ]
    for response in responses:
        assert "P-secret" not in response.text
        assert "pid" not in response.text


def test_these_are_the_only_routes(client):
    routes = {
        (method, route.path)
        for route in client.app.routes
        if getattr(route, "methods", None)
        for method in route.methods - {"HEAD"}
    }
    assert routes == {
        ("GET", "/api/report"),
        ("GET", "/api/options"),
        ("POST", "/api/count"),
        ("GET", "/api/attacks"),
        ("POST", "/api/attacks/{name}"),
        ("GET", "/video.html"),
        ("GET", "/lumen-demo.mp4"),
        ("GET", "/images/film.jpg"),
        ("GET", "/proposal.pdf"),
    }


def test_the_report_is_returned_unchanged(client, folders):
    assert client.get("/api/report").content == (folders[0] / "report.json").read_bytes()


def test_only_local_names_are_answered(client):
    assert client.get("/api/report", headers={"host": "evil.example"}).status_code == 400
    assert client.get("/api/report", headers={"host": "localhost:8000"}).status_code == 200


def test_a_huge_request_is_refused_before_it_is_read(client):
    assert client.post("/api/count", content=b" " * 20_000).status_code == 413
    chunks = (b" " for _ in range(3))  # no length is announced
    assert client.post("/api/count", content=chunks).status_code == 413


def test_before_the_first_run_the_api_says_so(tmp_path):
    client = TestClient(create_app(tmp_path / "release", tmp_path / "private"), base_url=LOCAL)
    assert client.get("/api/report").status_code == 503
    assert client.get("/api/options").status_code == 503
    assert client.post("/api/count", json=FULL_QUERY).status_code == 503


def test_attacks(client, fake_attacks):
    assert client.get("/api/attacks").json()[0] == {
        "name": "works",
        "title": "Title",
        "description": "Text",
    }
    assert client.post("/api/attacks/works").json() == {
        "input": "in",
        "outcome": "blocked",
        "rule": "a rule",
        "reason": "why",
    }
    assert client.post("/api/attacks/unknown").status_code == 404


def test_missing_attack_sample(client, folders, fake_attacks):
    (folders[1] / "sample").rmdir()
    assert client.post("/api/attacks/works").status_code == 503
    assert client.get("/api/attacks").status_code == 200


def test_missing_attack_module(client, monkeypatch):
    monkeypatch.setitem(sys.modules, "redteam", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "redteam.attacks", None)
    assert client.get("/api/attacks").status_code == 503
    assert client.post("/api/attacks/works").status_code == 503


def test_unexpected_errors_reveal_nothing(client, folders, fake_attacks):
    response = client.post("/api/attacks/broken")
    assert (response.status_code, response.json()) == (500, {"detail": "Something went wrong."})

    # Without a dataset ID the guard cannot work, so nothing may be answered.
    (folders[0] / "report.json").write_text("{}", encoding="utf-8")
    response = client.post("/api/count", json=FULL_QUERY)
    assert (response.status_code, response.json()) == (500, {"detail": "Something went wrong."})


def test_every_response_has_safe_headers(client, fake_attacks):
    responses = {
        200: client.get("/api/report"),
        404: client.post("/api/attacks/unknown"),
        422: client.post("/api/count", json={}),
        500: client.post("/api/attacks/broken"),
    }
    for status, response in responses.items():
        assert response.status_code == status
        assert "default-src 'self'" in response.headers["Content-Security-Policy"]
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Referrer-Policy"] == "no-referrer"
        assert response.headers["Cache-Control"] == "no-store"


def test_the_film_and_the_proposal_are_served_and_nothing_else_from_docs(client):
    page = client.get("/video.html")
    assert page.headers["Content-Type"].startswith("text/html")
    for name in re.findall(r'(?:src|poster)="([^"]+)"|url\(([^)]+)\)', page.text):
        assert client.head("/" + "".join(name)).status_code == 200, name
    assert client.get("/proposal.pdf").content.startswith(b"%PDF")
    part = client.get("/lumen-demo.mp4", headers={"Range": "bytes=0-99"})
    assert (part.status_code, len(part.content)) == (206, 100)  # browsers need this to seek
    for path in ("/ARCHITECTURE.md", "/docs/ARCHITECTURE.md", "/images/../../README.md"):
        assert client.get(path).status_code == 404


def test_the_web_folder_is_served_safely(folders, tmp_path, monkeypatch):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text('<script type="importmap">{"imports": {}}</script>')
    (web / "main.js").write_text("export {}")
    monkeypatch.setattr(app_module, "WEB_FOLDER", web)
    client = TestClient(create_app(*folders), base_url=LOCAL)

    page = client.get("/")
    assert "importmap" in page.text
    # The SHA-256 of the import map above, as a browser computes it.
    assert (
        "'sha256-CJt/FpW3RQlGvqBeO/YK74xrTm1ctS6rLMJu1bV4fMc='"
        in page.headers["Content-Security-Policy"]
    )
    assert client.get("/main.js").headers["Content-Type"].startswith("text/javascript")
    assert client.get("/api/report").json()["dataset_id"] == "test-data"
    for path in ("/../release/report.json", "/%2e%2e/release/report.json", "/..%5crelease"):
        assert client.get(path).status_code == 404
