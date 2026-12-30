"""Exercise the dataset-only price index on two invented Texas households."""

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from medikids_act import pipeline
from medikids_act.assumptions import YEAR


def test_survey_join_reorders_people_and_rejects_duplicate_ids():
    table = pd.DataFrame(
        {
            "person_id": [9, 4],
            "NOW_COV": [1, 2],
            "CAID": 2,
            "MCARE": 2,
            "MIL": 2,
            "CHAMPVA": 2,
        }
    )
    sim = SimpleNamespace(
        dataset={2024: SimpleNamespace(person=table)},
        populations={"person": SimpleNamespace(ids=np.array([4, 9]))},
    )
    assert pipeline.coverage_flags(sim)["uninsured_at_interview"].tolist() == [True, False]
    table["person_id"] = [9, 9]
    with pytest.raises(ValueError, match="one to one"):
        pipeline.coverage_flags(sim)


def test_new_enrollee_keeps_the_projected_baseline_index():
    from policyengine_us import Microsimulation
    from policyengine_us.data.dataset_schema import USSingleYearDataset

    ids = [11, 12, 21, 22]
    people = pd.DataFrame(
        {
            "person_id": ids,
            "person_marital_unit_id": ids,
            "age": [40, 10, 40, 10],
            "parent_1_id": [0, 11, 0, 21],
            "employment_income_before_lsr": [10_000, 0, 150_000, 0],
            "has_esi": [False, False, True, True],
            "takes_up_medicaid_if_eligible": True,
            "NOW_COV": [2, 1, 1, 1],
            "CAID": [2, 1, 2, 2],
            "MCARE": 2,
            "MIL": 2,
            "CHAMPVA": 2,
        }
    )
    groups = {}
    for entity in ("household", "spm_unit", "family", "tax_unit"):
        people[f"person_{entity}_id"] = [1, 1, 2, 2]
        groups[entity] = pd.DataFrame({f"{entity}_id": [1, 2]})
    groups["household"]["household_weight"] = [1.0, 2.0]
    groups["household"]["state_code"] = "TX"
    households = USSingleYearDataset(
        time_period=2024,
        person=people,
        marital_unit=pd.DataFrame({"marital_unit_id": ids}),
        **groups,
    )
    sim = Microsimulation(dataset=households, dataset_end_year=YEAR)
    # Make their raw indexes distinct. Only the first child contributes to
    # the baseline cell mean. Recalculating it on enrollment would reprice both.
    sim.set_input("medicaid_slcsp_cost_index", YEAR, np.array([1.0, 1.0, 1.0, 2.0]))
    survey = pipeline.coverage_flags(sim)
    assert survey["medicaid_last_year"].tolist() == [False, True, False, False]
    index = pipeline.array(sim, "medicaid_slcsp_relative_cost_index")
    assert index[1] == 1 and index[3] == 2
    price = pipeline.array(sim, "medicaid_cost_if_enrolled")
    inputs = pipeline.estimate(sim, survey)
    employer = inputs.set_index(["state", "coverage", "age_group"]).loc[
        ("TX", "employer", "1_to_18")
    ]
    assert employer.cost_per_new_enrollee_esi_kept == pytest.approx(price[3])
    assert employer.cost_per_new_enrollee_esi_dropped == pytest.approx(price[3] / 0.22)
    assert employer.esi_children_with_parent == employer.people > 0
    assert employer.payroll_tax_change > 0
