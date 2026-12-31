"""Compute the amounts attributable to each child, then aggregate with person weights."""

from __future__ import annotations

import numpy as np
import pandas as pd

from medikids_act import assumptions as A
from medikids_act.coverage import Coverage

AGE_GROUPS = ("under_1", "1_to_18", "19_to_25")


def wage_parents(first, second, wages, eligible):
    """Pick one linked parent per eligible child. Higher wages win, then the first link."""
    prefer_second = (second >= 0) & ((first < 0) | (wages[second] > wages[first]))
    return np.where(eligible, np.where(prefer_second, second, first), -1)


def allocate(amount, unit, recipients, weights=None):
    """Split a tax-unit amount equally among the selected people assigned to it.

    For the wage experiment, unit is the *parent's* tax unit, even if a child
    files separately. A unit with no recipients cannot contribute a change.
    """
    amount = np.asarray(amount, dtype=float)
    # The default engine weights coincide within a household. When supplied
    # weights differ, divide the weighted change by the recipient population.
    target = unit[recipients]
    selected_weight = None
    if weights is not None:
        person_weight, unit_weight = weights
        amount = amount * unit_weight
        selected_weight = person_weight[recipients]
    population = np.bincount(target, weights=selected_weight, minlength=amount.size)
    if np.any(amount[population == 0] != 0):
        raise ValueError("unallocated tax-unit change")
    result = np.zeros(unit.size)
    per_person = np.divide(amount, population, out=np.zeros_like(amount), where=population > 0)
    result[recipients] = per_person[target]
    return result


def credit_loss(before, after, unit, new, receives, weights=None, *, young):
    """Return per-person losses and the weighted loss in older-only tax units."""
    lost = before - after
    older_only = np.bincount(unit[young], minlength=lost.size) == 0
    remainder = lost[older_only]
    if weights is not None:
        remainder = remainder * weights[1][older_only]
    # A supplied premium or a change in take-up may affect a unit without
    # a flagged young recipient. Assign that change to its new enrollees.
    flagged = new & receives
    has_flag = np.bincount(unit[flagged], minlength=lost.size) > 0
    recipients = flagged | (new & ~has_flag[unit])
    assigned = allocate(np.where(older_only, 0, lost), unit, recipients, weights)
    return assigned, float(remainder.sum())


def check_shares(shares, outside):
    """The strict payment-bar alternative alone may deny the full outside-plan match."""
    if set(shares) != set(A.READINGS):
        raise ValueError("expected federal shares for all four match readings")
    for reading, rate in shares.items():
        if not ((rate >= 0) & (rate <= 1)).all():
            raise ValueError(f"invalid federal share under {reading}")
        if reading != "strict_v5" and not (rate[outside] == 1).all():
            raise ValueError(f"missing full match outside the lookback plan under {reading}")


def aggregate(
    *,
    age,
    state,
    weight,
    coverage,
    outside,
    new,
    cost,
    dropped,
    shares,
    ptc,
    esi,
    wage_child,
    income_tax,
    payroll_tax,
):
    """One row per geography, coverage class and age group, including empty cells."""
    young = age < A.AGE_LIMIT
    if not (np.isfinite(age) & (age >= 0) & np.isfinite(weight) & (weight >= 0)).all():
        raise ValueError("invalid age or population weight")
    if not np.isin(coverage, list(Coverage)).all():
        raise ValueError("unclassified person")
    if ((new | wage_child) & ~young).any():
        raise ValueError("a change reached someone outside the age range")
    check_shares(shares, young & outside)
    labels = [c.name.lower() for c in Coverage]
    states, indices = np.unique(state, return_inverse=True)
    index = pd.MultiIndex.from_product(
        [states, labels, AGE_GROUPS], names=["state", "coverage", "age_group"]
    )
    band = np.digitize(age, [1, A.CHILD_AGE_LIMIT])
    cell = ((indices * len(labels) + coverage) * len(AGE_GROUPS) + band)[young]

    def total(values):
        weighted = weight[young] * values[young]
        if not np.isfinite(weighted).all():
            raise ValueError("non-finite input")
        return np.bincount(cell, weights=weighted, minlength=len(index))

    totals = {
        "people": total(young),
        "outside_2025_plan": total(outside),
        "new_enrollees": total(new),
        "medicaid_cost": total(cost),
        "new_cost_esi_kept": total(cost * new),
        "new_cost_esi_dropped": total(dropped * new),
        "ptc_loss": total(ptc),
        "people_with_esi": total(esi),
        "esi_children_with_parent": total(wage_child),
        "income_tax_change": total(income_tax),
        "payroll_tax_change": total(payroll_tax),
    }
    for reading, rate in shares.items():
        totals[f"federal_cost_{reading}"] = total(cost * rate)

    by_state = pd.DataFrame(totals, index=index).reset_index()
    national = by_state.groupby(["coverage", "age_group"], sort=False, as_index=False).sum(
        numeric_only=True
    )
    national.insert(0, "state", "US")
    expected = weight[young].sum()
    for frame in (by_state, national):
        if not np.isclose(frame.people.sum(), expected, rtol=1e-10):
            raise ValueError("under-26 population not conserved")
    result = pd.concat([national, by_state], ignore_index=True)
    # Leave undefined means empty. Divide after aggregation so the national
    # means weight people or dollars, rather than giving each state one vote.
    for reading in shares:
        result[f"federal_share_{reading}"] = (
            result[f"federal_cost_{reading}"] / result.medicaid_cost
        )
    for treatment in ("esi_kept", "esi_dropped"):
        result[f"cost_per_new_enrollee_{treatment}"] = (
            result[f"new_cost_{treatment}"] / result.new_enrollees
        )
    result["ptc_loss_per_person"] = result.ptc_loss / result.people
    result["ptc_loss_per_new_enrollee"] = result.ptc_loss / result.new_enrollees
    for tax in ("income_tax", "payroll_tax"):
        result[f"{tax}_change_per_esi_child_with_parent"] = (
            result[f"{tax}_change"] / result.esi_children_with_parent
        )
    return result
