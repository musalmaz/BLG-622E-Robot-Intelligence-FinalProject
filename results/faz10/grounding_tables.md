# Phase 10: grounding on language-commanded scenes (100 scenes x 3 commands)


## Correct object (%)

| grounder | basic | synonym | descriptive | all |
|---|---|---|---|---|
| random | 31.0 (31/100) [23-41] | 30.0 (30/100) [22-40] | 19.0 (19/100) [13-28] | 26.7 (80/300) [22-32] |
| parser | 99.0 (99/100) [95-100] | 17.0 (17/100) [11-26] | 60.0 (60/100) [50-69] | 58.7 (176/300) [53-64] |
| vlm:gemma3:latest | 92.0 (92/100) [85-96] | 72.0 (72/100) [63-80] | 97.0 (97/100) [92-99] | 87.0 (261/300) [83-90] |
| vlm:gemma3:latest:text | 82.0 (82/100) [73-88] | 69.0 (69/100) [59-77] | 84.0 (84/100) [76-90] | 78.3 (235/300) [73-83] |
| vlm:qwen2.5vl:3b | 96.0 (96/100) [90-98] | 78.0 (78/100) [69-85] | 96.0 (96/100) [90-98] | 90.0 (270/300) [86-93] |
| vlm:qwen2.5vl:3b:text | 84.0 (84/100) [76-90] | 65.0 (65/100) [55-74] | 84.0 (84/100) [76-90] | 77.7 (233/300) [73-82] |
| oracle | 100.0 (100/100) [96-100] | 100.0 (100/100) [96-100] | 100.0 (100/100) [96-100] | 100.0 (300/300) [99-100] |

## End to end: correct object and picked up (%)

| grounder | basic | synonym | descriptive | all |
|---|---|---|---|---|
| random | 29.0 (29/100) [21-39] | 27.0 (27/100) [19-36] | 17.0 (17/100) [11-26] | 24.3 (73/300) [20-29] |
| parser | 93.0 (93/100) [86-97] | 16.0 (16/100) [10-24] | 57.0 (57/100) [47-66] | 55.3 (166/300) [50-61] |
| vlm:gemma3:latest | 87.0 (87/100) [79-92] | 67.0 (67/100) [57-75] | 91.0 (91/100) [84-95] | 81.7 (245/300) [77-86] |
| vlm:gemma3:latest:text | 78.0 (78/100) [69-85] | 65.0 (65/100) [55-74] | 80.0 (80/100) [71-87] | 74.3 (223/300) [69-79] |
| vlm:qwen2.5vl:3b | 91.0 (91/100) [84-95] | 73.0 (73/100) [64-81] | 90.0 (90/100) [83-94] | 84.7 (254/300) [80-88] |
| vlm:qwen2.5vl:3b:text | 81.0 (81/100) [72-87] | 62.0 (62/100) [52-71] | 78.0 (78/100) [69-85] | 73.7 (221/300) [68-78] |
| oracle | 94.0 (94/100) [88-97] | 94.0 (94/100) [88-97] | 94.0 (94/100) [88-97] | 94.0 (282/300) [91-96] |

## Paired comparisons (correct object, exact McNemar; b = only the first right, c = only the second right)

| comparison | tier | b | c | p |
|---|---|---|---|---|
| vlm:gemma3:latest vs parser | basic | 1 | 8 | 0.0391 |
| vlm:gemma3:latest vs parser | synonym | 62 | 7 | 4.1e-12 |
| vlm:gemma3:latest vs parser | descriptive | 38 | 1 | 1.46e-10 |
| vlm:gemma3:latest vs parser | all | 101 | 16 | 2.87e-16 |
| vlm:gemma3:latest vs vlm:gemma3:latest:text | basic | 15 | 5 | 0.0414 |
| vlm:gemma3:latest vs vlm:gemma3:latest:text | synonym | 17 | 14 | 0.72 |
| vlm:gemma3:latest vs vlm:gemma3:latest:text | descriptive | 15 | 2 | 0.00235 |
| vlm:gemma3:latest vs vlm:gemma3:latest:text | all | 47 | 21 | 0.00219 |
| vlm:gemma3:latest vs vlm:qwen2.5vl:3b | basic | 3 | 7 | 0.344 |
| vlm:gemma3:latest vs vlm:qwen2.5vl:3b | synonym | 5 | 11 | 0.21 |
| vlm:gemma3:latest vs vlm:qwen2.5vl:3b | descriptive | 3 | 2 | 1 |
| vlm:gemma3:latest vs vlm:qwen2.5vl:3b | all | 11 | 20 | 0.15 |
| vlm:gemma3:latest vs vlm:qwen2.5vl:3b:text | basic | 14 | 6 | 0.115 |
| vlm:gemma3:latest vs vlm:qwen2.5vl:3b:text | synonym | 22 | 15 | 0.324 |
| vlm:gemma3:latest vs vlm:qwen2.5vl:3b:text | descriptive | 14 | 1 | 0.000977 |
| vlm:gemma3:latest vs vlm:qwen2.5vl:3b:text | all | 50 | 22 | 0.00129 |
| vlm:gemma3:latest:text vs parser | basic | 1 | 18 | 7.63e-05 |
| vlm:gemma3:latest:text vs parser | synonym | 59 | 7 | 2.38e-11 |
| vlm:gemma3:latest:text vs parser | descriptive | 30 | 6 | 6.96e-05 |
| vlm:gemma3:latest:text vs parser | all | 90 | 31 | 7.48e-08 |
| vlm:gemma3:latest:text vs vlm:qwen2.5vl:3b | basic | 4 | 18 | 0.00434 |
| vlm:gemma3:latest:text vs vlm:qwen2.5vl:3b | synonym | 12 | 21 | 0.163 |
| vlm:gemma3:latest:text vs vlm:qwen2.5vl:3b | descriptive | 4 | 16 | 0.0118 |
| vlm:gemma3:latest:text vs vlm:qwen2.5vl:3b | all | 20 | 55 | 6.49e-05 |
| vlm:gemma3:latest:text vs vlm:qwen2.5vl:3b:text | basic | 7 | 9 | 0.804 |
| vlm:gemma3:latest:text vs vlm:qwen2.5vl:3b:text | synonym | 15 | 11 | 0.557 |
| vlm:gemma3:latest:text vs vlm:qwen2.5vl:3b:text | descriptive | 6 | 6 | 1 |
| vlm:gemma3:latest:text vs vlm:qwen2.5vl:3b:text | all | 28 | 26 | 0.892 |
| vlm:qwen2.5vl:3b vs parser | basic | 0 | 3 | 0.25 |
| vlm:qwen2.5vl:3b vs parser | synonym | 67 | 6 | 3.95e-14 |
| vlm:qwen2.5vl:3b vs parser | descriptive | 38 | 2 | 1.49e-09 |
| vlm:qwen2.5vl:3b vs parser | all | 105 | 11 | 2.11e-20 |
| vlm:qwen2.5vl:3b vs vlm:qwen2.5vl:3b:text | basic | 14 | 2 | 0.00418 |
| vlm:qwen2.5vl:3b vs vlm:qwen2.5vl:3b:text | synonym | 21 | 8 | 0.0241 |
| vlm:qwen2.5vl:3b vs vlm:qwen2.5vl:3b:text | descriptive | 14 | 2 | 0.00418 |
| vlm:qwen2.5vl:3b vs vlm:qwen2.5vl:3b:text | all | 49 | 12 | 1.97e-06 |
| vlm:qwen2.5vl:3b:text vs parser | basic | 0 | 15 | 6.1e-05 |
| vlm:qwen2.5vl:3b:text vs parser | synonym | 56 | 8 | 5.56e-10 |
| vlm:qwen2.5vl:3b:text vs parser | descriptive | 28 | 4 | 1.93e-05 |
| vlm:qwen2.5vl:3b:text vs parser | all | 84 | 27 | 5.46e-08 |

## Correct object per target kind (all tiers)

| grounder | book | card | coin | pen | plate |
|---|---|---|---|---|---|
| random | 33 (20/60) | 28 (17/60) | 32 (19/60) | 18 (11/60) | 22 (13/60) |
| parser | 45 (27/60) | 70 (42/60) | 63 (38/60) | 73 (44/60) | 42 (25/60) |
| vlm:gemma3:latest | 95 (57/60) | 78 (47/60) | 93 (56/60) | 70 (42/60) | 98 (59/60) |
| vlm:gemma3:latest:text | 30 (18/60) | 88 (53/60) | 92 (55/60) | 83 (50/60) | 98 (59/60) |
| vlm:qwen2.5vl:3b | 100 (60/60) | 85 (51/60) | 95 (57/60) | 75 (45/60) | 95 (57/60) |
| vlm:qwen2.5vl:3b:text | 28 (17/60) | 95 (57/60) | 93 (56/60) | 72 (43/60) | 100 (60/60) |
| oracle | 100 (60/60) | 100 (60/60) | 100 (60/60) | 100 (60/60) | 100 (60/60) |

Run on the target (the oracle's end-to-end ceiling): 94/100 = 94.0%

vlm:gemma3:latest: {'calls': 300, 'cached': 0, 'invalid': 0, 'errors': 0}

vlm:gemma3:latest:text: {'calls': 300, 'cached': 0, 'invalid': 0, 'errors': 0}

vlm:qwen2.5vl:3b: {'calls': 300, 'cached': 0, 'invalid': 0, 'errors': 0}

vlm:qwen2.5vl:3b:text: {'calls': 300, 'cached': 0, 'invalid': 0, 'errors': 0}
