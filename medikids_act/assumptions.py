"""Reporting year and policy assumptions for the MediKids inputs."""

YEAR = 2030
WAGE_INCREMENT = 1_000
READINGS = ("primary", "strict_v5", "adult_group_100", "adult_group_regular")

# Section 1902(a)(10)(A)(i)(X) as the bill would add it: "individuals who have
# not attained 26 years of age".
AGE_LIMIT = 26

# CHIP defines a child as under 19 (SSA 2110(c)(1)); the engine's child
# Medicaid groups stop at 18 as well.
CHILD_AGE_LIMIT = 19

# The date in the bill's new section 1905(ll): the 100 percent match applies
# only to people who would not have been eligible for full benefits under the
# State plan or waiver "as in effect on January 1, 2025".
LOOKBACK_DATE = "2025-01-01"

# The ACA adult group, SSA 1902(a)(10)(A)(i)(VIII), reaches 133 percent of the
# poverty line, 138 with the five-point income disregard. The expansion match
# applies only to people described in that group, so a person a state covered
# above this line under another authority draws the regular match.
ADULT_GROUP_INCOME_LIMIT = 1.38

# Seed for the household draw that imputes who is uninsured on records without
# the survey's at-interview coverage items. Keep this seed fixed across reporting years.
UNINSURED_SEED = 2029
