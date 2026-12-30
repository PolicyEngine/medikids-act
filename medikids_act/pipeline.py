"""National inputs for the MediKids Act estimate."""

from __future__ import annotations

import gc
import json
import os
import resource
import sys
import threading
import time
from contextlib import contextmanager
from importlib import metadata
from pathlib import Path

import numpy as np

from medikids_act import assumptions as A
from medikids_act import coverage as COV
from medikids_act.inputs import aggregate, allocate, credit_loss, wage_parents

ROOT = Path(__file__).resolve().parents[1]
Y = A.YEAR


def results_dir() -> Path:
    path = Path(os.environ.get("MEDIKIDS_RESULTS", ROOT / "results"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def peak_gb() -> float:
    scale = 1 if sys.platform == "darwin" else 1024
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * scale / 1e9


def log(message: str) -> None:
    peak = peak_gb()
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    print(f"{stamp} {message} (peak rss {peak:.1f} GB)", flush=True)


def code_version() -> str:
    """The repository commit the run used, with a mark if the tree had uncommitted changes."""
    import subprocess

    def git(*args: str) -> str:
        done = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
        return done.stdout.strip() if done.returncode == 0 else ""

    commit = git("rev-parse", "HEAD") or "unknown"
    dirty = bool(git("status", "--porcelain", "--untracked-files=no"))
    return commit + ("+uncommitted" if dirty else "")


def certified_dataset():
    """Stop unless the certified dataset is already on disk with the right hash.

    ``policyengine`` downloads the file into ``./data`` when it
    is missing. A run should never start a download that size by surprise, so
    this refuses unless ``MEDIKIDS_ALLOW_DOWNLOAD=1``.
    """
    from policyengine.provenance import dataset_materialization as dm

    spec = dm._resolve_bundle_dataset("us")
    present = spec.destination.is_file() and dm.sha256_file(spec.destination) == spec.sha256
    if not present and os.environ.get("MEDIKIDS_ALLOW_DOWNLOAD") != "1":
        raise SystemExit(
            f"The certified dataset is not at {spec.destination.resolve()} (or its hash "
            "differs). Put the file there, or set "
            "MEDIKIDS_ALLOW_DOWNLOAD=1 to let policyengine fetch it."
        )
    return spec


def guard_memory() -> None:
    """End the process if its peak memory passes ``MEDIKIDS_MAX_RSS_GB``.

    A shared machine may enforce its own ceiling on heavy runs. Stopping here
    first, with a clear message, keeps this run from tripping it.
    """
    limit = float(os.environ.get("MEDIKIDS_MAX_RSS_GB", "0"))
    if limit <= 0:
        return

    def watch() -> None:
        while True:
            peak = peak_gb()
            if peak > limit:
                print(
                    f"peak memory {peak:.1f} GB passed the {limit:.1f} GB limit; stopping",
                    flush=True,
                )
                os._exit(86)
            time.sleep(1)

    threading.Thread(target=watch, daemon=True).start()


def array(sim, name, entity="person"):
    """Get raw values in engine order. Aggregate with person weights only once."""
    return np.asarray(sim.calculate(name, Y, map_to=entity))


@contextmanager
def experiment(sim, name, reform=None):
    """Run one isolated comparison at a time, sharing the same baseline records."""
    branch = sim.get_branch(name, clone_system=reform is not None)
    try:
        if reform is not None:
            branch.apply_reform(reform)
        yield branch
    finally:
        sim.branches.pop(name, None)


def lookback(sim):
    from medikids_act.reform import lookback_inputs, lookback_reform

    with experiment(sim, "lookback", lookback_reform()) as then:
        return lookback_inputs(
            array(then, "medikids_lookback_title_xix_eligible"),
            array(then, "medikids_in_aca_adult_group"),
            array(then, "medicaid_income_level"),
        )


def coverage_flags(sim):
    """Join raw survey items to the projected population by the source person ID."""
    table = sim.dataset[2024].person.loc[:, ["person_id", *COV.SURVEY_COLUMNS]]
    source = table.set_index("person_id")
    ids = sim.populations["person"].ids
    if not source.index.is_unique or len(ids) != len(source) or len(np.unique(ids)) != len(ids):
        raise ValueError("survey and projected person IDs must match one to one")
    survey = source.loc[ids]
    return COV.survey_inputs(survey)


# employee_payroll_tax and employer_payroll_tax also include subnational taxes.
FEDERAL_PAYROLL = (
    "employee_social_security_tax",
    "employee_medicare_tax",
    "additional_medicare_tax",
    "employer_social_security_tax",
    "employer_medicare_tax",
    "employer_federal_unemployment_tax",
    "self_employment_tax",
)


def federal_taxes(sim):
    """Federal income and both sides of federal payroll, once per tax unit."""
    income = array(sim, "income_tax", "tax_unit").astype(float)
    payroll = sum(array(sim, name, "tax_unit").astype(float) for name in FEDERAL_PAYROLL)
    return income, payroll


def wage_changes(sim, unit, eligible, weights, increment=A.WAGE_INCREMENT):
    from policyengine_core.periods import period
    from policyengine_us.variables.household.demographic.person._parent_links import (
        co_resident_parent_indices,
    )

    parents = co_resident_parent_indices(sim.populations["person"], period(Y))
    wages = array(sim, "employment_income")
    parent = wage_parents(*parents, wages, eligible)
    child = parent >= 0
    if eligible.any() and not child.any():
        raise ValueError("no co-resident parent links for anyone under 26 with employer coverage")
    counts = np.bincount(parent[child], minlength=wages.size)
    income, payroll = federal_taxes(sim)
    with experiment(sim, "parent_raise") as raised:
        raised.set_input("employment_income", Y, wages + increment * counts)
        after_income, after_payroll = federal_taxes(raised)
    # Attribute the change to the children's cells, including young adults
    # who file separately. A child without a linked parent gets no increment.
    return (
        child,
        allocate(after_income - income, unit[parent], child, weights),
        allocate(after_payroll - payroll, unit[parent], child, weights),
    )


def dropped_prices(sim, esi, new):
    """Only change the payer on the new enrollees' conditional prices."""
    with experiment(sim, "drop_esi") as dropped:
        dropped.set_input("has_esi", Y, esi & ~new)
        return array(dropped, "medicaid_cost_if_enrolled").astype(float)


def enrollment(sim, flags, young, enrolled):
    from medikids_act.reform import READINGS, medikids_reform

    with experiment(sim, "everyone", medikids_reform()) as bill:
        for name, values in flags.items():
            bill.set_input(name, Y, values)
        bill.set_input("medikids_enrolls", Y, young)
        if not np.array_equal(array(bill, "medicaid_enrolled"), enrolled | young):
            raise ValueError("enrollment change differs from the intended under-26 group")
        if not np.array_equal(
            array(bill, "medikids_lookback_eligible"), flags["medikids_lookback_eligible"]
        ):
            raise ValueError("lookback input did not reach the reform")
        shares = {"primary": array(bill, "medicaid_federal_share")}
        for reading in READINGS[1:]:
            shares[reading] = array(bill, f"medikids_federal_share_{reading}")
        cost = array(bill, "medicaid_cost").astype(float)
        price = array(sim, "medicaid_cost_if_enrolled")
        if not np.allclose(cost[young], price[young], rtol=1e-6):
            raise ValueError("reform repriced under-26 enrollees")
        return cost, shares, array(bill, "used_aca_ptc", "tax_unit").astype(float)


def estimate(sim, survey):
    """Produce inputs from a single current-law population and its branches."""
    age = array(sim, "age")
    weight = array(sim, "person_weight").astype(float)
    young = age < A.AGE_LIMIT
    unit = sim.populations["tax_unit"].members_entity_id
    weights = weight, array(sim, "tax_unit_weight", "tax_unit").astype(float)
    flags = lookback(sim)
    # The branch and its populations reference each other. Collect only
    # after the helper returns, when its context manager has released it.
    gc.collect()
    log("lookback complete")
    baseline = {name: array(sim, name) for name in COV.ENGINE_INPUTS}
    coverage, _ = COV.classify(
        baseline | survey,
        age=age,
        weights=weight,
        household_id=sim.populations["household"].members_entity_id,
    )
    esi = baseline["has_esi"]
    enrolled = baseline["medicaid_enrolled"]
    new = young & ~enrolled
    before = array(sim, "used_aca_ptc", "tax_unit").astype(float)
    cost, shares, after = enrollment(sim, flags, young, enrolled)
    gc.collect()
    ptc = credit_loss(before, after, unit, new, baseline["person_receives_aca"], weights)
    log("enrollment and credits complete")
    dropped = dropped_prices(sim, esi, new)
    gc.collect()
    wage_child, income_tax, payroll_tax = wage_changes(sim, unit, young & esi, weights)
    log("employer coverage and wages complete")
    return aggregate(
        age=age,
        state=array(sim, "state_code_str"),
        weight=weight,
        coverage=coverage,
        outside=~flags["medikids_lookback_eligible"],
        new=new,
        cost=cost,
        dropped=dropped,
        shares=shares,
        ptc=ptc,
        esi=esi,
        wage_child=wage_child,
        income_tax=income_tax,
        payroll_tax=payroll_tax,
    )


def main():
    if os.environ.get("CI"):
        raise SystemExit("National inputs cannot run in CI.")
    import policyengine as pe

    from medikids_act.reform import SKIPPED_AT_LOOKBACK

    guard_memory()
    started = time.monotonic()
    commit = code_version()
    spec = certified_dataset()
    sim = pe.us.managed_microsimulation(dataset_end_year=Y)
    inputs = estimate(sim, coverage_flags(sim))
    if code_version() != commit:
        raise SystemExit("The code changed during the run.")
    versions = ("policyengine", "policyengine-us", "policyengine-core")
    record = {
        "year": Y,
        "code_version": commit,
        "dataset": spec.source_uri,
        "sha256": spec.sha256,
        "versions": {p: metadata.version(p) for p in versions},
        "parameters_without_a_lookback_value": sorted(set(SKIPPED_AT_LOOKBACK)),
    }
    out = results_dir()
    inputs.to_csv(out / "medikids_inputs.csv", index=False)
    (out / "medikids_run.json").write_text(json.dumps(record, indent=2) + "\n")
    log(f"inputs written in {time.monotonic() - started:.0f} s")


if __name__ == "__main__":
    main()
