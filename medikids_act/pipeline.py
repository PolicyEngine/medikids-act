"""National inputs for the MediKids Act estimate.

A national run goes stage by stage. Each stage runs in a process of its own, so
its simulations leave memory when it ends, and saves its arrays at once. A
restart with the same code, data and package versions skips the saved stages.
The population is never split: Medicaid prices are normalized within each state.
"""

from __future__ import annotations

import gc
import json
import os
import resource
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from importlib import metadata
from pathlib import Path

import numpy as np
import pandas as pd

from medikids_act import assumptions as A
from medikids_act import coverage as COV
from medikids_act.inputs import aggregate, allocate, check_shares, credit_loss, wage_parents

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
    """The commit in use, with a mark if tracked files differ from it. Stops if git cannot say."""

    def git(*args: str) -> str:
        command = ["git", "-C", str(ROOT), *args]
        done = subprocess.run(command, capture_output=True, text=True, check=False)
        if done.returncode:
            raise SystemExit(f"git {args[0]} failed, so the code version is unknown")
        return done.stdout.strip()

    dirty = bool(git("status", "--porcelain", "--untracked-files=no"))
    return git("rev-parse", "HEAD") + ("+uncommitted" if dirty else "")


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
    """Poll this process's peak resident memory (RSS) once a second.

    MEDIKIDS_MAX_RSS_GB excludes compressed memory and other processes.
    """
    limit = float(os.environ.get("MEDIKIDS_MAX_RSS_GB", "0"))
    if limit <= 0:
        return

    def watch() -> None:
        while True:
            peak = peak_gb()
            if peak > limit:
                print(
                    f"Stopping this process because peak RSS {peak:.1f} GB exceeded "
                    f"{limit:.1f} GB. RSS excludes compressed memory and other processes.",
                    flush=True,
                )
                os._exit(86)
            time.sleep(1)

    threading.Thread(target=watch, daemon=True).start()


def array(sim, name, entity="person"):
    """Get raw values in engine order. Aggregate with person weights only once."""
    started = time.monotonic()
    values = np.asarray(sim.calculate(name, Y, map_to=entity))
    if (seconds := time.monotonic() - started) > 30:
        log(f"{sim.branch_name}: {name} took {seconds:.0f} s")
    return values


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


def wage_changes(sim, unit, eligible, weights, increment=A.WAGE_INCREMENT, before=None):
    """Pass the taxes before the raise to avoid calculating current law again."""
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
    income, payroll = before or federal_taxes(sim)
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


# Federal rules let a parent into the Medicaid adult group only if the children they
# live with have coverage (42 CFR 435.119(c)). Covering the children can admit parents.
PARENT_RULE = "meets_medicaid_adult_group_child_coverage_requirement"


def bill_inputs(bill, flags, young):
    for name, values in flags.items():
        bill.set_input(name, Y, values)
    bill.set_input("medikids_enrolls", Y, young)


def enrollment(sim, flags, young, price, parent_rule):
    """Everyone under 26 enrolls. Hold the parent rule at current law for older people only.

    For parents under 26 the rule is met, because the bill covers their children.
    """
    from medikids_act.reform import READINGS, medikids_reform

    with experiment(sim, "everyone", medikids_reform()) as bill:
        bill_inputs(bill, flags, young)
        bill.set_input(PARENT_RULE, Y, young | parent_rule)
        after = array(bill, "medicaid_enrolled")
        if not after[young].all():
            raise ValueError("someone under 26 did not enroll")
        if not np.array_equal(
            array(bill, "medikids_lookback_eligible"), flags["medikids_lookback_eligible"]
        ):
            raise ValueError("lookback input did not reach the reform")
        shares = {"primary": array(bill, "medicaid_federal_share")}
        for reading in READINGS[1:]:
            shares[reading] = array(bill, f"medikids_federal_share_{reading}")
        cost = array(bill, "medicaid_cost").astype(float)
        if not np.allclose(cost[young], price[young], rtol=1e-6):
            raise ValueError("reform repriced under-26 enrollees")
        return cost, shares, array(bill, "used_aca_ptc", "tax_unit").astype(float), after


def parent_gains(sim, flags, young, frozen, parent_rule):
    """Older people who join Medicaid because the bill covers the children they live with."""
    from medikids_act.reform import medikids_reform

    with experiment(sim, "parents", medikids_reform()) as bill:
        bill_inputs(bill, flags, young)
        after = array(bill, "medicaid_enrolled")
        if not array(bill, PARENT_RULE).all():
            raise ValueError("a parent still has a child without coverage")
        changed = ~young & (after != frozen)
        gains = changed & after & ~parent_rule
        cost = np.where(gains, array(bill, "medicaid_cost").astype(float), 0)
        return {
            "gains": gains,
            "other_changes": changed & ~gains,
            "cost": cost,
            "federal_cost": cost * array(bill, "medicaid_federal_share"),
            "after": array(bill, "used_aca_ptc", "tax_unit").astype(float),
        }


def current_law(sim, done):
    """Everything the later stages and the tables need from the baseline."""
    entity = {
        name: group.members_entity_id for name, group in sim.populations.items() if name != "person"
    }
    income, payroll = federal_taxes(sim)
    return (
        {name: array(sim, name) for name in COV.ENGINE_INPUTS}
        | {
            name: array(sim, name)
            for name in ("age", "person_weight", "medicaid_cost_if_enrolled", PARENT_RULE)
        }
        | {
            "state": array(sim, "state_code_str").astype(str),
            "tax_unit_weight": array(sim, "tax_unit_weight", "tax_unit"),
            "used_aca_ptc": array(sim, "used_aca_ptc", "tax_unit").astype(float),
            "tax_unit": entity["tax_unit"],
            "household": entity["household"],
            "income": income,
            "payroll": payroll,
        }
    )


def everyone(sim, done):
    """The bill with everyone under 26 enrolled."""
    base = done["current_law"]
    cost, shares, after, enrolled = enrollment(
        sim,
        done["lookback"],
        base["age"] < A.AGE_LIMIT,
        base["medicaid_cost_if_enrolled"],
        base[PARENT_RULE],
    )
    return {"cost": cost, "after": after, "enrolled": enrolled} | {
        f"share_{k}": v for k, v in shares.items()
    }


def parents(sim, done):
    """The same enrollment with the parent rule free to respond."""
    base = done["current_law"]
    return parent_gains(
        sim,
        done["lookback"],
        base["age"] < A.AGE_LIMIT,
        done["everyone"]["enrolled"],
        base[PARENT_RULE],
    )


def dropped(sim, done):
    """Medicaid prices if new enrollees leave their employer plans."""
    base = done["current_law"]
    new = (base["age"] < A.AGE_LIMIT) & ~base["medicaid_enrolled"]
    return {"price": dropped_prices(sim, base["has_esi"], new)}


def raised(sim, done):
    """Federal taxes after the parents' raise."""
    base = done["current_law"]
    child, income_tax, payroll_tax = wage_changes(
        sim,
        base["tax_unit"],
        (base["age"] < A.AGE_LIMIT) & base["has_esi"],
        (base["person_weight"].astype(float), base["tax_unit_weight"].astype(float)),
        before=(base["income"], base["payroll"]),
    )
    return {"wage_child": child, "income_tax": income_tax, "payroll_tax": payroll_tax}


STAGES = {
    "survey": lambda sim, done: coverage_flags(sim),
    "lookback": lambda sim, done: lookback(sim),
    "current_law": current_law,
    "everyone": everyone,
    "parents": parents,
    "dropped": dropped,
    "raised": raised,
}


def combine(done, record=None):
    """Aggregate the saved arrays. No simulation is needed."""
    base, bill = done["current_law"], done["everyone"]
    age, enrolled = base["age"], base["medicaid_enrolled"]
    weight = base["person_weight"].astype(float)
    young = age < A.AGE_LIMIT
    new = young & ~enrolled
    weights = weight, base["tax_unit_weight"].astype(float)
    ptc, remainder = credit_loss(
        base["used_aca_ptc"],
        bill["after"],
        base["tax_unit"],
        new,
        base["person_receives_aca"],
        weights,
    )
    if record is not None:
        record["unassigned_ptc_loss"] = remainder
    coverage, _ = COV.classify(
        {name: base[name] for name in COV.ENGINE_INPUTS} | done["survey"],
        age=age,
        weights=weight,
        household_id=base["household"],
    )
    table = aggregate(
        age=age,
        state=base["state"],
        weight=weight,
        coverage=coverage,
        outside=~done["lookback"]["medikids_lookback_eligible"],
        new=new,
        cost=bill["cost"],
        dropped=done["dropped"]["price"],
        shares={k.removeprefix("share_"): v for k, v in bill.items() if k.startswith("share_")},
        ptc=ptc,
        esi=base["has_esi"],
        **done["raised"],
    )
    total = np.dot(base["used_aca_ptc"] - bill["after"], weights[1])
    counted = table.loc[table.state == "US", "ptc_loss"].sum() + remainder
    if not np.isclose(counted, total, rtol=1e-9, atol=1):  # rounding only
        raise ValueError("premium credit loss does not balance")
    return table


def parent_table(done):
    """Totals for older people who gain Medicaid, for the US and each state."""
    base, gain = done["current_law"], done["parents"]
    weight, unit_weight = base["person_weight"].astype(float), base["tax_unit_weight"].astype(float)
    # Everyone in a tax unit lives in one state in the certified data.
    unit_state = np.empty(unit_weight.size, dtype=base["state"].dtype)
    unit_state[base["tax_unit"]] = base["state"]
    lost = (done["everyone"]["after"] - gain["after"]) * unit_weight
    older = (base["age"] >= A.AGE_LIMIT) & (
        done["everyone"]["enrolled"] != base["medicaid_enrolled"]
    )
    rows = []
    for state in ("US", *np.unique(base["state"])):
        person = np.ones(weight.size, bool) if state == "US" else base["state"] == state
        unit = np.ones(unit_weight.size, bool) if state == "US" else unit_state == state
        rows.append(
            {
                "state": state,
                "parents_gaining": weight[person & gain["gains"]].sum(),
                "medicaid_cost": (weight * gain["cost"])[person].sum(),
                "federal_cost": (weight * gain["federal_cost"])[person].sum(),
                "further_ptc_loss": lost[unit].sum(),
                "other_older_changes": weight[person & gain["other_changes"]].sum(),
                "older_changes_in_main_case": weight[person & older].sum(),
            }
        )
    return pd.DataFrame(rows)


def run_stages(sim, survey):
    """All stages on one simulation. National runs use a process per stage instead."""
    done = {"survey": survey}
    for name, stage in STAGES.items():
        if name not in done:
            done[name] = stage(sim, done)
            # A branch and its populations reference each other.
            gc.collect()
            log(f"{name} complete")
    return done


def estimate(sim, survey):
    return combine(run_stages(sim, survey))


def run_stamp(spec) -> str:
    """What the saved arrays depend on."""
    versions = (
        "policyengine",
        "policyengine-us",
        "policyengine-core",
        "numpy",
        "pandas",
        "microdf-python",
    )
    record = {
        "year": Y,
        "code_version": code_version(),
        "dataset": spec.source_uri,
        "sha256": spec.sha256,
        "versions": {p: metadata.version(p) for p in versions},
    }
    return json.dumps(record, sort_keys=True)


PERSON_FIELDS = {
    "survey": COV.SURVEY_INPUTS,
    "lookback": ("medikids_lookback_eligible", "medikids_lookback_adult_group"),
    "current_law": (
        *COV.ENGINE_INPUTS,
        "age",
        "person_weight",
        "medicaid_cost_if_enrolled",
        PARENT_RULE,
        "state",
        "tax_unit",
        "household",
    ),
    "everyone": ("cost", "enrolled", *(f"share_{key}" for key in A.READINGS)),
    "parents": ("gains", "other_changes", "cost", "federal_cost"),
    "dropped": ("price",),
    "raised": ("wage_child", "income_tax", "payroll_tax"),
}
UNIT_FIELDS = {
    "current_law": ("tax_unit_weight", "used_aca_ptc", "income", "payroll"),
    "everyone": ("after",),
    "parents": ("after",),
}


FLAGS = {
    *COV.INPUTS,
    *PERSON_FIELDS["lookback"],
    PARENT_RULE,
    "enrolled",
    "gains",
    "other_changes",
    "wage_child",
}
TEXT = {"state", "skipped"}
START_AGAIN = "An earlier saved stage may be damaged: delete the stage_*.npz files and start again."


def validate_stage(name, arrays, done):
    """Check each vector's kind, and its size against the people and tax units already loaded."""
    people = PERSON_FIELDS[name]
    units = UNIT_FIELDS.get(name, ())
    required = set(people) | set(units)
    if name == "lookback":
        required.add("skipped")
    if set(arrays) != required or any(value.ndim != 1 for value in arrays.values()):
        raise ValueError("unexpected stage fields or dimensions")
    for key, value in arrays.items():
        kinds = "b" if key in FLAGS else "U" if key in TEXT else "iuf"
        if value.dtype.kind not in kinds or (kinds == "iuf" and not np.isfinite(value).all()):
            raise ValueError(f"unexpected values in {key}")
    size = arrays[people[0]].size
    if "survey" in done:
        size = done["survey"]["interview_items_present"].size
    if not size or any(arrays[key].size != size for key in people):
        raise ValueError(f"wrong number of people. {START_AGAIN}")
    if units:
        base = done.get("current_law", arrays)
        count = base["tax_unit_weight"].size if "tax_unit_weight" in base else arrays["after"].size
        if not count or count > size or any(arrays[key].size != count for key in units):
            raise ValueError(f"wrong number of tax units. {START_AGAIN}")
        if name == "current_law":
            unit = arrays["tax_unit"]
            if unit.dtype.kind not in "iu" or unit.min() < 0 or unit.max() != count - 1:
                raise ValueError("invalid tax-unit index")
    if name == "everyone":
        outside = np.zeros(size, bool)
        if "lookback" in done and "current_law" in done:
            young = done["current_law"]["age"] < A.AGE_LIMIT
            outside = young & ~done["lookback"]["medikids_lookback_eligible"]
        check_shares({key: arrays[f"share_{key}"] for key in A.READINGS}, outside)


def stage_stamp(name, stamp):
    return json.dumps({"stage": name, "run": stamp}, sort_keys=True)


def save_stage(name: str, arrays: dict, stamp: str) -> None:
    """Write the whole file, then give it its name, so a stopped run leaves no partial stage."""
    path = results_dir() / f"stage_{name}.npz"
    part = path.with_suffix(f".{os.getpid()}.part")
    with open(part, "wb") as file:
        np.savez_compressed(file, stamp=stage_stamp(name, stamp), **arrays)
        file.flush()
        os.fsync(file.fileno())
    part.replace(path)


def load_stage(name: str, stamp: str, done=None) -> dict | None:
    """Saved arrays from this exact code, data and package versions. Never from uncommitted code."""
    path = results_dir() / f"stage_{name}.npz"
    if "+uncommitted" in stamp:
        return None
    try:
        if not path.is_file():
            return None
        with np.load(path, allow_pickle=False) as saved:
            if saved["stamp"].shape != () or str(saved["stamp"]) != stage_stamp(name, stamp):
                return None
            arrays = {key: saved[key] for key in saved.files if key != "stamp"}
        validate_stage(name, arrays, done or {})
        return arrays
    except Exception as error:  # noqa: BLE001 - any failure reading a cache file is recoverable
        log(f"{name}: saved file cannot be read ({type(error).__name__}), so the stage runs again")
        return None


def load_or_run_stage(name, stamp, done):
    """Use the saved stage, or run it. A file that can't be read back is worth one more try."""
    arrays = load_stage(name, stamp, done)
    if arrays is not None:
        log(f"{name}: already saved")
        return arrays
    for _ in range(2):
        subprocess.run([sys.executable, "-m", "medikids_act.pipeline", name], check=True)
        arrays = load_stage(name, stamp, done)
        if arrays is not None:
            return arrays
        if run_stamp(certified_dataset()) != stamp:
            break
    raise SystemExit(f"stage {name} has no usable result for this code and data. {START_AGAIN}")


def run_stage(name: str) -> None:
    import policyengine as pe

    guard_memory()
    stamp = run_stamp(certified_dataset())
    done = {}
    for earlier in STAGES:
        if earlier == name:
            break
        done[earlier] = load_stage(earlier, stamp, done)
        if done[earlier] is None:
            raise SystemExit(f"stage {earlier} has no saved result for this code and data")
        done[earlier].pop("skipped", None)
    log(f"{name}: starting")
    sim = pe.us.managed_microsimulation(dataset_end_year=Y)
    log(f"{name}: population projected")
    arrays = STAGES[name](sim, done)
    if name == "lookback":
        from medikids_act.reform import SKIPPED_AT_LOOKBACK

        arrays = arrays | {"skipped": np.array(sorted(set(SKIPPED_AT_LOOKBACK)), dtype=str)}
    if run_stamp(certified_dataset()) != stamp:
        raise SystemExit("The code changed during the run.")
    validate_stage(name, arrays, done)
    save_stage(name, arrays, stamp)
    log(f"{name}: saved")


def main(argv=()):
    if os.environ.get("CI"):
        raise SystemExit("National inputs cannot run in CI.")
    if argv:
        return run_stage(*argv)
    guard_memory()
    started = time.monotonic()
    stamp = run_stamp(certified_dataset())
    if "+uncommitted" in stamp:
        raise SystemExit("Commit the code first: stages are saved under its commit.")
    done = {}
    for name in STAGES:
        done[name] = load_or_run_stage(name, stamp, done)
    record = json.loads(stamp)
    record["parameters_without_a_lookback_value"] = done["lookback"].pop("skipped").tolist()
    out = results_dir()
    combine(done, record).to_csv(out / "medikids_inputs.csv", index=False)
    parent_table(done).to_csv(out / "medikids_parents.csv", index=False)
    (out / "medikids_run.json").write_text(json.dumps(record, indent=2) + "\n")
    log(f"inputs written in {time.monotonic() - started:.0f} s")


if __name__ == "__main__":
    main(sys.argv[1:])
