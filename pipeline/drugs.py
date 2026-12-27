"""Turn an RxNorm-style drug description into its generic ingredient names.

RxNorm descriptions follow a fixed word order, and this module relies on it:

    [prefix] name strength / name strength ... dose form [Brand]

So the ingredient is the text BEFORE a strength and the dose form is the text AFTER it.
We never need to know the drug itself, which is why unseen drugs work too.

Brand rule: generic names in the text always win. Only when the text names no generic do we
look its brands up in reference/brand_names.csv.

Salt rule: salt words at the END of a name are removed, because "metformin hydrochloride"
and "metformin" are the same ingredient. A name made only of minerals and salts, such as
"sodium chloride" or "ferrous sulfate", is kept whole, because there the salt is the drug.

Known limit: "Zzbrand 100 MG Oral Tablet" (a brand missing from the table) and "Captopril
25 MG Oral Tablet" (generic) have the same shape, so that brand comes back under its own name.
"""

import csv
import re
from pathlib import Path

BRAND_FILE = Path(__file__).parent / "reference" / "brand_names.csv"


def _words(text: str) -> frozenset[str]:
    return frozenset(text.split())


# Release types, routes and dose forms. A name stops at the first of these words.
FORM_WORDS = _words("""
    extended delayed immediate sustained controlled modified release osmotic abuse-deterrent xr
    er sr xl dr ir cr la odt day hour film-coated coated chewable disintegrating effervescent
    metered dose dry prefilled powder oral topical vaginal rectal nasal ophthalmic otic buccal
    sublingual transdermal intravenous intramuscular subcutaneous intrauterine mucosal
    inhalation inhalant injectable tablet tablets tab tabs capsule capsules cap caps pill caplet
    caplets lozenge solution soln suspension susp syrup elixir cream ointment gel lotion foam
    paste spray drops patch film implant suppository enema injection inj injector auto-injector
    syringe pen cartridge vial inhaler ring system kit pack product chewing hfa diskus respimat
    handihaler kwikpen flexpen solostar iud extra strength
""")

# Words that describe the source or preparation of a drug, not which drug it is.
QUALIFIERS = _words("""
    human porcine bovine recombinant usp macrocrystals macrocrystalline micronized anhydrous
    hemihydrate monohydrate dihydrate trihydrate heptahydrate
""")

# "hydrocholoride" is a misspelling found in real exports.
SALTS = _words("""
    hydrochloride hydrocholoride dihydrochloride hcl hydrobromide hbr chloride bromide iodide
    fluoride sulfate sulphate bisulfate nitrate phosphate diphosphate carbonate bicarbonate acetate
    citrate tartrate bitartrate maleate malate fumarate succinate gluconate lactate oxalate benzoate
    mesylate besylate tosylate pamoate stearate hyclate propionate dipropionate valerate furoate
    palmitate decanoate enanthate cypionate caproate tromethamine meglumine erbumine benzathine
    disodium polacrilex
""")

# Minerals and small chemical groups: a salt word next to only these IS the drug.
MINERALS = _words("""
    sodium potassium calcium magnesium lithium zinc aluminum ammonium silver iron ferrous ferric
    cupric manganese chromic bismuth stannous gallium strontium methyl dimethyl ethyl benzyl
""")

# A number after these words is part of the name: "polyethylene glycol 3350", "iodine 131".
NUMBERED = _words("""
    glycol peg macrogol polysorbate poloxamer dextran omega interleukin factor iodine iodide xenon
    indium thallium samarium
""")

INACTIVE = _words("inert placebo")
DEVICES = _words("lancet lancets needle needles meter strips catheter gauze bandage")

BRAND_IN_BRACKETS = re.compile(r"\[[^\]]*(?:\]|$)")
APPLICATION_NUMBER = re.compile(r"\b(?:nda|anda|bla)\s?\d+\b")
# Flu vaccines name virus strains with slashes, for example "a/hong kong/4801/2014 (h3n2)".
VIRUS_STRAIN = re.compile(r"\b[ab]/[a-z ]+/[\w-]+/\d+(?: [a-z]+-\w+)?(?: \(h\d+n\d+\))?")
# "Camila 28 Day Pack": a calendar pack that states no strength is always a brand.
CALENDAR_PACK = re.compile(r"\d day pack\b")
# "Brand (generic)" and pack items "21 (generic 5 MG Oral Tablet)". Chemical names such as
# "poly(lactic acid)" have a letter directly before the parenthesis and are left alone.
PARENTHESES = re.compile(r"(?<![a-z])\(([^()]*)\)(?!-)")

# A strength, volume or duration: "5 MG", "0.05 MG/ML", "24hr", "5/500 MG", "10 MG per 24HR".
# The lengths are capped so that a very long run of digits cannot make matching slow.
_NUMBER = r"\d[\d.,]{0,12}(?:[/-]\d[\d.,]{0,12}){0,3}"
_UNIT = (
    r"(?:mg|mcg|ug|µg|μg|ng|kg|g|ml|l|sqcm|unt|units?|iu|meq|mmol|mol|mci|actuat|hr|hours?|%)"
    r"(?![a-z0-9]|-[a-z])"
)
# It may be glued to a word ("metformin500mg"), but not to a short code ("b12").
STRENGTH = re.compile(
    rf"(?:(?<![\w.-])|(?<=[a-z]{{4}})){_NUMBER}[ -]?{_UNIT}"
    rf"(?:(?:/| per )[\d.]{{0,12}} ?{_UNIT})*"
)

# "metformin-500", "metformin-500 mg", "metformin-hcl" and "glucophage-xr": here the hyphen is
# only a space. "Omega-3", "interferon beta-1a" and "covid-19" keep theirs.
LOOSE_HYPHEN = re.compile(
    rf"(?<=[a-z]{{4}})-(?=\d{{3,}}\b|{_NUMBER} ?{_UNIT}|(?:hcl|er|xr|sr|xl|dr|ir|cr|la|odt)\b)"
)

# What separates two ingredients. A hyphen counts only between two long words
# ("sitagliptin-metformin"), never in "interferon beta-1a" or "omega-3".
SEPARATOR = re.compile(r"[/;&{}]|\s\+\s|\band\b|\bwith\b|(?<=[a-z]{6})-(?=[a-z]{6})")
# Four-letter suffix that the FDA adds to biologics: "hyaluronidase-oysk".
BIOLOGIC_SUFFIX = re.compile(r"(?<=[a-z]{6})-[a-z]{4}\b")


def _read_brands() -> dict[str, tuple[str, ...]]:
    with BRAND_FILE.open(encoding="utf-8", newline="") as file:
        return {row["brand"]: tuple(row["ingredients"].split(";")) for row in csv.DictReader(file)}


BRANDS = _read_brands()  # read once, at import
# The longest brand is tried first, so "diovan hct" wins over "diovan". The last part stops
# "claritin" from matching inside an unlisted variant such as "claritin-x".
BRAND = re.compile(
    rf"(?<![a-z0-9-])(?:{'|'.join(map(re.escape, sorted(BRANDS, key=len, reverse=True)))})"
    r"(?![a-z]|-[a-z]\b)"
)


def ingredients(description: str) -> tuple[str, ...]:
    """Return the sorted, unique, lower-case generic names in a drug description.

    An empty tuple means "no generic name found" (blank input, a device, or an unknown
    brand in brackets or in a calendar pack), so the caller can flag the row.
    This function never raises.
    """
    if not isinstance(description, str):
        return ()
    text = LOOSE_HYPHEN.sub(" ", " ".join(description.lower().split()))
    if DEVICES.intersection(text.split()):
        return ()
    names = _generic_names(BRAND.sub(" ", BRAND_IN_BRACKETS.sub(" ", text)))
    if not names:
        names = {name for brand in BRAND.findall(text) for name in BRANDS[brand]}
    return tuple(sorted(names))


def _generic_names(text: str) -> set[str]:
    """Return the names that the grammar finds in a text without brands."""
    text = APPLICATION_NUMBER.sub(" ", text)
    text = VIRUS_STRAIN.sub(" ", text)
    # Mark strengths first, so that the "/" in "MG/ML" is gone before we split on "/".
    text = STRENGTH.sub(" | ", text)
    if CALENDAR_PACK.search(text) and "|" not in text:
        return set()
    # Twice, because a pack item can hold a name that has its own parentheses.
    text = PARENTHESES.sub(r" / \1 / ", PARENTHESES.sub(r" / \1 / ", text))
    names = {_name_of(part) for part in SEPARATOR.split(text)}
    return {name for name in names if _is_generic(name)}


def _name_of(part: str) -> str:
    """Return the first name found between the strength marks of one ingredient."""
    for piece in part.split("|"):
        name = _clean(piece)
        if name:
            return name
    return ""


def _clean(piece: str) -> str:
    """Remove dose-form, qualifier and salt words from the text around a name."""
    piece = BIOLOGIC_SUFFIX.sub("", piece)
    words = [word for raw in piece.split() if (word := raw.strip(",.:;+*-"))]

    # Leading noise: "Extended Release metformin", or the 7 in "7 day nicotine patch".
    while words and (words[0] in FORM_WORDS or words[0].isdecimal()):
        words.pop(0)
    # Trailing noise: everything from the first dose-form word onward.
    for position, word in enumerate(words):
        if word in FORM_WORDS:
            words = words[:position]
            break
    words = _strip_strength_number(words)

    # "Regular Insulin Human" and "insulin, regular, human" are both "insulin regular".
    if "insulin" in words:
        words.remove("insulin")
        words.insert(0, "insulin")
    # The first word stays, as in "human papillomavirus vaccine".
    words = words[:1] + [word for word in words[1:] if word not in QUALIFIERS]

    name = " ".join(_strip_salts(words))
    # "vitamin b 12" and "vitamin b12" are one name.
    return re.sub(r"\b([a-z]) (\d{1,2})$", r"\1\2", name)


def _strip_strength_number(words: list[str]) -> list[str]:
    """Drop a trailing number without a unit, as in "metformin 500", but keep "vitamin b 12"."""
    while len(words) > 1 and re.fullmatch(r"\d[\d.,]*", words[-1]):
        is_vitamin = len(words[-2]) == 1 and len(words[-1]) <= 2
        if is_vitamin or words[-2] in NUMBERED:
            break
        words = words[:-1]
    return words


def _strip_salts(words: list[str]) -> list[str]:
    """Drop trailing salt words, unless the whole name is minerals and salts."""
    removable = SALTS | MINERALS
    if all(word in removable for word in words):
        return words
    while words[-1] in removable:
        words = words[:-1]
    return words


def _is_generic(name: str) -> bool:
    """Reject fragments, inactive pack items, and lone qualifiers."""
    if not re.search(r"[a-z]{3}", name):
        return False
    return name.split()[0] not in INACTIVE and name not in QUALIFIERS
