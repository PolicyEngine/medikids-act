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
    loss, remainder = credit_loss(amounts, np.zeros(2), unit, new, receives)
    assert loss.tolist() == [0, 60, 0, 45, 45]
    assert remainder == 0
    unchanged, remainder = credit_loss(amounts, amounts, unit, new, receives)
    assert not unchanged.any() and remainder == 0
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


def test_credit_falls_back_to_new_enrollees_without_flags():
    unit = np.array([0, 0, 0])
    new = np.array([False, True, True])
    weights = np.array([1, 2, 3]), np.array([4])
    loss, remainder = credit_loss(
        np.array([25]), np.array([10]), unit, new, np.zeros(3, bool), weights
    )
    # The siblings share (25 - 10) * 4 over 2 + 3 people.
    assert loss.tolist() == [0, 12, 12]
    assert remainder == 0


def test_a_unit_without_new_enrollees_goes_to_the_remainder():
    # Unit 0 has a new enrollee. Unit 1's child already has Medicaid. Unit 2 has only older people.
    unit = np.array([0, 1, 2])
    new = np.array([True, False, False])
    weights = np.array([1, 2, 3]), np.array([1, 2, 3])
    loss, remainder = credit_loss(
        np.array([30, 25, 5]), np.array([20, 15, 7]), unit, new, new, weights
    )
    assert loss.tolist() == [10, 0, 0]
    assert remainder == (25 - 15) * 2 + (5 - 7) * 3


def test_federal_payroll_counts_each_part_once(monkeypatch):
    parts = {
        "employee_social_security_tax": 1,
        "employer_social_security_tax": 10,
        "employee_medicare_tax": 100,
        "employer_medicare_tax": 1_000,
        "additional_medicare_tax": 10_000,
        "employer_federal_unemployment_tax": 100_000,
        "self_employment_tax": 1_000_000,
        "income_tax": 7,
    }
    monkeypatch.setattr(pipeline, "array", lambda sim, name, *args: np.array([parts[name]]))
    income, payroll = pipeline.federal_taxes(None)
    assert income.tolist() == [7] and payroll.tolist() == [1_111_111]


def test_first_parent_wins_equal_wages():
    first = np.array([-1, -1, 1, 0])
    second = np.array([-1, -1, 0, 1])
    wages = np.array([30_000, 30_000, 0, 0])
    assert wage_parents(first, second, wages, first >= 0).tolist() == [-1, -1, 1, 0]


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
    shares = {reading: np.ones(1) for reading in READINGS}
    shares["primary"][0] = invalid
    with pytest.raises(ValueError, match="primary"):
        check_shares(shares, np.array([True]))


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


def test_siblings_raise_wages_together_and_share_each_payroll_change(engine, monkeypatch):
    # The two copies cross the FUTA and Social Security caps respectively.
    parents = [
        i
        for i, name in enumerate(engine.order)
        if name.startswith("tx_esi") and name.endswith(".parent")
    ]
    unit = engine.sim.populations["tax_unit"].members_entity_id
    weights = np.ones(unit.size), np.ones(engine.sim.populations["tax_unit"].count)
    eligible = engine.all_people("has_esi") & (engine.all_people("age") < 26)
    wages = engine.all_people("employment_income").copy()
    wages[parents] = [6_000, 213_200]
    earnings = np.zeros(unit.size)
    earnings[parents[1]] = 10_000
    # Only 1,000 fits below the 214,200 cap. Wages displace that much
    # self-employment income, with no change to its Medicare tax.
    expected = {
        "employee_social_security_tax": [2_000 * 0.062, 1_000 * 0.062],
        "employer_social_security_tax": [2_000 * 0.062, 1_000 * 0.062],
        "employee_medicare_tax": [2_000 * 0.0145, 2_000 * 0.0145],
        "employer_medicare_tax": [2_000 * 0.0145, 2_000 * 0.0145],
        "additional_medicare_tax": [0, 2_000 * 0.009],
        "employer_federal_unemployment_tax": [1_000 * 0.006, 0],
        "self_employment_tax": [0, -1_000 * 0.124],
    }
    taxes = pipeline.federal_taxes
    observations = []

    def observe(sim):
        components = {
            name: pipeline.array(sim, name, "tax_unit")[unit[parents]] for name in expected
        }
        observations.append((pipeline.array(sim, "employment_income")[parents], components))
        return taxes(sim)

    monkeypatch.setattr(pipeline, "federal_taxes", observe)
    with pipeline.experiment(engine.sim, "caps") as sim:
        sim.set_input("employment_income", Y, wages)
        sim.set_input("self_employment_income", Y, earnings)
        child, _, payroll = pipeline.wage_changes(sim, unit, eligible, weights)
    (before, old), (after, raised) = observations
    np.testing.assert_array_equal(after - before, [2_000, 2_000])
    for name, change in expected.items():
        np.testing.assert_allclose(raised[name] - old[name], change, atol=0.01, err_msg=name)
    np.testing.assert_allclose(payroll[child], [312 / 2, 312 / 2, 76 / 2, 76 / 2], atol=0.01)


def test_selected_premium_caps_the_credit_in_both_cases(engine):
    count = engine.sim.populations["tax_unit"].count
    credit = np.where(np.arange(count) % 2, 80.0, 20.0)
    with pipeline.experiment(engine.sim, "premium_cap") as sim:
        sim.set_input("aca_ptc", Y, credit)
        sim.set_input("aca_ptc_coverage_family_premium", Y, np.full(count, 30.0))
        base = pipeline.current_law(sim, {})
        bill = pipeline.everyone(sim, {"current_law": base, "lookback": pipeline.lookback(sim)})
    # A premium of 30 cuts a credit of 80 and leaves a credit of 20 alone.
    used = np.where(np.arange(count) % 2, 30, 20)
    np.testing.assert_array_equal(base["used_aca_ptc"], used)
    np.testing.assert_array_equal(bill["after"], used)


def test_medicare_and_long_term_care_prices_ignore_employer_coverage(engine):
    people = ["tx_esi.child", "tx_esi.infant", "tx_chip.young", "tx_marketplace.child"]
    indices = [engine.order.index(name) for name in people]
    esi = np.zeros(len(engine.order), bool)
    esi[indices] = True
    medicare = np.zeros_like(esi)
    medicare[indices[0]] = True
    groups = np.full(esi.size, "CHILD", dtype="U10")
    groups[indices[1:3]] = ["LTSS", "HCBS_LTSS"]
    with pipeline.experiment(engine.sim, "exceptions") as sim:
        sim.set_input("has_esi", Y, esi)
        sim.set_input("medicare_enrolled", Y, medicare)
        sim.set_input("medicaid_cost_group", Y, groups)
        p = sim.tax_benefit_system.parameters(
            f"{Y}-01-01"
        ).calibration.gov.hhs.medicaid.per_enrollee
        ratio = p.total.TX / p.national.total
        dual = p.medicare_dual_non_ltss
        exceptions = [
            dual.medicare_premiums + ratio * dual.acute_wraparound,
            ratio * p.institutional_ltss,
            ratio * p.hcbs_ltss,
        ]
        kept = pipeline.array(sim, "medicaid_cost_if_enrolled")[indices]
        dropped = pipeline.dropped_prices(sim, esi, esi)[indices]
        np.testing.assert_allclose(kept, [*exceptions, 0.22 * p.child.TX], rtol=1e-6)
        np.testing.assert_allclose(dropped, [*exceptions, p.child.TX], rtol=1e-6)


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
