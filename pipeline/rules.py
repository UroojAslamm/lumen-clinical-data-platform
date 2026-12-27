"""Every cleaning rule, in one place: what happens to the row, and the reason that is logged.

Reasons are fixed sentences. They never contain a value from the data.

rejected: the row is unusable and is left out.
removed:  the row adds nothing and is left out.
repaired: the row is kept with a corrected field.
flagged:  the row is kept unchanged, and a reader should know about it.
"""

RULES = {
    # Any file
    "malformed_row": ("rejected", "The row does not have the same number of fields as the header."),
    "exact_duplicate": ("removed", "An identical row appears earlier in the file."),
    "missing_required": ("rejected", "The patient, code or start date is blank."),
    "bad_date": ("rejected", "The date is not a real calendar date in YYYY-MM-DD form."),
    "future_date": ("rejected", "The date is later than the day of the run."),
    # Patients
    "conflicting_patient": ("rejected", "An earlier valid row already describes this patient ID."),
    "bad_death_date": ("repaired", "The death date is impossible, so it was cleared."),
    # Conditions, medications and observations
    "unknown_patient": ("rejected", "The patient ID is not in any readable row of patients.csv."),
    "patient_rejected": ("rejected", "The patient is in patients.csv, but that row was rejected."),
    "before_birth": ("rejected", "The event is dated before the patient was born."),
    "after_death": ("flagged", "The event is dated after the patient died."),
    "same_key_different_value": (
        "flagged",
        "Another row has the same patient, time and code but different content. Both are kept.",
    ),
    # Conditions and medications
    "bad_stop_date": ("repaired", "The stop date is not a real calendar date, so it was cleared."),
    "stop_before_start": ("repaired", "The stop date is before the start, so it was cleared."),
    "future_stop": ("flagged", "The stop date is later than the day of the run."),
    # Medications
    "no_generic_name": ("flagged", "The drug name gives a brand but no generic ingredient."),
    # Observations
    "signal_payload": ("removed", "The value is an image or a waveform, not a result to count."),
    "withheld_result": (
        "removed",
        "A quality-of-life score that can reveal the exact age, or a very private fact. "
        "See withheld_tests.csv.",
    ),
    "blank_value": ("flagged", "The result is blank, so it cannot match any lab question."),
    "not_a_number": ("flagged", "The result is marked numeric but is not a number. Kept as text."),
    "unknown_unit": ("rejected", "There is no documented conversion for this test and unit."),
    "unit_not_in_table": (
        "flagged",
        "The test is not in our unit table. Its most common unit in the file is the standard.",
    ),
    "unit_converted": ("repaired", "The value was converted to the standard unit for the test."),
    "unit_spelling": ("repaired", "The unit was written differently. The value is unchanged."),
    "unit_mislabelled": ("repaired", "The unit label contradicts the value and was corrected."),
    "impossible_value": ("rejected", "The value is not physically possible in its unit."),
    "unusual_value": ("flagged", "The value is possible but unusual."),
}
