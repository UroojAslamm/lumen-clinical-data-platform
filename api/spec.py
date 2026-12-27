"""The shape of a cohort query. Anything that does not fit is refused before SQL is built."""

from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

Title = Annotated[str, Field(max_length=120, pattern=r"^[A-Za-z0-9 .,:()+%/-]*$")]
Code = Annotated[str, Field(max_length=20, pattern=r"^[A-Za-z0-9][A-Za-z0-9-]*$")]
Ingredient = Annotated[str, Field(max_length=100, pattern=r"^[a-z0-9][a-z0-9 .,()'+/-]*$")]


def _number_to_decimal(value: Any) -> Decimal:
    """Accept numbers only. Going through text keeps 5.7 exactly 5.7."""
    if isinstance(value, bool) or not isinstance(value, int | float | Decimal):
        raise ValueError("must be a number")
    return Decimal(str(value))


# The limits match the DECIMAL(18,6) column, so no value is ever rounded.
LabValue = Annotated[
    Decimal,
    BeforeValidator(_number_to_decimal),
    Field(allow_inf_nan=False, max_digits=18, decimal_places=6),
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)


class Diagnosis(StrictModel):
    code: Code


class Drug(StrictModel):
    ingredient: Ingredient
    form: Literal["any", "single_ingredient"] = "any"


class Lab(StrictModel):
    code: Code
    op: Literal[">", ">=", "<", "<="]
    value: LabValue
    when: Literal["any", "after_first_drug", "same_day_or_after_first_drug"] = "any"


class CohortSpec(StrictModel):
    title: Title = ""
    diagnosis: Diagnosis | None = None
    drug: Drug | None = None
    # Release ages are capped at 90, so a higher limit could not be answered correctly.
    min_age_at_drug_start: Annotated[int, Field(ge=0, le=90)] | None = None
    lab: Lab | None = None

    @model_validator(mode="after")
    def _conditions_make_sense(self) -> "CohortSpec":
        if self.diagnosis is None and self.drug is None and self.lab is None:
            raise ValueError("at least one of diagnosis, drug and lab is required")
        if self.drug is None and self.min_age_at_drug_start is not None:
            raise ValueError("min_age_at_drug_start requires drug")
        if self.drug is None and self.lab is not None and self.lab.when != "any":
            raise ValueError("this lab timing requires drug")
        return self


def load_spec(path: Path) -> CohortSpec:
    """Read a query from a YAML or JSON file. JSON is valid YAML, so one parser is enough."""
    return CohortSpec.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
