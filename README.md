# MediKids Act (S. 5037) inputs for the ten-year estimate

**Draft for review.** This repository contains the model, methods and synthetic tests. The national inputs stay private pending review.

## The bill

S. 5037 (Sen. Andy Kim, introduced July 2026) adds a mandatory Medicaid eligibility group for everyone under 26, with no income test, starting two years after enactment. Read from the bill text the sponsor released in July 2026 ([S. 5037 on congress.gov](https://www.congress.gov/bill/119th-congress/senate-bill/5037)), it also:

- enrolls children automatically at birth, with an opt-out only for children who have other coverage;
- keeps anyone found eligible under 26 eligible until they turn 26 or stop residing in the State, with no income redeterminations;
- drops the immigration-status test under 26;
- pays a 100 percent federal match only for people who would not have been eligible for full benefits under the State plan, or a waiver of it, as it stood on January 1, 2025, and the usual match for everyone else;
- keeps the premium tax credit open to people whose only Medicaid eligibility is the new group, unless they enroll (the credit's other rules still apply);
- excepts everyone under 26 from the community engagement (work) requirements enacted in 2025.

The bill raises no revenue.

## What the pipeline writes

One CSV, `medikids_inputs.csv`, gives 2030 inputs for everyone under 26. The keys are `state` (postal code or `US`), `coverage` (each of the eight [baseline classes](medikids_act/coverage.py)) and `age_group` (`under_1`, `1_to_18`, `19_to_25`). Use either the national rows or the State rows when summing. Empty cells have zero totals and blank means. Dollar amounts are annual.

| Columns | Meaning |
|---|---|
| `people`, `outside_2025_plan`, `new_enrollees` | Projected people, those outside the January 2025 title XIX lookback and those who would join Medicaid under full enrollment |
| `medicaid_cost`, `federal_cost_*`, `federal_share_*` | Gross spending with employer coverage retained, federal dollars and cost-weighted federal fractions for `primary`, `strict_v5`, `adult_group_100` and `adult_group_regular` |
| `new_cost_esi_*`, `cost_per_new_enrollee_esi_*` | Cost of new enrollees only, total and mean, with employer coverage kept or dropped |
| `ptc_loss`, `ptc_loss_per_person`, `ptc_loss_per_new_enrollee` | Premium credit received before enrollment minus after, counting each tax unit's change once |
| `people_with_esi`, `esi_children_with_parent` | People with employer coverage and the subset with a linked co-resident parent |
| `income_tax_change`, `payroll_tax_change`, and their `_per_esi_child_with_parent` means | Federal taxes after a $1,000 parent wage increase per linked child minus before |

The [method](docs/method.md) covers the match readings, how credits and taxes are attributed, the employer coverage adjustment and which inputs the engine projects. The pipeline makes no behavioral forecast or ten-year extrapolation.

## Run privately

From the repository root with Python 3.13 and uv, run the following command on a machine authorized to hold the certified data and outputs.

```bash
MEDIKIDS_ALLOW_DOWNLOAD=1 uv run python -m medikids_act.pipeline
```

The command allows PolicyEngine to fetch the certified file into `data/` if needed. Omit the environment variable to require an existing file with the expected hash. One managed population supplies all comparisons. Plan for 48–64 GB of memory and roughly 15–45 minutes on a modern workstation, excluding setup and download. The national run used about 22 GB of resident memory and 40 GB including compressed memory.

Each process logs elapsed time and peak resident memory (RSS). Set `MEDIKIDS_MAX_RSS_GB` to have each process poll its own peak RSS once a second and stop if it exceeds the limit. The guard misses compressed memory and does not sum memory across processes.

The run goes stage by stage, each in its own process, and saves every finished stage as `stage_*.npz`. Run the same command again to continue after a stop. It reuses validated stages with the same name, commit, data file and package versions. `medikids_parents.csv` gives, for the US and each State, the parents who gain Medicaid because their children are covered. Both CSVs and `medikids_run.json` go to `results/` or `$MEDIKIDS_RESULTS`. The run record identifies the code, package versions, certified dataset hash and parameters without a lookback value. It records the signed credit loss of tax units in which nobody newly enrolls as `unassigned_ptc_loss`. Keep these files out of version control.

## Tests

GitHub Actions runs Ruff and pytest with invented households and property tests. The tests include two synthetic households projected from 2024 to 2030 in memory. CI cannot start the national entry point and publishes no analysis artifacts.
