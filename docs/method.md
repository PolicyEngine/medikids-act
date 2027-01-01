# Method and assumptions

Draft, under review. This repository supplies inputs to a ten-year estimate. It contains no results.

## Scope and model

We treat the bill as in force throughout calendar 2030. The single enrollment assumption is that everyone under 26 enrolls. Covering a child can also make a parent eligible, because the adult group admits a parent only if the children they live with have coverage ([42 CFR 435.119(c)](https://www.ecfr.gov/current/title-42/section-435.119#p-435.119(c))). For people aged 26 and over we hold that rule at its current-law result in the main calculation and measure the parents who gain, their cost and any further change in the premium credit in a stage of their own. The parent table also counts anyone aged 26 and over whose enrollment changes with the rule held, as `older_changes_in_main_case`. This gives the cost of full enrollment in a reporting year. It does not predict switching, phase-in, births or moves between States.

The [PyPI release](https://pypi.org/pypi/policyengine/6.31.6/json) of `policyengine[us]` 6.31.6 pins `policyengine-us` 2.230.2 and `policyengine-core` 3.49.22. The managed US simulation projects the certified `microcosm_us_2024` dataset (build `populace-us-2024-3b3de63-5f8ee819d241-20261216T170247Z`) through 2030. We use its projected person weights directly. This carries forward the underlying age mix, so the inputs need not match an independent age-specific population projection.

The [pipeline](../medikids_act/pipeline.py) starts each comparison from the same baseline. Only the wage calculation changes income. The [structural reforms](../medikids_act/reform.py) reuse the engine's eligibility and take-up formulas. Comparing the published [2.2.2](https://pypi.org/project/policyengine-us/2.2.2/) and [2.230.2 wheels](https://pypi.org/project/policyengine-us/2.230.2/) shows changes in three variables the bill overrides.

- `is_medicaid_eligible` now incorporates state-funded Rhode Island postpartum coverage and a person-specific community engagement start test.
- `medicaid_enrolled` now preserves Rhode Island postpartum CHIP in preference to Medicaid when applicable. We end that continuation for people who enroll through the new group and preserve current-law take-up for everyone else.
- `medicaid_federal_share` now tests federal immigration eligibility. Our match test uses the same federal variable, including the lawfully residing option. California former foster youth take priority over the adult group in both years and draw the regular match, as do Wisconsin waiver adults. The adult group uses the engine's monthly income test at 138 percent of the poverty line, even where a State covered adults above that limit.

## The bill in the model

| Provision | Bill section | In the model |
|---|---|---|
| New group: everyone under 26, no income test | 2(a), new SSA 1902(a)(10)(A)(i)(X) | `is_medicaid_eligible` becomes "eligible through an existing group, or under 26". The engine's own eligibility formula is kept under the name `medikids_existing_group_eligible`. |
| No immigration-status test under 26 | 2(e), new SSA 1903(v)(6) and PRWORA amendments | The new group applies no immigration test. |
| Exception from community engagement requirements | 2(g) | The requirement's age range starts at 26 instead of 19. |
| Eligibility only through the new group does not block the premium tax credit; other credit rules still apply | 2(d), new IRC 36B(c)(2)(D) | The Marketplace gate (`gov.aca.ineligible_coverage`) reads existing-group eligibility. Enrollment still blocks, through the engine's list of qualifying coverage. |
| 100 percent match for people outside the 2025 State plan | 2(f), new SSA 1905(ll) | `medicaid_federal_share` is replaced. See "Who draws the 100 percent match". |
| Automatic enrollment at birth; eligibility continues to 26, or until the person stops residing in the State | 2(b), 2(c) | Not modeled over time. Everyone under 26 enrolls for the full year. |
| Early and periodic screening, diagnostic and treatment (EPSDT) services and inpatient psychiatric services for people under 21, both extended to 26; the SSA 1916 cost-sharing exemptions extended to 26 | 2(h), 2(i) | Not modeled. The two benefits likely raise cost per enrollee at ages 21 to 25 above MACPAC's adult rates. SSA 1916A, which the bill leaves alone, still allows some cost sharing. |

The model treats a person who is eligible only through the new group as "eligible only under (X)" for the premium tax credit rule, including people who meet an existing group's income test but fail its immigration test. The bill's immigration amendments could be read to make those people eligible through the existing group as well. From 2027 the engine's credit excludes most of the immigration statuses that fail the Medicaid test.

## Other public coverage

1. **Separate CHIP empties under 19.** A "targeted low-income child" must be a child "not found to be eligible for medical assistance under" Medicaid (SSA 2110(b)(1)(C)), and States must enroll children found eligible for Medicaid in Medicaid (SSA 2102(b)(3)). Once every child is Medicaid-eligible, none can be covered by a separate CHIP program. This follows from existing CHIP law; the bill does not amend those sections. The estimate moves every modeled separate-CHIP enrollee under 26 to Medicaid for the reporting year. For ordinary separate-CHIP children the move follows from those sections; its timing is an assumption, since States could move current enrollees at their next renewal. Moving pregnant CHIP enrollees under 26 is a modeled assumption. That includes the CHIP option that covers a pregnancy from conception, whose beneficiary is the unborn child, not the pregnant person; the CHIP statute does not settle that move. The engine carries both pregnancy pathways on the pregnant person's record, so we apply the age limit to the pregnant person's age.
2. **Basic Health Program enrollees under 26 are assumed to lose eligibility and take up Medicaid.** An eligible individual is one "who is not eligible to enroll in the State's medicaid program ... for benefits that at a minimum consist of the essential health benefits" (ACA 1331(e)(1)(A)), and one "who is not eligible for minimum essential coverage ... or is eligible for an employer-sponsored plan that is not affordable coverage" (ACA 1331(e)(1)(C)). Minimum essential coverage includes coverage under "the Medicaid program under title XIX of the Social Security Act" (IRC 5000A(f)(1)(A)(ii)). The bill exempts the new group from mandatory benchmark coverage (new SSA 1937(a)(2)(B)(xii)). The bill amends neither section 1331 nor section 5000A, and its new premium tax credit rule opens "For purposes of subparagraph (B)" (new IRC 36B(c)(2)(D)). The estimate assumes that Basic Health Program eligibility ends for everyone under 26. Not verified here:
   - that the new group's benefits meet the essential health benefits test in (A);
   - that the new group's coverage is minimum essential coverage for (C): under the Basic Health Program rule, a person who meets the other standards and is eligible for "Medicaid that is not minimum essential coverage" is eligible to enroll (42 CFR 600.305(a)(3)(i));
   - how the employer-plan clause of (C) applies to someone who is also eligible for Medicaid;
   - whether section 1331(h), which gives terms the section shares with section 36B their section 36B meaning, carries the new credit rule into (C).

   Moving every modeled Basic Health Program enrollee under 26 to Medicaid is also a take-up assumption: they could instead buy Marketplace coverage, or go uninsured.

## Who draws the 100 percent match

New SSA 1905(ll) pays 100 percent for people eligible under the new group "who would not have been eligible for medical assistance for full benefits ... under the State plan under this title or a waiver of such plan as such plan or waiver was in effect on January 1, 2025".

The estimate reads this as the 2025 rules applied to a person's circumstances in the reporting year. The date attaches to the plan, and CMS ran the parallel December 2009 test for the ACA adult group the same way (42 CFR 433.206).

The **lookback run** computes that test. It pins every parameter under the engine's Medicaid and CHIP eligibility folders, and under the state agency folders its Medicaid formulas read, to its value on January 1, 2025, for the reporting year. A parameter with no value dated on or before that day is left alone, and the run records its name. The state folders are pinned whole, so a few parameters outside Medicaid are pinned too (Missouri's state supplement amounts, for one). Income limits are percentages of the poverty line, so pinning them applies the 2025 percentage to the 2030 poverty line. The pins undo, among others, the October 2026 narrowing of eligible immigration statuses and the 2027 community engagement requirement. A person is inside the 2025 plan if they have a Medicaid category under those rules, or are in California's former foster youth group, and meet the federal immigration test.

What follows:

- **Separate-CHIP children draw 100 percent when the lookback finds them outside the 2025 plan.** Under today's rules a separate-CHIP child is by definition not eligible for Medicaid (SSA 2110(b)(1)(C)), but the bill's test is eligibility for full benefits under the January 1, 2025 plan or waiver, so the 100 percent rate is a result of the lookback, not of current CHIP status.
- **People in state-funded coverage draw 100 percent** unless they would have qualified under the 2025 title XIX rules: a state-only program is not the title XIX State plan.
- **People a state added after January 1, 2025 draw 100 percent.**
- **The rule, for every enrollee under 26.** The 2025-plan test comes first: a person outside the reconstructed 2025 plan draws 100 percent; the three groups above are examples. Inside it, a person who passes the model's match test (a Medicaid category, or California's former foster youth group, together with the federal immigration test) draws that group's rate. A person inside it who fails that test draws the rate of their 2025 group: 90 percent for the ACA adult group up to its income limit, the state's regular rate otherwise.

The bill leaves several points open. The estimate reports alternatives for three of them, leading with the first reading in each:

| Open point | Primary reading | Alternative |
|---|---|---|
| The bill does not amend SSA 1903(v)(5), which since October 2026 bars federal payment for anyone but citizens, lawful permanent residents, Cuban and Haitian entrants and Compact of Free Association residents. | New 1903(v)(6) and the 100 percent match override it. | `strict_v5`: States cover everyone else under 26 with no federal payment. |
| The test names "full benefits" only. The ACA adult group receives benchmark coverage. | Benchmark coverage counts; adult-group members aged 19 to 25 keep 90 percent. | `adult_group_100`: they draw 100 percent (a mechanical rate override; see below). |
| CMS rules take a person out of the adult group once another mandatory group covers them. | They stay "described in" the adult group and keep 90 percent. | `adult_group_regular`: they draw the state's regular rate. |

The two adult-group alternatives are mechanical rate overrides, and they apply only inside the 2025 plan: people outside it keep 100 percent. They key on the adult-group flag the primary reading uses (current membership for a person who passes the match test, the 2025 group otherwise) and do not test whether the person had another full-benefit pathway under the 2025 rules. A person in the adult group today whose 2025 group gave full benefits would, on the reasoning behind `adult_group_100`, keep their current rate, but the override gives them 100 percent. The engine assigns one category per person, so overlaps between the adult group and other groups cannot be seen, except for California former foster youth, whom it flags separately.

The `strict_v5` calculation applies the engine's federal immigration test, including its State option for lawfully residing children and pregnant people. It does not model emergency payments or extend that option to age 26. Those omissions can overstate the loss of federal payment.

Open points the estimate does not vary:

- whether the enhanced CHIP match continues for children in Medicaid-expansion CHIP;
- whether Basic Health Program enrollees under 26 lose eligibility (the estimate assumes they do);
- how States would run the 2025 test when the bill ends income redeterminations before 26;
- whether States move current separate-CHIP enrollees at once or at their next renewal.

Limits of the lookback:

- The engine does not record whether a category gives full benefits, so membership in any category stands in for full benefits.
- Where years since entry is missing, the engine's five-year default can put recent lawful permanent residents inside the 2025 plan.
- The engine models Medicaid-expansion CHIP inside Medicaid's child income limits. Those children are treated as inside the 2025 plan at the regular rate, in the baseline and under the bill, although CHIP pays an enhanced rate for them today. Privately insured children in that income band were not in the 2025 plan and are missed.
- Former foster youth outside California are not modeled. Section 1115 waiver coverage is modeled only where the engine files it under a category: Wisconsin's BadgerCare adults up to the poverty line count as inside the 2025 plan, at the regular rate. The engine has categories for the Healthier Mississippi Waiver (aged, blind and disabled) and section 1115 adults. Both count as inside the plan at the regular rate when they pass the lookback test.

## Current coverage and the uninsured

The engine has no uninsured variable. We use its modeled enrollments and interview flags, plus survey columns from the certified person table. We align survey items to simulation rows by person ID. Missing interview answers require imputation.

[`medikids_act/coverage.py`](../medikids_act/coverage.py) therefore assigns classes in two steps.

**Step 1, every record,** in this order:

1. Medicaid (modeled enrollment)
2. Separate CHIP (modeled enrollment)
3. Basic Health Program (modeled enrollment)
4. Other coverage for modeled Medicare enrollees, even if the interview reports no coverage
5. Employer (reported at the interview)
6. Marketplace (the engine's credit flag, `person_receives_aca`, or reported at the interview)

**Step 2, whoever is left:**

- *On a record with the interview items,* the survey's answer decides. Uninsured at the interview: uninsured. Otherwise: "reports Medicaid or CHIP" if the person reported it, at the interview or for the prior year, and "other coverage" if not.
- *On a record without them,* Medicare or military coverage in the prior year means other coverage. Everyone else is uninsured with the probability measured among comparable people on records that have the items: the same step-1 remainder, age band, and answer on Medicaid in the prior year. A seeded draw, shared within a household, applies it. Those not drawn are "reports Medicaid or CHIP" if they reported Medicaid for the prior year and "other coverage" otherwise.

So "uninsured" means uninsured at the interview and not enrolled in a public program in the model. It is measured on part of the sample and imputed at the measured rate on the rest.

We keep all eight classes. The Marketplace flag can be true when the credit paid is zero. Current-law enrollment takes precedence over survey answers. In particular, the employer class excludes people already assigned to a modeled public program, while the wage calculation uses the underlying employer flag.

## Engine prices and federal shares

In [the engine's cost formulas](https://github.com/PolicyEngine/policyengine-us/tree/3c0e899e944d81e644b3109aa93ef71fae8f05b5/policyengine_us/variables/gov/hhs/medicaid/costs), `medicaid_cost_if_enrolled` prices even a person who was ineligible or unenrolled at baseline. Only `medicaid_cost` requires enrollment. The engine uses the State and `medicaid_cost_group`, based on age, family and health characteristics, to select a MACPAC-based annual amount. It has separate rules for Medicare and long-term services and supports.

In dataset mode, `medicaid_slcsp_relative_cost_index` divides the person's premium index by the weighted mean among baseline enrollees with positive indexes in the same State and valuation group. It defaults to one for a missing or nonpositive index or an empty comparison cell. Reform branches reuse the baseline array for **every** person, including people newly enrolling. This also holds family-tier premiums fixed in New York and Vermont. Single-household mode uses one.

The everyone calculation retains employer coverage. We multiply each person's cost by each match reading before summing. Each reported federal share is the ratio of federal to total cost in that cell. For the separate price comparison we use only people outside modeled Medicaid enrollment at baseline. We recompute their conditional prices with `has_esi` cleared, holding the population, coverage labels and relative indexes fixed. With employer coverage retained the engine charges 22 percent of the price without it, except for Medicare enrollees and identified institutional or home- and community-based long-term care recipients. Those exceptions can move a cell's ratio away from 22 percent.

## Credits and taxes

For each tax unit, subtract the reform's `used_aca_ptc` from the baseline amount. This is the credit actually received after take-up and the selected-plan premium cap. Keep the adults aged 26 and over in the calculation. Divide the signed loss equally among newly enrolling members flagged by `person_receives_aca` at baseline. If no such member is flagged, divide among the unit's new enrollees. This assigns the joint change once, even when children span age groups. A cell's per-person loss divides by everyone in that cell. We also report loss per new enrollee. This is an attribution of a joint change, since premium caps and family rating can make the loss differ from the sum of separate enrollments.

For tax units in which nobody newly enrolls, the run record gives the weighted signed loss as `unassigned_ptc_loss`. Add this remainder to the national inputs to recover the credit loss with the parent rule held fixed. The parent table compares enrollment and credits directly between the two bill cases. Add its `further_ptc_loss` to get the loss with the rule free to respond.

In a separate current-law calculation, add $1,000 to annual `employment_income` for each person under 26 with `has_esi` and a linked co-resident parent. Use the higher-wage linked parent, breaking ties with the first link. A parent receives all their children's increments together. No wage change is assigned for a missing parent link. Employer coverage need not come from the linked parent's job. This is a wage sensitivity, with no assumed amount of employer savings.

Compute federal tax after the raise minus tax before it. Income tax uses `income_tax`. Payroll includes employer and employee Social Security and Medicare, Additional Medicare, federal unemployment and self-employment tax, including interaction with the Social Security earnings cap. State and local payroll taxes are excluded. Divide each parent tax unit's changes equally among the children who generated them, even if they file separately. The wage calculation holds coverage inputs fixed and does not add any change in the premium credit to income tax.

For both the credit and tax changes we divide each tax unit's weighted change by the sum of the selected people's weights. This gives an equal per-person amount within each tax unit and preserves the weighted total even when person and tax-unit weights differ.

## What the certified model projects to 2030

These are the assumptions in [the pinned engine's parameters](https://github.com/PolicyEngine/policyengine-us/tree/3c0e899e944d81e644b3109aa93ef71fae8f05b5/policyengine_us/parameters). We add no further cost growth.

- The engine grows fiscal 2023 MACPAC full-benefit rates with CMS national health expenditure per capita growth in 2024 and 2025, then projected Medicaid spending per enrollee through 2030 (NHE Tables 1 and 17). Regular State match rates carry forward fiscal 2026 values.
- Silver benchmarks use rating-area values through 2027 and the national 2024–25 growth rate thereafter. Bronze quotes carry forward 2027 values. After 2027 the credit's applicable percentages use projected private premiums per enrollee excluding Medigap relative to GDP per capita, assuming the failsafe exception continues.
- Poverty guidelines after 2026 use lagged CPI-U growth. The model projects population weights and uses per-capita growth for wages. Federal brackets and the standard deduction follow IRS indexing after 2027. The Social Security wage cap follows lagged average wages.
- In 2026 early community engagement enforcement requires a reported review. Nebraska applications start in May and renewals in July. Montana starts both in October. Iowa applications start in December and renewals in January 2027. Nationwide enforcement starts in January 2027 and applies all year in 2030. The lookback turns it off. The bill exempts everyone under 26.

## Checks and limits

Synthetic tests cover population conservation across States, coverage and age, zero changes under a zero reform, federal shares in the unit interval and full matching outside the 2025 plan subject to the strict payment bar. The national pipeline also checks enrollment, lookback inputs and agreement between baseline conditional prices and costs after enrollment. Empty cells have zero totals and undefined ratios.

These inputs exclude administrative costs, provider payment changes, State responses and the cost of the extended benefits. They do not sum to a budget score.
