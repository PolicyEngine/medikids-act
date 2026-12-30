"""Exercise the dataset-only price index on two invented Texas households."""

import subprocess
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


def test_new_enrollee_keeps_the_projected_baseline_index(tmp_path, monkeypatch):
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

    def project():
        sim = Microsimulation(dataset=households, dataset_end_year=YEAR)
        # Make their raw indexes distinct. Only the first child contributes to
        # the baseline cell mean. Recalculating it on enrollment would reprice both.
        sim.set_input("medicaid_slcsp_cost_index", YEAR, np.array([1.0, 1.0, 1.0, 2.0]))
        return sim

    sim = project()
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

    # A national run gives each stage a new simulation and passes saved arrays.
    monkeypatch.setenv("MEDIKIDS_RESULTS", str(tmp_path))
    done = {}
    for name, stage in pipeline.STAGES.items():
        pipeline.save_stage(name, stage(project(), done), "stamp")
        done[name] = pipeline.load_stage(name, "stamp")
    pd.testing.assert_frame_equal(pipeline.combine(done), inputs, check_exact=True)


def test_saved_stages_need_the_same_committed_code_and_data(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDIKIDS_RESULTS", str(tmp_path))
    arrays = {"enrolled": np.array([True, False]), "state": np.array(["CA", "TX"])}
    assert pipeline.load_stage("current_law", "a") is None
    pipeline.save_stage("current_law", arrays, "a")
    saved = pipeline.load_stage("current_law", "a")
    assert saved.keys() == arrays.keys()
    assert all(np.array_equal(saved[key], arrays[key]) for key in arrays)
    assert pipeline.load_stage("current_law", "b") is None
    assert [path.name for path in tmp_path.iterdir()] == ["stage_current_law.npz"]
    pipeline.save_stage("current_law", arrays, "a+uncommitted")
    assert pipeline.load_stage("current_law", "a+uncommitted") is None
    pipeline.save_stage("current_law", arrays, "a")
    path = tmp_path / "stage_current_law.npz"
    path.write_bytes(path.read_bytes()[:200])
    assert pipeline.load_stage("current_law", "a") is None


def test_an_unknown_code_version_stops_the_run(monkeypatch):
    for broken in ("rev-parse", "status"):

        def run(command, broken=broken, **kwargs):
            return SimpleNamespace(returncode=int(broken in command), stdout="abc\n")

        monkeypatch.setattr(pipeline.subprocess, "run", run)
        with pytest.raises(SystemExit, match="code version is unknown"):
            pipeline.code_version()


def test_a_restart_skips_saved_stages_and_a_failed_stage_stops_the_run(tmp_path, monkeypatch):
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("MEDIKIDS_RESULTS", str(tmp_path))
    monkeypatch.setattr(pipeline, "certified_dataset", lambda: None)
    monkeypatch.setattr(pipeline, "run_stamp", lambda spec: "{}")
    monkeypatch.setattr(pipeline, "combine", lambda done: pd.DataFrame({"stages": [len(done)]}))
    monkeypatch.setattr(pipeline, "parent_table", lambda done: pd.DataFrame({"state": ["US"]}))
    ran, fail = [], ["everyone"]

    def run(command, check):
        name = command[-1]
        ran.append(name)
        if name in fail:
            raise subprocess.CalledProcessError(86, command)
        pipeline.save_stage(name, {"skipped": np.array(["x"])}, "{}")

    monkeypatch.setattr(pipeline.subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError):
        pipeline.main()
    assert ran == ["survey", "lookback", "current_law", "everyone"]
    assert not (tmp_path / "medikids_inputs.csv").exists()
    ran.clear()
    fail.clear()
    pipeline.main()
    assert ran == ["everyone", "parents", "dropped", "raised"]
    assert (tmp_path / "medikids_inputs.csv").exists()


def test_covering_a_child_can_admit_the_parent_and_is_counted_apart():
    from policyengine_us import Microsimulation
    from policyengine_us.data.dataset_schema import USSingleYearDataset

    # Utah covers low-income adults, and does not cover undocumented children. Neither
    # does Virginia, whose 24-year-old was in the parent group under the 2025 plan.
    ids = [11, 12, 21, 31, 32]
    people = pd.DataFrame(
        {
            "person_id": ids,
            "person_marital_unit_id": ids,
            "age": [45, 10, 45, 24, 3],
            "parent_1_id": [0, 11, 0, 0, 31],
            "employment_income_before_lsr": [20_000, 0, 12_000, 7_500, 0],
            "immigration_status_str": [
                "CITIZEN",
                "UNDOCUMENTED",
                "CITIZEN",
                "CITIZEN",
                "UNDOCUMENTED",
            ],
            "takes_up_medicaid_if_eligible": True,
            "NOW_COV": 2,
            "CAID": 2,
            "MCARE": 2,
            "MIL": 2,
            "CHAMPVA": 2,
        }
    )
    groups = {}
    for entity in ("household", "spm_unit", "family", "tax_unit"):
        people[f"person_{entity}_id"] = [1, 1, 2, 3, 3]
        groups[entity] = pd.DataFrame({f"{entity}_id": [1, 2, 3]})
    groups["household"]["household_weight"] = [10.0, 5.0, 4.0]
    groups["household"]["state_code"] = ["UT", "UT", "VA"]
    data = USSingleYearDataset(
        time_period=2024,
        person=people,
        marital_unit=pd.DataFrame({"marital_unit_id": ids}),
        **groups,
    )
    sim = Microsimulation(dataset=data, dataset_end_year=YEAR)
    done = pipeline.run_stages(sim, pipeline.coverage_flags(sim))
    assert done["current_law"][pipeline.PARENT_RULE].tolist() == [False, True, True, False, True]
    assert done["parents"]["gains"].tolist() == [True, False, False, False, False]
    # The young parent counts as an adult-group member, as when the child is covered.
    assert done["everyone"]["share_primary"][3] == pytest.approx(0.9)
    assert not done["everyone"]["older"].any() and not done["parents"]["other_changes"].any()
    inputs = pipeline.combine(done)
    weight = done["current_law"]["person_weight"]
    assert inputs[inputs.state == "US"].new_enrollees.sum() == pytest.approx(
        weight[[1, 3, 4]].sum()
    )
    table = pipeline.parent_table(done).set_index("state")
    assert table.loc["US"].equals(table.loc["UT"])
    assert table.loc["US", "parents_gaining"] == pytest.approx(weight[0])
    assert 0 < table.loc["US", "federal_cost"] < table.loc["US", "medicaid_cost"]
