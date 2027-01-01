"""Exercise the dataset-only price index on two invented Texas households."""

import json
import subprocess
import sys
from contextlib import nullcontext
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from medikids_act import coverage, pipeline
from medikids_act.assumptions import YEAR


def test_memory_guard_reports_its_scope(monkeypatch, capsys):
    monkeypatch.setenv("MEDIKIDS_MAX_RSS_GB", "1")
    monkeypatch.setattr(pipeline, "peak_gb", lambda: 2)
    monkeypatch.setattr(pipeline.threading.Thread, "start", lambda thread: thread.run())
    monkeypatch.setattr(pipeline.os, "_exit", sys.exit)
    with pytest.raises(SystemExit) as stop:
        pipeline.guard_memory()
    assert stop.value.code == 86
    message = capsys.readouterr().out.lower()
    assert "rss" in message and "process" in message and "compressed" in message


@pytest.mark.parametrize("damage", ["method", "encrypted", "npy", "truncated"])
def test_unreadable_stage_is_reported_and_discarded(tmp_path, monkeypatch, capsys, damage):
    monkeypatch.setenv("MEDIKIDS_RESULTS", str(tmp_path))
    path = tmp_path / "stage_dropped.npz"
    pipeline.save_stage("dropped", {"price": np.ones(2)}, "a")
    data = bytearray(path.read_bytes())
    if damage == "npy":
        with path.open("wb") as file:
            np.save(file, np.zeros(2))
    elif damage == "truncated":
        path.write_bytes(data[:100])
    else:
        # Corrupt the price member, leaving the stamp readable.
        central = data.rindex(b"PK\x01\x02")
        if damage == "method":
            data[central + 10] = 99
        else:
            data[central + 8] |= 1
        path.write_bytes(data)
    assert pipeline.load_stage("dropped", "a") is None
    assert "dropped: saved file" in capsys.readouterr().out


def test_stamp_tracks_each_input_and_the_stage(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDIKIDS_RESULTS", str(tmp_path))
    spec = SimpleNamespace(source_uri="synthetic", sha256="abc")
    monkeypatch.setattr(pipeline, "code_version", lambda: "1234567")
    monkeypatch.setattr(pipeline.metadata, "version", lambda name: "1.0")

    def stamp(name="dropped"):
        pipeline.save_stage(name, {}, pipeline.run_stamp(spec))
        with np.load(tmp_path / f"stage_{name}.npz") as saved:
            return str(saved["stamp"])

    original = stamp()
    assert stamp() == original
    spec.sha256 = "def"
    assert stamp() != original
    spec.sha256 = "abc"
    with monkeypatch.context() as patch:
        patch.setattr(pipeline, "code_version", lambda: "7654321")
        assert stamp() != original
    with monkeypatch.context() as patch:
        patch.setattr(
            pipeline.metadata, "version", lambda name: "1.1" if name == "numpy" else "1.0"
        )
        assert stamp() != original
    assert stamp("everyone") != original


@pytest.fixture
def stages():
    # One child with a parent and two older people filing separately.
    flags = np.zeros(4, bool)
    return {
        "survey": {name: flags for name in coverage.SURVEY_INPUTS},
        "lookback": {
            "medikids_lookback_eligible": ~flags,
            "medikids_lookback_adult_group": flags,
            "skipped": np.array(["example"]),
        },
        "current_law": {
            **dict.fromkeys(coverage.ENGINE_INPUTS, flags),
            "age": np.array([10, 40, 50, 60]),
            "state": np.array(["TX", "TX", "UT", "UT"]),
            "tax_unit": np.array([0, 0, 1, 2]),
            "household": np.array([0, 0, 1, 2]),
            "person_weight": np.array([2, 2, 3, 4]),
            "tax_unit_weight": np.array([2, 3, 4]),
            "used_aca_ptc": np.array([30, 15, 5]),
            "income": np.zeros(3),
            "payroll": np.zeros(3),
            "medicaid_cost_if_enrolled": np.ones(4),
            pipeline.PARENT_RULE: np.array([True, False, False, True]),
        },
        "everyone": {
            "cost": np.ones(4),
            "after": np.array([20, 10, 7]),
            "enrolled": np.array([True, False, True, False]),
            "share_primary": np.full(4, 0.5),
            "share_strict_v5": np.full(4, 0.5),
            "share_adult_group_100": np.full(4, 0.5),
            "share_adult_group_regular": np.full(4, 0.5),
        },
        "parents": {
            "gains": np.array([False, True, False, False]),
            "other_changes": flags,
            "cost": np.ones(4),
            "federal_cost": np.full(4, 0.5),
            "after": np.array([16, 10, 7]),
        },
        "dropped": {"price": np.ones(4)},
        "raised": {"wage_child": flags, "income_tax": np.zeros(4), "payroll_tax": np.zeros(4)},
    }


def test_parent_rule_only_counts_gains_over_the_frozen_bill(monkeypatch, stages):
    bill = {
        "medicaid_enrolled": np.array([True, True, True, False]),
        pipeline.PARENT_RULE: np.ones(4, bool),
        "medicaid_cost": np.ones(4),
        "medicaid_federal_share": np.full(4, 0.5),
        "used_aca_ptc": np.array([16, 10, 7]),
    }
    monkeypatch.setattr(pipeline, "experiment", lambda *args: nullcontext(bill))
    monkeypatch.setattr(pipeline, "bill_inputs", lambda *args: None)
    monkeypatch.setattr(pipeline, "array", lambda sim, name, *args: sim[name])
    result = pipeline.parents(None, stages)
    assert result["gains"].tolist() == [False, True, False, False]
    assert not result["other_changes"].any()
    assert result["cost"].tolist() == [0, 1, 0, 0]


@pytest.mark.parametrize(
    "stage", ["survey", "lookback", "current_law", "everyone", "parents", "dropped", "raised"]
)
def test_incomplete_or_misshapen_stage_is_rejected(tmp_path, monkeypatch, stages, stage):
    monkeypatch.setenv("MEDIKIDS_RESULTS", str(tmp_path))
    arrays = stages[stage].copy()
    key = next(iter(arrays))
    arrays[key] = arrays[key][:, None]
    pipeline.save_stage(stage, arrays, "a")
    assert pipeline.load_stage(stage, "a") is None
    del arrays[key]
    pipeline.save_stage(stage, arrays, "a")
    assert pipeline.load_stage(stage, "a") is None


@pytest.mark.parametrize(
    "key",
    ["share_primary", "share_strict_v5", "share_adult_group_100", "share_adult_group_regular"],
)
def test_every_match_reading_is_required(tmp_path, monkeypatch, stages, key):
    monkeypatch.setenv("MEDIKIDS_RESULTS", str(tmp_path))
    arrays = stages["everyone"]
    arrays.pop(key)
    pipeline.save_stage("everyone", arrays, "a")
    assert pipeline.load_stage("everyone", "a") is None
    stages["everyone"]["after"] = stages["current_law"]["used_aca_ptc"]
    with pytest.raises(ValueError, match="share"):
        pipeline.combine(stages)


@pytest.mark.parametrize("key", ["after", "cost", "share_primary"])
def test_stage_lengths_match_prior_stages(tmp_path, monkeypatch, stages, key):
    monkeypatch.setenv("MEDIKIDS_RESULTS", str(tmp_path))
    arrays = stages.pop("everyone")
    arrays[key] = arrays[key][:-1]
    pipeline.save_stage("everyone", arrays, "a")
    assert pipeline.load_stage("everyone", "a", stages) is None


@pytest.mark.parametrize(
    ("stage", "key", "value"),
    [
        ("parents", "gains", np.array([0, 1, 0, 0], dtype=np.int8)),
        ("parents", "federal_cost", np.array([0, np.nan, 0, 0])),
        ("current_law", "used_aca_ptc", np.array([30, np.inf, 5])),
        ("dropped", "price", np.ones(4, bool)),
        ("parents", "cost", np.array(["0", "1", "0", "0"])),
        ("parents", "federal_cost", np.array([0, complex(np.nan), 0, 0])),
    ],
)
def test_masks_must_be_boolean_and_amounts_finite(tmp_path, monkeypatch, stages, stage, key, value):
    monkeypatch.setenv("MEDIKIDS_RESULTS", str(tmp_path))
    pipeline.save_stage(stage, stages[stage], "a")
    assert pipeline.load_stage(stage, "a") is not None
    pipeline.save_stage(stage, stages[stage] | {key: value}, "a")
    assert pipeline.load_stage(stage, "a") is None


def test_a_new_stage_of_another_size_says_to_start_again(stages):
    survey = {key: value[:3] for key, value in stages["survey"].items()}
    with pytest.raises(ValueError, match=r"people.* delete the stage_\*\.npz files"):
        pipeline.validate_stage("lookback", stages["lookback"], {"survey": survey})


def test_a_child_already_on_medicaid_leaves_the_credit_change_to_the_record(stages):
    stages["current_law"]["medicaid_enrolled"] = np.array([True, False, False, False])
    record = {}
    table = pipeline.combine(stages, record)
    assert table[table.state == "US"].ptc_loss.sum() == 0
    assert record["unassigned_ptc_loss"] == (30 - 20) * 2 + (15 - 10) * 3 + (5 - 7) * 4


def test_a_credit_total_that_is_off_by_dollars_is_rejected(monkeypatch, stages):
    whole = pipeline.aggregate

    def off(**arguments):
        table = whole(**arguments)
        table["ptc_loss"] += np.where(table.state == "US", 100 / (table.state == "US").sum(), 0)
        return table

    pipeline.combine(stages)
    monkeypatch.setattr(pipeline, "aggregate", off)
    stages["current_law"]["tax_unit_weight"] = np.array([2, 3, 4]) * 1e8
    stages["current_law"]["person_weight"] = np.array([2, 2, 3, 4]) * 1e8
    with pytest.raises(ValueError, match="balance"):
        pipeline.combine(stages)


def test_saved_share_is_checked_before_reuse(tmp_path, monkeypatch, stages):
    monkeypatch.setenv("MEDIKIDS_RESULTS", str(tmp_path))
    arrays = stages.pop("everyone")
    arrays["share_adult_group_regular"][0] = np.nan
    pipeline.save_stage("everyone", arrays, "a")
    assert pipeline.load_stage("everyone", "a", stages) is None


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
        arrays = stage(project(), done)
        if name == "lookback":
            arrays["skipped"] = np.array([], dtype=str)
        pipeline.save_stage(name, arrays, "stamp")
        done[name] = pipeline.load_stage(name, "stamp", done)
        done[name].pop("skipped", None)
    pd.testing.assert_frame_equal(pipeline.combine(done), inputs, check_exact=True)


def test_saved_stages_need_the_same_committed_code_and_data(tmp_path, monkeypatch, stages):
    monkeypatch.setenv("MEDIKIDS_RESULTS", str(tmp_path))
    arrays = stages["current_law"]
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


def test_a_restart_skips_saved_stages_and_a_failed_stage_stops_the_run(
    tmp_path, monkeypatch, stages
):
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("MEDIKIDS_RESULTS", str(tmp_path))
    monkeypatch.setattr(pipeline, "certified_dataset", lambda: None)
    monkeypatch.setattr(pipeline, "run_stamp", lambda spec: "{}")
    ran, fail = [], ["everyone"]

    def run(command, check):
        name = command[-1]
        ran.append(name)
        if name in fail:
            raise subprocess.CalledProcessError(86, command)
        pipeline.save_stage(name, stages[name], "{}")
        if name == "parents" and ran.count(name) == 1:
            (tmp_path / "stage_parents.npz").write_bytes(b"truncated")

    monkeypatch.setattr(pipeline.subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError):
        pipeline.main()
    assert ran == ["survey", "lookback", "current_law", "everyone"]
    assert not (tmp_path / "medikids_inputs.csv").exists()
    (tmp_path / "stage_survey.npz").write_bytes(b"truncated")
    ran.clear()
    fail.clear()
    pipeline.main()
    assert ran == ["survey", "everyone", "parents", "parents", "dropped", "raised"]
    record = json.loads((tmp_path / "medikids_run.json").read_text())
    inputs = pd.read_csv(tmp_path / "medikids_inputs.csv")
    parents = pd.read_csv(tmp_path / "medikids_parents.csv")
    main = inputs[inputs.state == "US"].ptc_loss.sum()
    further = parents.set_index("state").loc["US", "further_ptc_loss"]
    remainder = record["unassigned_ptc_loss"]
    assert main == (30 - 20) * 2
    assert further == (20 - 16) * 2
    assert remainder == (15 - 10) * 3 + (5 - 7) * 4
    assert main + further + remainder == (30 - 16) * 2 + 5 * 3 - 2 * 4


def test_a_stage_that_never_reads_back_stops_after_two_tries(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDIKIDS_RESULTS", str(tmp_path))
    monkeypatch.setattr(pipeline, "certified_dataset", lambda: None)
    monkeypatch.setattr(pipeline, "run_stamp", lambda spec: "{}")
    ran = []

    def run(command, check):
        ran.append(command[-1])
        (tmp_path / "stage_survey.npz").write_bytes(b"truncated")

    monkeypatch.setattr(pipeline.subprocess, "run", run)
    with pytest.raises(SystemExit, match=r"survey .* delete the stage_\*\.npz files"):
        pipeline.load_or_run_stage("survey", "{}", {})
    assert ran == ["survey", "survey"]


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
    older = [0, 2]
    np.testing.assert_array_equal(
        done["everyone"]["enrolled"][older], done["current_law"]["medicaid_enrolled"][older]
    )
    assert not done["parents"]["other_changes"].any()
    inputs = pipeline.combine(done)
    weight = done["current_law"]["person_weight"]
    assert inputs[inputs.state == "US"].new_enrollees.sum() == pytest.approx(
        weight[[1, 3, 4]].sum()
    )
    table = pipeline.parent_table(done).set_index("state")
    assert table.loc["US"].equals(table.loc["UT"])
    assert table.loc["US", "older_changes_in_main_case"] == 0
    assert table.loc["US", "parents_gaining"] == pytest.approx(weight[0])
    assert 0 < table.loc["US", "federal_cost"] < table.loc["US", "medicaid_cost"]
