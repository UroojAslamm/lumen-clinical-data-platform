"""Tests for pipeline.drugs: one group per description shape, then general properties."""

import csv
import time

import pytest

from pipeline.drugs import BRAND_FILE, ingredients

METFORMIN = ("metformin",)

SHAPES = [
    # Plain names, letter case, strengths and units
    ("Captopril 25 MG Oral Tablet", ("captopril",)),
    ("amLODIPine 2.5 MG Oral Tablet", ("amlodipine",)),
    ("Hydrocortisone 1 % Topical Cream", ("hydrocortisone",)),
    ("Potassium Chloride 20 MEQ Extended Release Oral Tablet", ("potassium chloride",)),
    ("Furosemide", ("furosemide",)),
    ("Digoxin 125mcg tablet", ("digoxin",)),
    # Leading volume, duration, count, application number and release type
    ("1 ML DOCEtaxel 20 MG/ML Injection", ("docetaxel",)),
    ("24hr nicotine transdermal patch", ("nicotine",)),
    ("7 day nicotine patch", ("nicotine",)),
    ("NDA020503 200 ACTUAT Albuterol 0.09 MG/ACTUAT Metered Dose Inhaler", ("albuterol",)),
    ("NDA020800 0.3 ML Epinephrine 1 MG/ML Auto-Injector", ("epinephrine",)),
    (
        "Abuse-Deterrent 12 HR Oxycodone Hydrochloride 15 MG Extended Release Oral Tablet",
        ("oxycodone",),
    ),
    ("Osmotic 24 HR Nifedipine 30 MG Extended Release Oral Tablet", ("nifedipine",)),
    # Brand in brackets, with and without a space
    ("Carbamazepine[Tegretol]", ("carbamazepine",)),
    ("Atorvastatin 20 MG Oral Tablet [Lipitor]", ("atorvastatin",)),
    ("Mestranol / Norethynodrel [Enovid]", ("mestranol", "norethynodrel")),
    # Combinations
    (
        "168 HR Ethinyl Estradiol 0.00146 MG/HR / norelgestromin 0.00625 MG/HR Transdermal System",
        ("ethinyl estradiol", "norelgestromin"),
    ),
    ("Acetaminophen/Hydrocodone", ("acetaminophen", "hydrocodone")),
    ("Amoxicillin 250 MG / Clavulanate 125 MG Oral Tablet", ("amoxicillin", "clavulanate")),
    ("sulfamethoxazole-trimethoprim 800-160 MG Tablet", ("sulfamethoxazole", "trimethoprim")),
    ("Arginine 500 MG / L-lysine 500 MG Oral Tablet", ("arginine", "l-lysine")),
    # Salts: stripped from a drug, kept when the salt is the drug
    ("Warfarin Sodium 5 MG Oral Tablet", ("warfarin",)),
    ("methylprednisolone sodium succinate 40 MG Injection", ("methylprednisolone",)),
    ("3 ML Amiodarone hydrocholoride 50 MG/ML Prefilled Syringe", ("amiodarone",)),
    ("Hydrochlorothiazide 25 MG Oral Tablet", ("hydrochlorothiazide",)),
    ("Sodium Chloride 9 MG/ML Injectable Solution", ("sodium chloride",)),
    ("ferrous sulfate 325 MG Oral Tablet", ("ferrous sulfate",)),
    ("Lithium Carbonate 300 MG Oral Capsule", ("lithium carbonate",)),
    ("Dimethyl Fumarate 120 MG Delayed Release Oral Capsule", ("dimethyl fumarate",)),
    # Qualifiers
    ("1 ML heparin sodium  porcine 5000 UNT/ML Injection", ("heparin",)),
    ("cycloSPORINE  modified 100 MG Oral Capsule", ("cyclosporine",)),
    ("NITROFURANTOIN  MACROCRYSTALS 50 MG Oral Capsule", ("nitrofurantoin",)),
    # Digits, commas, hyphens and parentheses inside a name
    ("Vitamin B 12 5 MG/ML Injectable Solution", ("vitamin b12",)),
    ("Penicillin G 375 MG/ML Injectable Solution", ("penicillin g",)),
    ("Penicillin V Potassium 250 MG Oral Tablet", ("penicillin v",)),
    ("polyethylene glycol 3350 17000 MG Powder for Oral Solution", ("polyethylene glycol 3350",)),
    ("0.5 ML interferon beta-1a 0.088 MG/ML Prefilled Syringe", ("interferon beta-1a",)),
    ("1,25-dihydroxycholecalciferol 0.25 MCG Capsule", ("1,25-dihydroxycholecalciferol",)),
    ("poly(lactic acid) 150 MG Injection", ("poly(lactic acid)",)),
    ("Pulmozyme (Dornase Alfa)", ("dornase alfa",)),
    (
        "5 ML hyaluronidase-oysk 2000 UNT/ML / trastuzumab 120 MG/ML Injection",
        ("hyaluronidase", "trastuzumab"),
    ),
    # Insulins
    ("Insulin Lispro 100 UNT/ML Injectable Solution [Humalog]", ("insulin lispro",)),
    ("3 ML insulin glargine 100 UNT/ML Pen Injector [Lantus]", ("insulin glargine",)),
    ("insulin, regular, human 100 UNT/ML Injectable Solution", ("insulin regular",)),
    (
        "insulin human  isophane 70 UNT/ML / Regular Insulin  Human 30 UNT/ML "
        "Injectable Suspension [Humulin]",
        ("insulin isophane", "insulin regular"),
    ),
    # Packs
    (
        "{21 (Ethinyl Estradiol 0.035 MG / Norethindrone 1 MG Oral Tablet) / "
        "7 (Inert Ingredients 1 MG Oral Tablet) } Pack [Norinyl 1+35 28 Day]",
        ("ethinyl estradiol", "norethindrone"),
    ),
    (
        "{11 (varenicline 0.5 MG Oral Tablet) / 42 (varenicline 1 MG Oral Tablet) } Pack",
        ("varenicline",),
    ),
    # A number that belongs to the name, and one that is a strength without a unit
    ("polyethylene glycol 3350", ("polyethylene glycol 3350",)),
    ("Vitamin D 1000", ("vitamin d",)),
    ("iodine-131", ("iodine 131",)),
    ("omega-3 1000 MG Oral Capsule", ("omega-3",)),
    ("covid-19 vaccine", ("covid-19 vaccine",)),
    # Vaccines
    (
        "0.5 ML influenza A virus A/Hong Kong/4801/2014 X-263B (H3N2) antigen 0.03 MG/ML / "
        "influenza B virus B/Brisbane/60/2008 antigen 0.03 MG/ML Prefilled Syringe",
        ("influenza a virus antigen", "influenza b virus antigen"),
    ),
    ("human papillomavirus vaccine 0.5 ML Injection", ("human papillomavirus vaccine",)),
]

METFORMIN_ALONE = [
    "metformin",
    "metFORMIN",
    "Metformin hydrochloride",
    "metformin HCl 500mg tab",
    "metformin Oral Tablet",
    "metformin hydrochloride 100 MG/ML Oral Solution",
    "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet",
    "Osmotic 24 HR metformin hydrochloride 1000 MG Extended Release Oral Tablet",
    "Modified 24 HR metformin hydrochloride 500 MG Extended Release Oral Tablet [Glumetza]",
    "Extended-Release metformin 750 MG",
    "Metformin ER 500 MG",
    "Metformin500mg",
    "metformin hydrochloride 850 MG Oral Tablet [Glucophage]",
    "Glucophage (metformin hydrochloride)",
    "Metformin (Glucophage)",
    # Abbreviated forms, HCl, and strengths without a unit or a space
    "Metformin Tab 500 MG",
    "Metformin 500",
    "Metformin-500",
    "Metformin-500 MG",
    "metformin HCl",
    "metformin-HCl 500",
    "METFORMIN HCL ER 500 MG TAB",
    "Metformin 500mg tablets",
    *(
        f"metformin 500 mg {form}"
        for form in "tab tabs cap caps inj soln susp er xr sr dr ir".split()
    ),
    *(f"metformin {form} 500" for form in "tab tabs cap caps inj soln susp er xr sr dr ir".split()),
    # A brand beside the generic
    "Glucophage metformin 500 MG",
    "metformin Glucophage 500 MG",
    "Glucophage 500 MG metformin",
]

METFORMIN_COMBINED = [
    ("glipizide 5 MG / metformin hydrochloride 500 MG Oral Tablet", "glipizide"),
    ("Glipizide / Metformin", "glipizide"),
    ("glipizide/metformin 5/500 MG tablet", "glipizide"),
    ("Glipizide 5mg/Metformin 500mg", "glipizide"),
    ("Glipizide and Metformin Hydrochloride Tablets", "glipizide"),
    ("metformin hydrochloride 1000 MG / sitagliptin 50 MG Oral Tablet [Janumet]", "sitagliptin"),
    ("sitagliptin-metformin 50-1000 MG", "sitagliptin"),
    (
        "24 HR metformin hydrochloride 1000 MG / sitagliptin 100 MG "
        "Extended Release Oral Tablet [Janumet XR]",
        "sitagliptin",
    ),
    (
        "{14 (sitagliptin 100 MG Oral Tablet) / 28 (metformin hydrochloride 500 MG Oral Tablet) } "
        "Pack",
        "sitagliptin",
    ),
]

# Every brand-only name in the given data.
FOLDER_BRANDS = [
    ("Camila 28 Day Pack", ("norethindrone",)),
    ("Errin 28 Day Pack", ("norethindrone",)),
    ("Jolivette 28 Day Pack", ("norethindrone",)),
    ("Estrostep Fe 28 Day Pack", ("ethinyl estradiol", "ferrous fumarate", "norethindrone")),
    ("Levora 0.15/30 28 Day Pack", ("ethinyl estradiol", "levonorgestrel")),
    ("Seasonique 91 Day Pack", ("ethinyl estradiol", "levonorgestrel")),
    ("Natazia 28 Day Pack", ("dienogest", "estradiol")),
    ("Norinyl 1+50 28 Day Pack", ("mestranol", "norethindrone")),
    ("Ortho Tri-Cyclen 28 Day Pack", ("ethinyl estradiol", "norgestimate")),
    ("Trinessa 28 Day Pack", ("ethinyl estradiol", "norgestimate")),
    ("Yaz 28 Day Pack", ("drospirenone", "ethinyl estradiol")),
    ("Mirena 52 MG Intrauterine System", ("levonorgestrel",)),
    ("Kyleena 19.5 MG Intrauterine System", ("levonorgestrel",)),
    ("Liletta 52 MG Intrauterine System", ("levonorgestrel",)),
    (
        "NuvaRing 0.12/0.015 MG per 24HR 21 Day Vaginal Ring",
        ("ethinyl estradiol", "etonogestrel"),
    ),
    ("Verzenio 100 MG Oral Tablet", ("abemaciclib",)),
]

METFORMIN_BRANDS = [
    ("Glucophage", ()),
    ("Glucophage XR", ()),
    ("Fortamet", ()),
    ("Glumetza", ()),
    ("Riomet", ()),
    ("Janumet", ("sitagliptin",)),
    ("Janumet XR", ("sitagliptin",)),
    ("Zituvimet", ("sitagliptin",)),
    ("Jentadueto", ("linagliptin",)),
    ("Invokamet", ("canagliflozin",)),
    ("Synjardy", ("empagliflozin",)),
    ("Xigduo XR", ("dapagliflozin",)),
    ("Kombiglyze XR", ("saxagliptin",)),
    ("Kazano", ("alogliptin",)),
    ("Actoplus Met", ("pioglitazone",)),
    ("Avandamet", ("rosiglitazone",)),
    ("PrandiMet", ("repaglinide",)),
    ("Glucovance", ("glyburide",)),
    ("Metaglip", ("glipizide",)),
    ("Segluromet", ("ertugliflozin",)),
    ("Trijardy XR", ("empagliflozin", "linagliptin")),
    ("Qternmet XR", ("dapagliflozin", "saxagliptin")),
]

BRAND_VARIANTS = [
    ("[Lipitor]", ("atorvastatin",)),
    ("Glucophage-XR 500", ("metformin",)),
    ("Glucophage500mg", ("metformin",)),
    ("Janumet XR 50/1000 MG", ("metformin", "sitagliptin")),
    ("Glucophage / Januvia", ("metformin", "sitagliptin")),
    ("Norinyl 1+35 28 Day Pack", ("ethinyl estradiol", "norethindrone")),
    # The longer brand wins over the shorter one inside it
    ("Diovan HCT 80/12.5 MG", ("hydrochlorothiazide", "valsartan")),
    ("Claritin-D 24 Hour", ("loratadine", "pseudoephedrine")),
    ("HumaLOG Mix75/25 KwikPen", ("insulin lispro", "insulin lispro protamine")),
    ("Humulin 70/30 100 UNT/ML", ("insulin isophane", "insulin regular")),
    # Device words after a brand are not drug names
    ("Ventolin HFA", ("albuterol",)),
    ("Advair Diskus", ("fluticasone", "salmeterol")),
    ("Lantus SoloStar 100 UNT/ML", ("insulin glargine",)),
]

NOTHING_TO_NAME = [
    # A brand that is not in the table
    "Zzbrand 28 Day Pack",
    "500 MG Oral Tablet [Zzbrand]",
    # Devices
    "Lancets",
    "Blood glucose test strips",
    # Blank or odd
    "",
    "   ",
    "N/A",
    "/ / [",
    "500 MG",
    "Oral Tablet",
    "[Zzbrand]",
    "{ } ( ) |",
    "12345",
    None,
    float("nan"),
    42,
    ["metformin"],
]


@pytest.mark.parametrize(("description", "expected"), SHAPES)
def test_each_shape(description, expected):
    assert ingredients(description) == expected


@pytest.mark.parametrize("description", METFORMIN_ALONE)
def test_metformin_alone(description):
    assert ingredients(description) == METFORMIN


@pytest.mark.parametrize(("description", "partner"), METFORMIN_COMBINED)
def test_metformin_in_combinations_and_packs(description, partner):
    assert ingredients(description) == tuple(sorted(["metformin", partner]))


@pytest.mark.parametrize(("description", "expected"), FOLDER_BRANDS + BRAND_VARIANTS)
def test_brand_only_names_use_the_table(description, expected):
    assert ingredients(description) == expected


@pytest.mark.parametrize(("brand", "partners"), METFORMIN_BRANDS)
def test_metformin_brands(brand, partners):
    expected = tuple(sorted(["metformin", *partners]))
    assert ingredients(brand) == expected
    assert ingredients(f"{brand.upper()} 500 MG Oral Tablet") == expected


def test_a_generic_in_the_text_wins_over_the_brand():
    assert ingredients("Janumet metformin 500 MG") == METFORMIN
    assert ingredients("Lipitor (simvastatin)") == ("simvastatin",)


def test_brand_table_format_and_every_row():
    with BRAND_FILE.open(encoding="utf-8", newline="") as file:
        rows = list(csv.reader(file))
    assert rows[0] == ["brand", "ingredients"]
    brands = [brand for brand, _ in rows[1:]]
    assert brands == sorted(set(brands))
    for brand, cell in rows[1:]:
        names = cell.split(";")
        assert (brand + cell) == (brand + cell).lower()
        assert all(name and name == name.strip() for name in [brand, *names])
        assert names == sorted(set(names))
        # The table uses the same base names as the grammar.
        assert all(ingredients(name) == (name,) for name in names)
        assert ingredients(" / ".join(names)) == tuple(names)
        # Every brand is found, alone and in a full description.
        assert ingredients(brand) == ingredients(f"{brand} 10 MG Oral Tablet") == tuple(names)


@pytest.mark.parametrize("description", NOTHING_TO_NAME)
def test_no_generic_name_gives_an_empty_tuple(description):
    assert ingredients(description) == ()


@pytest.mark.parametrize(
    "description",
    [text for text, _ in SHAPES + METFORMIN_COMBINED + FOLDER_BRANDS] + METFORMIN_ALONE,
)
def test_output_is_stable_when_parsed_again(description):
    names = ingredients(description)
    assert all(ingredients(name) == (name,) for name in names)
    assert ingredients(" / ".join(names)) == names


@pytest.mark.parametrize("text", ["9,", "(", "a/", "b/a ", "1 "])
def test_very_long_input_stays_fast(text):
    started = time.perf_counter()
    ingredients(text * 20_000)
    assert time.perf_counter() - started < 5


def test_unlisted_brand_only_name_is_a_documented_limit():
    """Same shape as a generic, so it comes back under its own name (see the module docs)."""
    assert ingredients("Zzbrand 100 MG Oral Tablet") == ("zzbrand",)
