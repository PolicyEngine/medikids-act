"""Only synthetic households and invented arrays. Never load a dataset in CI."""

import numpy as np
import pytest

from medikids_act import coverage as cov
from medikids_act import pipeline
from medikids_act.inputs import aggregate, allocate, check_shares, credit_loss, wage_parents
from medikids_act.reform import READINGS
from tests.conftest import Y


def test_tax_unit_amounts_are_counted_once():
    unit = np.array([1, 0, 0, 1, 1])
    new = np.array([False, True, True, True, True])
    receives = np.array([True, True, False, True, True])
    amounts = np.array([60.0, 90.0])
    loss = credit_loss(amounts, np.zeros(2), unit, new, receives)
    assert loss.tolist() == [0, 60, 0, 45, 45]
    assert not credit_loss(amounts, amounts, unit, new, receives).any()
    with pytest.raises(ValueError, match="unallocated"):
        allocate(amounts, unit, unit == 1)


def test_weighted_allocation_reconciles_to_the_tax_unit():
    unit = np.array([0, 0, 0, 1])
    recipients = np.array([True, False, True, True])
    people = np.array([2.0, 4.0, 3.0, 0.0])
    units = np.array([4.0, 0.0])
    amounts = np.array([15.0, 8.0])
    result = allocate(amounts, unit, recipients, (people, units))
    assert result[0] == result[2]
    assert result[1] == result[3] == 0
    assert np.dot(result, people) == np.dot(amounts, units)


def test_linked_parent_can_file_separately_and_siblings_share_the_tax_change():
    wages = np.array([10, 20, 0, 0, 0, 0, 0])
    first = np.array([-1, -1, 0, 1, -1, -1, 0])
    second = np.array([-1, -1, 1, 0, 0, -1, 1])
    eligible = np.array([False, False, True, True, True, True, False])
    parents = wage_parents(first, second, wages, eligible)
    assert parents.tolist() == [-1, -1, 1, 1, 0, -1, -1]
    unit = np.array([0, 1, 1, 2, 0, 3, 0])
    amounts = allocate([20, 50, 0, 0], unit[parents], parents >= 0)
    assert amounts.tolist() == [0, 0, 25, 25, 20, 0, 0]


@pytest.mark.parametrize("invalid", [-0.01, 1.01, np.nan, 0.9])
def test_invalid_share_or_missing_outside_match_is_rejected(invalid):
    with pytest.raises(ValueError):
        check_shares({"primary": np.array([invalid])}, np.array([True]))


def test_age_boundaries_conserve_people_and_national_means_weight_enrollees():
    age = np.array([0, 1, 18, 19, 25, 26])
    weight = np.arange(1, 7, dtype=float)
    zero = np.zeros(age.size)
    new = (age < 26) & (age != 0)
    cost = np.arange(1, 7, dtype=float) * 100
    result = aggregate(
        age=age,
        state=np.array(["CA", "CA", "TX", "CA", "TX", "TX"]),
        weight=weight,
        coverage=np.where(new, cov.Coverage.EMPLOYER, cov.Coverage.MEDICAID),
        outside=new,
        new=new,
        cost=cost,
        dropped=cost,
        shares={reading: np.where(new, 1, 0.5) for reading in READINGS},
        ptc=zero,
        esi=new,
        wage_child=new,
        income_tax=zero,
        payroll_tax=zero,
    )
    national = result[result.state == "US"]
    assert national.people.sum() == result[result.state != "US"].people.sum() == 15
    assert national.groupby("age_group").people.sum().to_dict() == {
        "under_1": 1,
        "1_to_18": 5,
        "19_to_25": 9,
    }
    assert national.new_enrollees.sum() == national.outside_2025_plan.sum() == 14
    employer = national[national.coverage == "employer"].set_index("age_group")
    assert employer.loc["1_to_18", "cost_per_new_enrollee_esi_kept"] == (2 * 200 + 3 * 300) / 5
    assert np.isnan(employer.loc["under_1", "cost_per_new_enrollee_esi_kept"])
    for reading in READINGS:
        assert employer.loc["19_to_25", f"federal_share_{reading}"] == 1


def test_zero_reform_gives_zero_change(engine):
    from policyengine_core.reforms import Reform

    class NoChange(Reform):
        def apply(self):
            pass

    sim = engine.sim
    with pipeline.experiment(sim, "no_change", NoChange) as same:
        for name in ("medicaid_enrolled", "medicaid_cost", "medicaid_federal_cost"):
            np.testing.assert_array_equal(pipeline.array(sim, name), pipeline.array(same, name))
        np.testing.assert_array_equal(
            pipeline.array(sim, "used_aca_ptc", "tax_unit"),
            pipeline.array(same, "used_aca_ptc", "tax_unit"),
        )
        np.testing.assert_array_equal(pipeline.federal_taxes(sim), pipeline.federal_taxes(same))
    unit = sim.populations["tax_unit"].members_entity_id
    eligible = engine.all_people("has_esi") & (engine.all_people("age") < 26)
    weights = np.ones(unit.size), np.ones(sim.populations["tax_unit"].count)
    child, income, payroll = pipeline.wage_changes(sim, unit, eligible, weights, increment=0)
    assert child.any() and not income.any() and not payroll.any()


def test_pipeline_on_synthetic_families(engine):
    sim = engine.sim
    n = len(engine.order)
    sim.set_input("household_weight", Y, np.ones(sim.populations["household"].count))
    survey = {name: np.zeros(n, dtype=bool) for name in cov.SURVEY_INPUTS}
    survey["interview_items_present"][:] = True
    result = pipeline.estimate(sim, survey)
    us = result[result.state == "US"]
    young = engine.all_people("age") < 26
    assert us.people.sum() == young.sum()
    assert us.new_enrollees.sum() == (young & ~engine.all_people("medicaid_enrolled")).sum()
    assert us.ptc_loss.sum() > 0
    assert us.esi_children_with_parent.sum() == 4  # two siblings in each copy
    employer = us[(us.coverage == "employer") & (us.people > 0)]
    assert (employer.income_tax_change > 0).all()
    assert (employer.payroll_tax_change > 0).all()
    assert (employer.new_cost_esi_dropped > 0).all()
    np.testing.assert_allclose(
        employer.new_cost_esi_kept, 0.22 * employer.new_cost_esi_dropped, rtol=1e-6
    )


def test_ci_cannot_start_a_national_run(monkeypatch):
    monkeypatch.setenv("CI", "true")
    with pytest.raises(SystemExit, match="cannot run in CI"):
        pipeline.main()
