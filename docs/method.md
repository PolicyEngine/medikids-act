# Method and assumptions

Draft, under review. This note describes how the estimate is built. It contains no results.

## What is estimated

The estimate covers one calendar year, 2029, with the bill treated as in force all year. That is a reporting convention. Neither the first year nor the steady state (every child enrolled from birth) is estimated: each case is a full-year enrollment assumption for 2029. The bill's new group starts two years after enactment, so 2029 is a full year of it only if the bill is enacted by January 1, 2027; enactment later in 2027 starts it part-way through 2029. The estimate is static: nobody's income, work or residence changes.

How many people would leave private coverage for Medicaid is the largest unknown, and the model cannot predict it. The estimate therefore reports a set of switching cases, each a stated assumption about who enrolls.

## Model, data and versions

- `policyengine` 6.20.3, which pins `policyengine-us` 2.2.2 and `policyengine-core` 3.34.10.
- The certified Microcosm dataset `populace_us_2024` (build `populace-us-2024-spm-20260915`), a 2024 file that the engine ages to 2029.
- Every scenario is a full microsimulation through `policyengine.us.managed_microsimulation`, with a structural reform defined in [`medikids_act/reform.py`](../medikids_act/reform.py). No figure is interpolated or extrapolated from another scenario's run. The one rescaling is the 19-to-25 rate sensitivity, which rescales that age group's part of a case's change exactly, because the rate is one national figure.

`policyengine-us` has changed its Medicaid rules since version 2.2.2. The estimate uses the certified version because it is the one the certified dataset is paired with.

## The bill in the model

| Provision | Bill section | In the model |
|---|---|---|
| New group: everyone under 26, no income test | 2(a), new SSA 1902(a)(10)(A)(i)(X) | `is_medicaid_eligible` becomes "eligible through an existing group, or under 26". The engine's own eligibility formula is kept under the name `medikids_existing_group_eligible`. |
| No immigration-status test under 26 | 2(e), new SSA 1903(v)(6) and PRWORA amendments | The new group applies no immigration test. |
| Exception from community engagement requirements | 2(g) | The requirement's age range starts at 26 instead of 19. |
| Eligibility only through the new group does not block the premium tax credit; other credit rules still apply | 2(d), new IRC 36B(c)(2)(D) | The Marketplace gate (`gov.aca.ineligible_coverage`) reads existing-group eligibility. Enrollment still blocks, through the engine's list of qualifying coverage. |
| 100 percent match for people outside the 2025 State plan | 2(f), new SSA 1905(ll) | `medicaid_federal_share` is replaced. See "Who draws the 100 percent match". |
| Automatic enrollment at birth; eligibility continues to 26, or until the person stops residing in the State | 2(b), 2(c) | Not modeled over time. The switching cases stand in for them. |
| Early and periodic screening, diagnostic and treatment (EPSDT) services and inpatient psychiatric services for people under 21, both extended to 26; the SSA 1916 cost-sharing exemptions extended to 26 | 2(h), 2(i) | Not modeled. The two benefits likely raise cost per enrollee at ages 21 to 25 above MACPAC's adult rates. SSA 1916A, which the bill leaves alone, still allows some cost sharing. |

The model treats a person who is eligible only through the new group as "eligible only under (X)" for the premium tax credit rule, including people who meet an existing group's income test but fail its immigration test. The bill's immigration amendments could be read to make those people eligible through the existing group as well. Few of them could claim the credit in 2029 either way: from 2027 the engine's credit excludes most of the immigration statuses that fail the Medicaid test.

## Modeled transitions in the floor

The **floor** case models five transitions. Only part of the first follows from existing law alone, for ordinary separate-CHIP children found eligible for Medicaid; the timing of every move, the take-up of Basic Health Program enrollees and the move of CHIP pregnancy coverage are modeling assumptions, stated with each. The floor is the modeled set of these transitions, not a lower bound on cost.

1. **Separate CHIP empties under 19.** A "targeted low-income child" must be a child "not found to be eligible for medical assistance under" Medicaid (SSA 2110(b)(1)(C)), and States must enroll children found eligible for Medicaid in Medicaid (SSA 2102(b)(3)). Once every child is Medicaid-eligible, none can be covered by a separate CHIP program. This follows from existing CHIP law; the bill does not amend those sections. The estimate moves every modeled separate-CHIP enrollee under 26 to Medicaid on the start date. For ordinary separate-CHIP children the move follows from those sections; its timing is an assumption, since States could move current enrollees at their next renewal. Moving pregnant CHIP enrollees under 26 is a modeled assumption: the engine ends their CHIP coverage once they are Medicaid-eligible. That includes the CHIP option that covers a pregnancy from conception, whose beneficiary is the unborn child, not the pregnant person; the CHIP statute does not settle that move. The engine carries both pregnancy pathways on the pregnant person's record, so the floor moves that record and applies the age limit to the pregnant person's age. The tables report each pregnancy pathway separately from children, counted as weighted records of pregnant people.
2. **Basic Health Program enrollees under 26 are assumed to lose eligibility and take up Medicaid.** An eligible individual is one "who is not eligible to enroll in the State's medicaid program ... for benefits that at a minimum consist of the essential health benefits" (ACA 1331(e)(1)(A)), and one "who is not eligible for minimum essential coverage ... or is eligible for an employer-sponsored plan that is not affordable coverage" (ACA 1331(e)(1)(C)). Minimum essential coverage includes coverage under "the Medicaid program under title XIX of the Social Security Act" (IRC 5000A(f)(1)(A)(ii)). The bill exempts the new group from mandatory benchmark coverage (new SSA 1937(a)(2)(B)(xii)). The bill amends neither section 1331 nor section 5000A, and its new premium tax credit rule opens "For purposes of subparagraph (B)" (new IRC 36B(c)(2)(D)). The estimate assumes that Basic Health Program eligibility ends for everyone under 26. Not verified here:
   - that the new group's benefits meet the essential health benefits test in (A);
   - that the new group's coverage is minimum essential coverage for (C): under the Basic Health Program rule, a person who meets the other standards and is eligible for "Medicaid that is not minimum essential coverage" is eligible to enroll (42 CFR 600.305(a)(3)(i));
   - how the employer-plan clause of (C) applies to someone who is also eligible for Medicaid;
   - whether section 1331(h), which gives terms the section shares with section 36B their section 36B meaning, carries the new credit rule into (C).

   Moving every modeled Basic Health Program enrollee under 26 to Medicaid is also a take-up assumption: they could instead buy Marketplace coverage, or go uninsured.
3. **Adults aged 19 to 25 who failed the community engagement requirement regain Medicaid**, at the take-up the dataset records for them. The engine applies that requirement to its adult category whatever funds the coverage, so this group includes some people in state-funded coverage.
4. **State-funded coverage of people under 26 draws the federal match**, with no change in enrollment.
5. **Enrollees under 26 with a federal match today whom the 2025 plan did not cover draw 100 percent**, with no change in enrollment: for example, people a state has added since January 1, 2025 by raising an income limit.

## Who draws the 100 percent match

New SSA 1905(ll) pays 100 percent for people eligible under the new group "who would not have been eligible for medical assistance for full benefits ... under the State plan under this title or a waiver of such plan as such plan or waiver was in effect on January 1, 2025".

The estimate reads this as the 2025 rules applied to a person's circumstances in the reporting year. The date attaches to the plan, and CMS ran the parallel December 2009 test for the ACA adult group the same way (42 CFR 433.206).

The **lookback run** computes that test. It pins every parameter under the engine's Medicaid and CHIP eligibility folders, and under the state agency folders its Medicaid formulas read, to its value on January 1, 2025, for the reporting year. A parameter with no value dated on or before that day is left alone, and the run records its name. The state folders are pinned whole, so a few parameters outside Medicaid are pinned too (Missouri's state supplement amounts, for one). Income limits are percentages of the poverty line, so pinning them applies the 2025 percentage to the 2029 poverty line. The pins undo, among others, the October 2026 narrowing of eligible immigration statuses and the 2027 community engagement requirement. A person is inside the 2025 plan if they have a Medicaid category under those rules, or are in California's former foster youth group, and meet the federal immigration test.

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

The two adult-group alternatives are mechanical rate overrides, and they apply only inside the 2025 plan: people outside it keep 100 percent. They key on the adult-group flag the primary reading uses (current membership for a person who passes the match test, the 2025 group otherwise) and do not test whether the person had another full-benefit pathway under the 2025 rules. A person in the adult group today whose 2025 group gave full benefits would, on the reasoning behind `adult_group_100`, keep their current rate, but the override gives them 100 percent. The engine assigns one category per person, so overlaps between the adult group and other groups cannot be seen.

`strict_v5` overstates the loss of federal payment. Paragraph (v)(5) keeps two exceptions the engine cannot apply: emergency care, and a State option to cover lawfully residing children and pregnant people, which the bill extends to age 26. The engine's missing exceptions also affect the baseline and the lookback, not only `strict_v5` (see the limits below).

Open points the estimate does not vary:

- whether the enhanced CHIP match continues for children in Medicaid-expansion CHIP;
- whether Basic Health Program enrollees under 26 lose eligibility (the estimate assumes they do);
- how States would run the 2025 test when the bill ends income redeterminations before 26;
- whether States move current separate-CHIP enrollees at once or at their next renewal.

Limits of the lookback:

- The engine does not record whether a category gives full benefits, so membership in any category stands in for full benefits.
- The dataset has no years-since-entry input, so the five-year bar never binds, and recent lawful permanent residents count as inside the 2025 plan.
- The engine models Medicaid-expansion CHIP inside Medicaid's child income limits. Those children are treated as inside the 2025 plan at the regular rate, in the baseline and under the bill, although CHIP pays an enhanced rate for them today. Privately insured children in that income band were not in the 2025 plan and are missed.
- The engine does not model the State option to cover lawfully residing children and pregnant people as a route of its own. In States that take it, those people were inside the 2025 plan, so the estimate gives them 100 percent where the law gives the regular rate. Emergency Medicaid is not full benefits, so people who qualify only for it are correctly outside the 2025 plan; the engine has an emergency Medicaid eligibility variable, but nothing reads it, so the baseline carries no emergency Medicaid spending for them.
- Former foster youth outside California are not modeled. Section 1115 waiver coverage is modeled only where the engine files it under a category: Wisconsin's BadgerCare adults, up to the poverty line, are in the engine's adult category, so they count as inside the 2025 plan, at the regular rate (see "Federal and state shares"). The engine also has its own category for the Healthier Mississippi Waiver (aged, blind and disabled), which counts as inside the 2025 plan at the regular rate. Other waiver populations are not modeled.

## Current coverage and the uninsured

The engine has no uninsured variable, and the certified dataset records coverage unevenly. It pools three survey years. Employer and Marketplace coverage at the interview are on every record. Whether a person was uninsured at the interview, or then had Medicaid, direct-purchase or military coverage, is recorded only on records from the latest survey year, a minority of the sample. The other records carry coverage during the prior calendar year instead, and only for Medicaid, Medicare and military coverage.

[`medikids_act/coverage.py`](../medikids_act/coverage.py) therefore assigns classes in two steps.

**Step 1, every record,** in this order:

1. Medicaid (modeled enrollment)
2. Separate CHIP (modeled enrollment)
3. Basic Health Program (modeled enrollment)
4. Employer (reported at the interview)
5. Marketplace (the engine's credit flag, `person_receives_aca`, or reported at the interview)

**Step 2, whoever is left:**

- *On a record with the interview items,* the survey's answer decides. Uninsured at the interview: uninsured. Otherwise: "reports Medicaid or CHIP" if the person reported it, at the interview or for the prior year, and "other coverage" if not.
- *On a record without them,* Medicare or military coverage in the prior year means other coverage. Everyone else is uninsured with the probability measured among comparable people on records that have the items: the same step-1 remainder, age band, and answer on Medicaid in the prior year. A seeded draw, shared within a household, applies it. Those not drawn are "reports Medicaid or CHIP" if they reported Medicaid for the prior year and "other coverage" otherwise.

So "uninsured" means uninsured at the interview and not enrolled in a public program in the model. It is measured on part of the sample and imputed at the measured rate on the rest.

The estimate reports five groups: Medicaid or CHIP (modeled Medicaid, modeled CHIP, and the "reports Medicaid or CHIP" class), employer, Marketplace, other (Basic Health Program and other coverage), and uninsured.

Three features of this classification matter for reading the results:

- **Modeled enrollment comes first, because costs follow it.** The model enrolls eligible people according to a take-up flag stored in the dataset, and modeled enrollment and reported coverage differ person by person. Some people who report being uninsured are enrolled in the model, and some who report Medicaid are not. The model's count of the uninsured is therefore lower than the survey's.
- **Modeled separate CHIP through the child pathway is a residual.** The engine enrolls every child it finds eligible through that pathway. One condition is having no disqualifying coverage, and the interview flag `has_medicaid_health_coverage_at_interview` is disqualifying. On records without the interview items that answer is missing, so that disqualifier never applies there, and modeled CHIP falls mostly on those records, including children who reported Medicaid for the prior year. The children the floor moves from CHIP are the ones the model enrolls, not necessarily the ones enrolled today.
- **The Marketplace class takes whoever no earlier class took and either carries the engine's credit flag or reported Marketplace coverage at the interview.** The flag, `person_receives_aca`, marks a person eligible for the premium tax credit in a tax unit that takes up Marketplace coverage; the tax unit's assigned credit can still be zero. The flag places some people who reported no coverage at the interview in this class.
- **Reported coverage is at the interview, or for a prior year; modeled enrollment is for the reporting year.**

## Switching cases

| Case | Who enrolls |
|---|---|
| `floor` | Only the modeled transitions above. |
| `newborns` | The floor, plus every child under 1, each for a full year. |
| `uninsured` | The floor, plus everyone under 26 who is uninsured. |
| `uninsured_wide` | As `uninsured`, plus people under 26 in the "reports Medicaid or CHIP" class. |
| `marketplace` | As `uninsured`, plus everyone under 26 in the Marketplace class. |
| `employer_25` | As `marketplace`, plus people under 26 in the employer class who live in a randomly drawn quarter of all households. |
| `employer_50` | As `marketplace`, with half of all households drawn. |
| `everyone` | Everyone under 26. |

The chain `floor`, `uninsured`, `marketplace`, `employer_25`, `employer_50`, `everyone` is nested: each case contains the one before. `newborns` and `uninsured_wide` are side cases. The household draw is seeded and shared by a household's members.

No case short of `everyone` enrolls people in "reports Medicaid or CHIP" or "other coverage", apart from `uninsured_wide`, which adds the first, `newborns`, which adds every child under 1, and the few the floor's transitions reach. In `everyone` they appear as new enrollees at the full price.

`uninsured_wide` exists because of the mismatch described above. People in the "reports Medicaid or CHIP" class carry no cost in the model's accounting. Many of them reported it only for the prior calendar year, on records where the interview item was not asked, so whether they have any coverage in the reporting year is unknown. `uninsured_wide` extends enrollment to everyone under 26 in that class; the floor's rules already enroll a few of them in `uninsured`. The difference between the two cases is an enrollment sensitivity to that mismatch: the cost of enrolling the rest of them at the full price. It is not a bracket on the cost of covering people without coverage, and not a measure of what their coverage costs today.

The dataset stores a Medicaid take-up flag for every person. It was built for people eligible today, so the estimate does not use it for people eligible only through the new group: they enroll only if the case says so. People eligible through an existing group keep their stored flag, and a case can add them.

How to read the cases:

- **`newborns` is an annualized illustration, not the first year's cost.** It enrolls every child under 1 for a full year. In the group's first year only children born on or after the start date are enrolled automatically at birth, for the months after birth. The dataset also has fewer children under 1 than the Census Bureau projects for 2029, and its age mix differs from Census's.
- **The other cases are enrollment scenarios, not a timeline.** Automatic enrollment reaches only children born in a State on or after the start date, and the State must let a parent disenroll such a child in writing if the child has other coverage that meets federal requirements. Everyone else under 26 enrolls by application or by State transfer (as from separate CHIP), unless already enrolled; children born abroad and people who move in must apply. Once enrolled, a person stays eligible until 26, or until they stop residing in the State, without income redeterminations (section 2(c), amending SSA 1902(e)(12)), so enrollment would build up over time. None of the cases models that path, so none is a bound on a later year.

No case prices a child who is enrolled and keeps private coverage, with Medicaid paying second.

## Two prices for a Medicaid enrollee

**The engine's allocation.** `medicaid_cost_if_enrolled` spreads each state's total Medicaid spending across enrollees in proportion to an index, `medicaid_slcsp_cost_index_filled`: the state's total, times the person's index, divided by the state's index-weighted enrollment (`medicaid_slcsp_state_denominator`). Version 2.2.2 builds the index in these steps:

1. *Base premium.* `slcsp_age_0` is a household variable: the monthly second-lowest-cost silver plan premium in the household's state and rating area, read for the first month of the year. It is the premium at age 0, except in New York and Vermont, where it is the base adult premium. It is zero where the rating area is unknown.
2. *Age-rated index.* The base premium times the person's age-curve multiplier (`slcsp_age_curve_multiplier`).
3. *Family-tier share.* `medicaid_slcsp_family_tier_person_share` is the base premium times a family-tier multiplier (`medicaid_slcsp_family_tier_multiplier`), divided by the number of Medicaid enrollees in the tax unit. It can be positive only in New York and Vermont, the states with family-tier rating.
4. *Index before fallbacks.* `medicaid_slcsp_cost_index` is the family-tier share where that is positive, and the age-rated index otherwise.
5. *Fallbacks.* `medicaid_slcsp_cost_index_filled` keeps that index where it is positive. Elsewhere it takes `medicaid_slcsp_state_average_cost_index`, the average of the positive indexes in the state, weighted by `person_weight` over everyone in the state, enrolled or not. Where nobody in the state with a positive weight has a positive index, that average is set to 1.

Two things make this price high for a child or a young adult:

- The total includes spending on aged and disabled enrollees and long-term care, and age rating gives a child a large fraction of an adult's index. A child therefore carries a share of costs that children do not incur.
- The price per enrollee is the state's total divided by the enrollment the model produces. Where the model enrolls fewer people than the state's administrative count, every price is higher in proportion. The benchmark comparison shows the gap.

Two adjustments apply:

- *Growth.* The engine holds its state totals flat after fiscal 2023. They are grown by the increase CMS projects in Medicaid spending per enrollee from calendar 2024 to 2029 (National Health Expenditure projections 2025-2034, Table 17). That series pools all enrollees. Its rise from 2024 to 2025, while enrollment fell after the pandemic unwinding, suggests a change in who is enrolled more than in the cost of a given person, so it may overstate growth in the cost of a child. The year from fiscal 2023 to calendar 2024 is not grown, which works the other way.
- *Price base.* A person's price is their state's grown total, times their index, divided by the state's index-weighted enrollment in the lookback run (2025 rules) at the dataset's 2024 weights. The engine's default divides by baseline enrollment in the simulation year, which would raise every price when the 2027 community engagement requirement shrinks enrollment. Either way the price rests on the model's own enrollment, which is below administrative counts; the benchmark comparison shows the gap.

Where the family-tier share is positive, a person's index can change when another member of the tax unit enrolls. The tables report that repricing of existing enrollees separately.

**MACPAC group rates.** `medikids_group_rate` prices a person by age:

- *Under 19:* the state's child-group spending per enrollee from the engine's parameters, rescaled so that the national average equals MACPAC's fiscal 2023 child benefit spending per full-year-equivalent enrollee, all enrollees ($4,040; MACStats February 2026, Exhibit 22). The engine's parameters divide fiscal 2022 spending by people ever enrolled in the year, which understates the cost of a full year. MACPAC's child group leaves out children who qualify through disability and Medicaid-expansion CHIP, and benefit spending leaves out administration and disproportionate share hospital payments.
- *19 to 25:* MACPAC's fiscal 2023 national benefit spending per full-year-equivalent enrollee in the "other adult" group, all enrollees ($5,757). This is a choice, not the engine's grouping: the engine puts ACA adult-group members in its expansion-adult group. The national rate is used because the engine's state figures for this group have gaps. Two higher MACPAC rates are reported as sensitivities: the "other adult" rate for full-benefit enrollees ($6,817), which matches the bill's requirement that the new group receive full benefits, and the new adult group ($8,021). The "other adult" group is mostly parents, caretakers and pregnant people; the new adult group spans ages 19 to 64. MACPAC publishes no rate by age. Each sensitivity changes the fiscal 2023 rate only; the growth factor, enrollment and match rates stay fixed.

Both rates grow from fiscal 2023 to 2029 at the average annual rate CBO projects for federal spending per enrollee in the matching category over fiscal 2025 to 2029 (February 2026 Medicaid baseline), applied over all six years. The 19-to-25 rates all use the trend for CBO's traditional adult category. CBO's rate is per average monthly enrollee, including partial-benefit enrollees, and covers federal spending only; applying it to federal and state spending assumes the federal share holds steady. Carrying it back over fiscal 2023 to 2025 replaces the rise CMS shows in spending per enrollee in 2024 and 2025 with CBO's later trend. The CMS factor for the engine's allocation starts at the calendar 2024 level, so it includes the 2024-to-2025 rise but not the 2023-to-2024 one, and the two prices grow differently.

The group rates rest on what Medicaid spends on children. Neither price is the cost of the children who would switch: privately insured children are healthier on average than children in Medicaid today.

Separate-CHIP spending is the engine's fiscal 2024 state spending per enrollee, grown by CMS's projected CHIP spending per enrollee from 2024 to 2029. That series pools all CHIP enrollees, including Medicaid-expansion CHIP, and stands in for separate CHIP.

## Federal and state shares

Under current law the engine gives enrollees in its adult category the 90 percent rate and everyone else with a Medicaid category their state's regular rate, using fiscal 2026 rates for 2029. The estimate corrects three things in the baseline and under the bill:

- Version 2.2.2 gives the regular rate to people who pass the immigration test only through a state-funded route. Federal law pays nothing for them, so their share is zero, as in later `policyengine-us` versions.
- The engine leaves California's former foster youth group, a title XIX group, at zero. It draws the regular rate.
- The engine's adult category includes Wisconsin's BadgerCare adults, covered up to the poverty line under a section 1115 waiver, and gives them 90 percent. Wisconsin has not adopted the ACA expansion, and SSA 1905(y) pays 90 percent only for the ACA adult group, so they draw the state's regular rate. `medikids_in_aca_adult_group` treats any state whose adult income limit is below the ACA group's 138 percent as covering adults by waiver; in the engine's parameters for 2025 and 2029 that is Wisconsin alone, and the checks name the states they find.

Under the bill, people under 26 draw the rates described above; people 26 and over keep theirs.

The net federal figure adds the change in federal Medicaid cost, the federal share of CHIP spending replaced, premium tax credits, and federal Basic Health Program payments. The net state figure adds the change in state Medicaid cost and the state share of CHIP replaced. The tables reconcile both with the same sums taken a second way, per record. Neither is a full budget effect: other programs that read Medicaid enrollment (WIC, for one), employer premiums and the taxes on them, and administrative costs are left out.

## Population

The engine ages the dataset by scaling every household weight with total population growth. The Census Bureau projects the population under 26 to fall, so the default would overstate it in 2029. Weights in the reporting year are rescaled by one factor for all households, so that the population under 26 equals the Census Bureau's July 2025 estimate carried to 2029 at the rate of change in its 2023 projections. The age mix within the under-26 population stays as the dataset has it.

## Checks

[`medikids_act/checks.py`](../medikids_act/checks.py) runs on the outputs of every national run and fails loudly:

- the lookback flags and the price base reached the run they were meant for; the enrollment input saved with each case equals the case's mask recomputed from the baseline arrays (input agreement: the engine's own enrollment is checked against it in the items below);
- every person has one coverage class, the classes sum to the population under 26, and the population equals its target;
- federal plus state equals total, and each federal cost equals its cost times the federal share, for every person and every case;
- CHIP federal plus state equals CHIP spending for every person, and the federal part lies between zero and the cost;
- no state's adult category reaches above 138 percent of poverty in the reporting year; the 90 percent rate goes to somebody, only to enrollees in the ACA adult group, and never in a state that covers adults by waiver; and at baseline every matched enrollee in the ACA adult group draws it;
- in `floor`, `uninsured` and `uninsured_wide`, where no modeled premium tax credit recipient switches (a few people who report Marketplace coverage regain Medicaid through the community engagement exception), premium tax credits equal the baseline for every tax unit, and the engine's subsidy flag (`person_receives_aca`) equals it for every person (the model has no Marketplace plan-enrollment variable);
- in `floor`, the engine's premium-payment flag (`pays_aca_premium`) equals the baseline for every person; Medicaid spending changes by exactly the new enrollees' cost, plus family-tier repricing at engine prices, in every state; and the federal share moves only for enrollees under 26 who are outside the 2025 plan or had no federal share at baseline;
- every baseline enrollee under 26 in separate CHIP or the Basic Health Program, by the engine's own enrollment flags, is enrolled in Medicaid in every case, and nobody under 26 remains in either program;
- every new enrollee is named by the case or regains Medicaid through the community engagement exception, nobody loses Medicaid, and nobody 26 or over gains it;
- along each nested pair of cases, enrollment grows by exactly the people the larger case adds, costs rise, and premium tax credits do not rise;
- anyone enrolled in both the baseline and a case costs the same in both, unless a relative's enrollment changed in a family-tier state;
- enrollees 26 and over keep their federal share, and so do enrollees under 26 who have a matched group at baseline and are inside the 2025 plan;
- the 100 percent rate reaches every enrollee under 26 outside the 2025 plan and nobody else, and the alternative readings bracket the primary one as their definitions imply;
- every stage ran on the same clean code commit and the same certified dataset file, by its hash.

The tests in [`tests/`](../tests) check the reform on single households against the bill text, and the cases and classification with property-based tests. [`medikids_act/benchmarks.py`](../medikids_act/benchmarks.py) lists the outside figures the baseline is compared with.

## Departures from the certified model

Beyond the bill itself, the estimate changes four things in the baseline run and every case run:

1. the federal share of state-funded coverage (zero), of California's former foster youth (regular) and of Wisconsin's waiver adults (regular);
2. growth in the Medicaid and CHIP calibration totals;
3. the price base for the engine's allocation;
4. the population under 26.

None is read by an eligibility, enrollment or premium tax credit formula, or by a CHIP eligibility or enrollment formula (CHIP growth does feed the engine's CHIP spending per enrollee). A household test asserts that the first two leave those outcomes unchanged; the last two are inputs set only in the national runs.

## Known limits

- **Take-up is frozen at 2024.** Coverage and take-up flags are replayed against 2029 rules.
- **The model's coverage counts differ from administrative and survey counts.** Its uninsured count is lower than the survey's, for the reason given above. Modeled separate-CHIP and Marketplace enrollment under 26 are compared with administrative counts in the benchmark comparison, which is kept with the results. The cases built on those classes inherit the differences; `everyone` depends on them least.
- **State-funded coverage is thin in the model.** The engine's rules and the dataset's immigration statuses show few enrollees under 26 in state-funded coverage, so the shift of that coverage to the federal match is small here.
- **The dataset's age mix under 26 differs from the Census Bureau's**, before and after the population rescaling.
- **Incomes outrun the poverty line.** Version 2.2.2 grows weighted incomes by national totals and weights by population, so incomes rise slightly too fast against the poverty line by 2029. Fewer people look eligible under current law, and more fall into the 100 percent group.
- **Marketplace premiums after 2026 are extrapolated**, and the premium tax credit schedule is the 2026 one.
- **Basic Health Program payments are the engine's proxy** for the 2026 CMS federal payment method, computed for each tax unit with at least one Basic Health Program enrollee: zero if the tax unit fails the premium tax credit income test; otherwise the adjusted reference premium minus the tax unit's required contribution (its income for the credit times the applicable percentage), floored at zero, times the income reconciliation factor and the 95 percent federal payment rate. It uses each tax unit's own income instead of CMS's averages over income bands within each rate cell, and sets the cost-sharing component to zero. Later CMS payment rules are not applied, among them the rule that from plan year 2027 only citizens and eligible noncitizens count in federal payment calculations (CMS fact sheet on the 2027 Notice of Benefit and Payment Parameters). The state side of Basic Health Program financing is left out.
- **Match rates are fiscal 2026 rates.**
- **Not modeled:** the cost of benefits the bill extends to 26, administrative costs, provider payment, state responses, births and aging over time, and the exceptions to the SSA 1903(v)(5) payment bar.
