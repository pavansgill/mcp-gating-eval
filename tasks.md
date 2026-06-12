# just-calculate-mcp Evaluation Task Suite

---

## arith_add
**Prompt**: What is 15 plus 27?
**Expected Tools**: simple_arithmetic
**Expected Answer**: 42
**Tolerance**: 0.001
**Category**: arithmetic
**Multi-step**: false

---

## arith_round
**Prompt**: Round 3.7 to the nearest whole number.
**Expected Tools**: rounding
**Expected Answer**: 4
**Tolerance**: 0.001
**Category**: arithmetic
**Multi-step**: false

---

## arith_modulo
**Prompt**: What is the remainder when 17 is divided by 5?
**Expected Tools**: modular_arithmetic
**Expected Answer**: 2
**Tolerance**: 0.001
**Category**: number_theory
**Multi-step**: false

---

## power_sqrt
**Prompt**: What is the square root of 144?
**Expected Tools**: power_root
**Expected Answer**: 12.0
**Tolerance**: 0.001
**Category**: powers
**Multi-step**: false

---

## power_exp
**Prompt**: What is 2 to the power of 10?
**Expected Tools**: power_root
**Expected Answer**: 1024
**Tolerance**: 0.001
**Category**: powers
**Multi-step**: false

---

## trig_sin
**Prompt**: What is the sine of 30 degrees?
**Expected Tools**: trigonometry
**Expected Answer**: 0.5
**Tolerance**: 0.001
**Category**: trig
**Multi-step**: false

---

## trig_cos
**Prompt**: What is the cosine of 60 degrees?
**Expected Tools**: trigonometry
**Expected Answer**: 0.5
**Tolerance**: 0.001
**Category**: trig
**Multi-step**: false

---

## stat_mean
**Prompt**: What is the mean of the numbers 2, 4, 6, 8, and 10?
**Expected Tools**: descriptive_stats
**Expected Answer**: 6
**Tolerance**: 0.001
**Category**: statistics
**Multi-step**: false

---

## stat_median
**Prompt**: Find the median of the dataset: 3, 1, 4, 1, 5.
**Expected Tools**: descriptive_stats
**Expected Answer**: 3
**Tolerance**: 0.001
**Category**: statistics
**Multi-step**: false

---

## combo_choose
**Prompt**: In how many ways can you choose 3 items from a group of 10?
**Expected Tools**: combinatorics
**Expected Answer**: 120
**Tolerance**: 0.001
**Category**: combinatorics
**Multi-step**: false

---

## num_theory_gcd
**Prompt**: What is the greatest common divisor of 48 and 18?
**Expected Tools**: number_theory
**Expected Answer**: 6
**Tolerance**: 0.001
**Category**: number_theory
**Multi-step**: false

---

## num_theory_lcm
**Prompt**: What is the least common multiple of 12 and 15?
**Expected Tools**: number_theory
**Expected Answer**: 60
**Tolerance**: 0.001
**Category**: number_theory
**Multi-step**: false

---

## finance_pv
**Prompt**: What is the present value of $1000 received in 10 years, assuming a 5% annual discount rate?
**Expected Tools**: present_future_value
**Expected Answer**: 613.9133
**Tolerance**: 0.01
**Category**: finance
**Multi-step**: false

---

## geo_circle_area
**Prompt**: What is the area of a circle with radius 5? Give a number.
**Expected Tools**: area_2d
**Expected Answer**: 78.5398
**Tolerance**: 0.001
**Category**: geometry
**Multi-step**: false

---

## geo_sphere_volume
**Prompt**: What is the volume of a sphere with radius 3?
**Expected Tools**: volume_3d
**Expected Answer**: 113.0973
**Tolerance**: 0.001
**Category**: geometry
**Multi-step**: false

---

## prog_base_convert
**Prompt**: Convert the decimal number 28 to hexadecimal.
**Expected Tools**: base_convert
**Expected Answer**: 0x1c
**Category**: programmer
**Multi-step**: false

---

## unit_convert_speed
**Prompt**: Convert 100 kilometers per hour to meters per second.
**Expected Tools**: unit_convert
**Expected Answer**: 27.7778
**Tolerance**: 0.001
**Category**: unit_convert
**Multi-step**: false

---

## linalg_dot
**Prompt**: What is the dot product of vectors [1, 2, 3] and [4, 5, 6]?
**Expected Tools**: vector_ops
**Expected Answer**: 32
**Tolerance**: 0.001
**Category**: linear_algebra
**Multi-step**: false

---

## prob_binomial
**Prompt**: In a fair coin tossed 5 times, what is the probability of getting exactly 2 heads? Give a decimal.
**Expected Tools**: distribution
**Expected Answer**: 0.3125
**Tolerance**: 0.001
**Category**: probability
**Multi-step**: false

---

## multi_area_then_hex
**Prompt**: A circle has radius 3. What is its area expressed as a decimal, rounded to the nearest whole number, and then convert that whole number to hexadecimal?
**Expected Tools**: area_2d, base_convert
**Expected Answer**: 0x1c
**Category**: geometry
**Multi-step**: true

---

## multi_mean_then_choose
**Prompt**: The dataset is [2, 4, 6, 8]. First find the mean, then compute how many ways you can choose 2 items from that many items.
**Expected Tools**: descriptive_stats, combinatorics
**Expected Answer**: 10
**Tolerance**: 0.001
**Category**: statistics
**Multi-step**: true

---

## multi_stat_correlation
**Prompt**: What is the Pearson correlation coefficient between x=[1,2,3,4,5] and y=[2,4,6,8,10]?
**Expected Tools**: correlation
**Expected Answer**: 1.0
**Tolerance**: 0.001
**Category**: statistics
**Multi-step**: false

---

## distractor_distance
**Prompt**: How far apart are the points (0, 0) and (3, 4)?
**Expected Tools**: distance_2d
**Expected Answer**: 5.0
**Tolerance**: 0.001
**Category**: geometry
**Multi-step**: false

---

## distractor_modulo_vs_arith
**Prompt**: What is 100 divided by 7, and what is the remainder?
**Expected Tools**: modular_arithmetic
**Expected Answer**: 2
**Tolerance**: 0.001
**Category**: number_theory
**Multi-step**: false
