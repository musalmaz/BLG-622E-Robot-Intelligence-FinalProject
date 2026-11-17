# Faz 8 results

Success = object held 4 cm above the table for 2 s. Intervals: 95% Wilson. p: exact McNemar test against `full` on identical (shape, thickness, seed) episodes.

## Ablations

| condition | n | success [95% CI] | vs full (only full / only cond / p) | steps | corrections/ep |
|---|---|---|---|---|---|
| full: full system (noisy depth, learned monitor, recovery, grip 20 mm) | 500 | 493/500 = 98.6% [97.1, 99.3] | - | 478 | 0.11 |
| no_recovery: no correction (recovery off) | 500 | 475/500 = 95.0% [92.7, 96.6] | 20 / 2 / 0.000 | 445 | 0.00 |
| no_torque: joint torques hidden from the monitor | 500 | 312/500 = 62.4% [58.1, 66.5] | 182 / 1 / 0.000 | 740 | 1.29 |
| no_width: gripper opening hidden (monitor + grasp check) | 500 | 491/500 = 98.2% [96.6, 99.1] | 3 / 1 / 0.625 | 481 | 0.12 |
| no_torque_width: torques and gripper opening hidden | 500 | 254/500 = 50.8% [46.4, 55.2] | 240 / 1 / 0.000 | 942 | 2.05 |
| monitor_rule: rule-based monitor instead of learned | 500 | 492/500 = 98.4% [96.9, 99.2] | 3 / 2 / 1.000 | 472 | 0.09 |
| planner_rule: rule planner (shape -> strategy) | 500 | 479/500 = 95.8% [93.7, 97.2] | 19 / 5 / 0.007 | 512 | 0.96 |
| planner_nogeom: planner without measured shape (always `mid`) | 500 | 475/500 = 95.0% [92.7, 96.6] | 23 / 5 / 0.001 | 526 | 1.03 |
| oracle: perception: oracle, LEARNED monitor (monitor false alarms, see notes) | 500 | 92/500 = 18.4% [15.2, 22.0] | 402 / 1 / 0.000 | 1026 | 3.07 |
| sgbm: perception: stereo SGBM | 500 | 475/500 = 95.0% [92.7, 96.6] | 23 / 5 / 0.001 | 501 | 0.27 |
| oracle_monrule: perception: oracle, rule monitor | 500 | 500/500 = 100.0% [99.2, 100.0] | 0 / 7 / 0.016 | 380 | 0.01 |
| oracle_monnone: perception: oracle, no monitor/recovery | 500 | 500/500 = 100.0% [99.2, 100.0] | 0 / 7 / 0.016 | 380 | 0.01 |
| open_loop: BASELINE open loop: one measurement, push distance computed once, no re-measure/verify/grasp check/monitor/recovery | 500 | 429/500 = 85.8% [82.5, 88.6] | 68 / 4 / 0.000 | 398 | 0.00 |
| open_loop_sgbm: BASELINE open loop, SGBM stereo (compare with `sgbm`) | 500 | 425/500 = 85.0% [81.6, 87.9] | 72 / 4 / 0.000 | 398 | 0.00 |
| slide_open: BASELINE Slide-like: fixed 14 mm overhang, open loop, no monitor/recovery | 500 | 366/500 = 73.2% [69.2, 76.9] | 128 / 1 / 0.000 | 400 | 0.00 |
| slide_verify: BASELINE Slide-like: fixed 14 mm overhang, push verified, no monitor/recovery | 500 | 436/500 = 87.2% [84.0, 89.8] | 60 / 3 / 0.000 | 445 | 0.00 |

## Ablations by thickness (success / n)

| condition | 2 mm | 3 mm | 5 mm | 7 mm | 10 mm |
|---|---|---|---|---|---|
| full | 97/100 | 98/100 | 100/100 | 100/100 | 98/100 |
| no_recovery | 98/100 | 88/100 | 95/100 | 97/100 | 97/100 |
| no_torque | 92/100 | 75/100 | 55/100 | 44/100 | 46/100 |
| no_width | 98/100 | 98/100 | 98/100 | 99/100 | 98/100 |
| no_torque_width | 91/100 | 66/100 | 42/100 | 25/100 | 30/100 |
| monitor_rule | 99/100 | 97/100 | 100/100 | 98/100 | 98/100 |
| planner_rule | 90/100 | 91/100 | 98/100 | 100/100 | 100/100 |
| planner_nogeom | 81/100 | 96/100 | 100/100 | 99/100 | 99/100 |
| oracle | 26/100 | 21/100 | 14/100 | 15/100 | 16/100 |
| sgbm | 94/100 | 96/100 | 95/100 | 97/100 | 93/100 |
| oracle_monrule | 100/100 | 100/100 | 100/100 | 100/100 | 100/100 |
| oracle_monnone | 100/100 | 100/100 | 100/100 | 100/100 | 100/100 |
| open_loop | 86/100 | 71/100 | 89/100 | 90/100 | 93/100 |
| open_loop_sgbm | 85/100 | 72/100 | 88/100 | 91/100 | 89/100 |
| slide_open | 73/100 | 52/100 | 75/100 | 82/100 | 84/100 |
| slide_verify | 92/100 | 73/100 | 89/100 | 91/100 | 91/100 |

## Ablations by shape (success / n)

| condition | box | disk |
|---|---|---|
| full | 246/250 = 98.4% [96.0, 99.4] | 247/250 = 98.8% [96.5, 99.6] |
| no_recovery | 228/250 = 91.2% [87.0, 94.1] | 247/250 = 98.8% [96.5, 99.6] |
| no_torque | 153/250 = 61.2% [55.0, 67.0] | 159/250 = 63.6% [57.5, 69.3] |
| no_width | 243/250 = 97.2% [94.3, 98.6] | 248/250 = 99.2% [97.1, 99.8] |
| no_torque_width | 130/250 = 52.0% [45.8, 58.1] | 124/250 = 49.6% [43.5, 55.8] |
| monitor_rule | 245/250 = 98.0% [95.4, 99.1] | 247/250 = 98.8% [96.5, 99.6] |
| planner_rule | 240/250 = 96.0% [92.8, 97.8] | 239/250 = 95.6% [92.3, 97.5] |
| planner_nogeom | 236/250 = 94.4% [90.8, 96.6] | 239/250 = 95.6% [92.3, 97.5] |
| oracle | 66/250 = 26.4% [21.3, 32.2] | 26/250 = 10.4% [7.2, 14.8] |
| sgbm | 229/250 = 91.6% [87.5, 94.4] | 246/250 = 98.4% [96.0, 99.4] |
| oracle_monrule | 250/250 = 100.0% [98.5, 100.0] | 250/250 = 100.0% [98.5, 100.0] |
| oracle_monnone | 250/250 = 100.0% [98.5, 100.0] | 250/250 = 100.0% [98.5, 100.0] |
| open_loop | 210/250 = 84.0% [78.9, 88.0] | 219/250 = 87.6% [82.9, 91.1] |
| open_loop_sgbm | 204/250 = 81.6% [76.3, 85.9] | 221/250 = 88.4% [83.8, 91.8] |
| slide_open | 166/250 = 66.4% [60.3, 72.0] | 200/250 = 80.0% [74.6, 84.5] |
| slide_verify | 202/250 = 80.8% [75.5, 85.2] | 234/250 = 93.6% [89.9, 96.0] |

## Failure breakdown (episodes)

| condition | failures | breakdown |
|---|---|---|
| full | 7 | safety:robot_table_force: 7 |
| no_recovery | 25 | fail:push_verify_failed: 13, fail:hold: 6, fail:close: 6 |
| no_torque | 188 | safety:robot_table_force: 186, None: 1, fail:overshoot_unrecoverable: 1 |
| no_width | 9 | safety:robot_table_force: 9 |
| no_torque_width | 246 | safety:robot_table_force: 243, fail:overshoot_unrecoverable: 2, None: 1 |
| monitor_rule | 8 | safety:robot_table_force: 8 |
| planner_rule | 21 | safety:robot_table_force: 20, fail:no_contact_budget: 1 |
| planner_nogeom | 25 | safety:robot_table_force: 12, fail:push_timeout: 5, fail:no_contact_budget: 4, None: 3, fail:push: 1 |
| oracle | 408 | safety:robot_table_force: 340, fail:hold: 27, None: 17, fail:grasp_fail_budget: 14, fail:no_contact_budget: 4, fail:close: 3, fail:miss_budget: 3 |
| sgbm | 25 | safety:robot_table_force: 17, fail:push_verify_failed: 4, None: 3, fail:hold: 1 |
| oracle_monrule | 0 |  |
| oracle_monnone | 0 |  |
| open_loop | 71 | fail:hold: 71 |
| open_loop_sgbm | 75 | fail:hold: 75 |
| slide_open | 134 | fail:hold: 134 |
| slide_verify | 64 | fail:hold: 32, fail:push_verify_failed: 20, fail:close: 11, safety:robot_table_force: 1 |
| gen_seen | 31 | None: 15, safety:robot_table_force: 5, fail:push: 5, fail:push_timeout: 3, fail:no_contact_budget: 3 |
| gen_unseen_instance | 19 | None: 10, safety:robot_table_force: 4, fail:push: 2, fail:no_contact_budget: 2, fail:push_timeout: 1 |
| gen_unseen_class | 47 | None: 18, fail:push_timeout: 10, fail:push: 8, fail:no_contact_budget: 7, safety:robot_table_force: 4 |
| gen_knife | 178 | None: 111, fail:no_contact_budget: 19, fail:push_verify_failed: 16, fail:push: 13, fail:push_timeout: 10, safety:robot_table_force: 8, fail:overshoot_unrecoverable: 1 |

## Generalisation (full system, box shape, FlatLab pools)

| pool | n | success [95% CI] | 2 mm | 3 mm | 5 mm | 7 mm | 10 mm |
|---|---|---|---|---|---|---|---|
| seen objects | 250 | 219/250 = 87.6% [82.9, 91.1] | 47/50 | 34/50 | 44/50 | 45/50 | 49/50 |
| unseen instances | 250 | 231/250 = 92.4% [88.4, 95.1] | 48/50 | 35/50 | 49/50 | 50/50 | 49/50 |
| unseen classes (Painting, Cutting_Board) | 250 | 203/250 = 81.2% [75.9, 85.6] | 47/50 | 31/50 | 32/50 | 43/50 | 50/50 |
| knife (procedural) | 250 | 72/250 = 28.8% [23.5, 34.7] | 34/50 | 24/50 | 7/50 | 3/50 | 4/50 |

unseen instances: 92.4% vs seen 87.6% (difference +4.8 points; unpaired)

unseen classes (Painting, Cutting_Board): 81.2% vs seen 87.6% (difference -6.4 points; unpaired)

knife (procedural): 28.8% vs seen 87.6% (difference -58.8 points; unpaired)

## DexDiff-like scenarios (full system, grip_20; success = held 4 cm above the table for 2 s)

| scenario | n | success [95% CI] | 2 mm | 5 mm | 10 mm | box | disk |
|---|---|---|---|---|---|---|---|
| basic | 300 | 296/300 = 98.7% [96.6, 99.5] | 99/100 = 99.0% [94.6, 99.8] | 99/100 = 99.0% [94.6, 99.8] | 98/100 = 98.0% [93.0, 99.4] | 147/150 = 98.0% [94.3, 99.3] | 149/150 = 99.3% [96.3, 99.9] |
| empty | 300 | 295/300 = 98.3% [96.2, 99.3] | 97/100 = 97.0% [91.5, 99.0] | 100/100 = 100.0% [96.3, 100.0] | 98/100 = 98.0% [93.0, 99.4] | 148/150 = 98.7% [95.3, 99.6] | 147/150 = 98.0% [94.3, 99.3] |
| broad | 300 | 199/300 = 66.3% [60.8, 71.4] | 63/100 = 63.0% [53.2, 71.8] | 67/100 = 67.0% [57.3, 75.4] | 69/100 = 69.0% [59.4, 77.2] | 54/150 = 36.0% [28.8, 43.9] | 145/150 = 96.7% [92.4, 98.6] |
| surround | 300 | 291/300 = 97.0% [94.4, 98.4] | 93/100 = 93.0% [86.3, 96.6] | 99/100 = 99.0% [94.6, 99.8] | 99/100 = 99.0% [94.6, 99.8] | 145/150 = 96.7% [92.4, 98.6] | 146/150 = 97.3% [93.3, 99.0] |

Per scenario failure breakdown:

- basic: safety:robot_table_force: 4
- empty: safety:robot_table_force: 5
- broad: fail:push: 57, fail:no_contact_budget: 38, safety:robot_table_force: 5, None: 1
- surround: safety:robot_table_force: 8, None: 1

## DexDiff-like scenarios: baselines vs full system (success [95% CI]; p = exact McNemar vs full, same episodes)

| scenario | condition | n | success [95% CI] | 2 mm | 5 mm | 10 mm | box | disk | only full / only cond / p |
|---|---|---|---|---|---|---|---|---|---|
| basic | full | 300 | 296/300 = 98.7% [96.6, 99.5] | 99/100 = 99.0% [94.6, 99.8] | 99/100 = 99.0% [94.6, 99.8] | 98/100 = 98.0% [93.0, 99.4] | 147/150 = 98.0% [94.3, 99.3] | 149/150 = 99.3% [96.3, 99.9] | - |
| basic | no_recovery | 300 | 293/300 = 97.7% [95.3, 98.9] | 100/100 = 100.0% [96.3, 100.0] | 96/100 = 96.0% [90.2, 98.4] | 97/100 = 97.0% [91.5, 99.0] | 143/150 = 95.3% [90.7, 97.7] | 150/150 = 100.0% [97.5, 100.0] | 5 / 2 / 0.453 |
| basic | open_loop | 300 | 267/300 = 89.0% [85.0, 92.1] | 85/100 = 85.0% [76.7, 90.7] | 89/100 = 89.0% [81.4, 93.7] | 93/100 = 93.0% [86.3, 96.6] | 131/150 = 87.3% [81.1, 91.7] | 136/150 = 90.7% [84.9, 94.4] | 32 / 3 / 0.000 |
| basic | slide_verify | 300 | 271/300 = 90.3% [86.5, 93.2] | 92/100 = 92.0% [85.0, 95.9] | 88/100 = 88.0% [80.2, 93.0] | 91/100 = 91.0% [83.8, 95.2] | 129/150 = 86.0% [79.5, 90.7] | 142/150 = 94.7% [89.8, 97.3] | 27 / 2 / 0.000 |
| basic | slide_open | 300 | 232/300 = 77.3% [72.3, 81.7] | 73/100 = 73.0% [63.6, 80.7] | 75/100 = 75.0% [65.7, 82.5] | 84/100 = 84.0% [75.6, 89.9] | 108/150 = 72.0% [64.3, 78.6] | 124/150 = 82.7% [75.8, 87.9] | 64 / 0 / 0.000 |
| empty | full | 300 | 295/300 = 98.3% [96.2, 99.3] | 97/100 = 97.0% [91.5, 99.0] | 100/100 = 100.0% [96.3, 100.0] | 98/100 = 98.0% [93.0, 99.4] | 148/150 = 98.7% [95.3, 99.6] | 147/150 = 98.0% [94.3, 99.3] | - |
| empty | no_recovery | 300 | 290/300 = 96.7% [94.0, 98.2] | 98/100 = 98.0% [93.0, 99.4] | 95/100 = 95.0% [88.8, 97.8] | 97/100 = 97.0% [91.5, 99.0] | 142/150 = 94.7% [89.8, 97.3] | 148/150 = 98.7% [95.3, 99.6] | 7 / 2 / 0.180 |
| empty | open_loop | 300 | 268/300 = 89.3% [85.3, 92.3] | 86/100 = 86.0% [77.9, 91.5] | 89/100 = 89.0% [81.4, 93.7] | 93/100 = 93.0% [86.3, 96.6] | 131/150 = 87.3% [81.1, 91.7] | 137/150 = 91.3% [85.7, 94.9] | 30 / 3 / 0.000 |
| empty | slide_verify | 300 | 272/300 = 90.7% [86.8, 93.5] | 92/100 = 92.0% [85.0, 95.9] | 89/100 = 89.0% [81.4, 93.7] | 91/100 = 91.0% [83.8, 95.2] | 129/150 = 86.0% [79.5, 90.7] | 143/150 = 95.3% [90.7, 97.7] | 25 / 2 / 0.000 |
| empty | slide_open | 300 | 232/300 = 77.3% [72.3, 81.7] | 73/100 = 73.0% [63.6, 80.7] | 75/100 = 75.0% [65.7, 82.5] | 84/100 = 84.0% [75.6, 89.9] | 108/150 = 72.0% [64.3, 78.6] | 124/150 = 82.7% [75.8, 87.9] | 64 / 1 / 0.000 |
| broad | full | 300 | 199/300 = 66.3% [60.8, 71.4] | 63/100 = 63.0% [53.2, 71.8] | 67/100 = 67.0% [57.3, 75.4] | 69/100 = 69.0% [59.4, 77.2] | 54/150 = 36.0% [28.8, 43.9] | 145/150 = 96.7% [92.4, 98.6] | - |
| broad | no_recovery | 300 | 191/300 = 63.7% [58.1, 68.9] | 62/100 = 62.0% [52.2, 70.9] | 66/100 = 66.0% [56.3, 74.5] | 63/100 = 63.0% [53.2, 71.8] | 47/150 = 31.3% [24.5, 39.1] | 144/150 = 96.0% [91.5, 98.2] | 12 / 4 / 0.077 |
| broad | open_loop | 300 | 128/300 = 42.7% [37.2, 48.3] | 18/100 = 18.0% [11.7, 26.7] | 54/100 = 54.0% [44.3, 63.4] | 56/100 = 56.0% [46.2, 65.3] | 27/150 = 18.0% [12.7, 24.9] | 101/150 = 67.3% [59.5, 74.3] | 74 / 3 / 0.000 |
| broad | slide_verify | 300 | 180/300 = 60.0% [54.4, 65.4] | 55/100 = 55.0% [45.2, 64.4] | 63/100 = 63.0% [53.2, 71.8] | 62/100 = 62.0% [52.2, 70.9] | 43/150 = 28.7% [22.0, 36.4] | 137/150 = 91.3% [85.7, 94.9] | 23 / 4 / 0.000 |
| broad | slide_open | 300 | 104/300 = 34.7% [29.5, 40.2] | 12/100 = 12.0% [7.0, 19.8] | 37/100 = 37.0% [28.2, 46.8] | 55/100 = 55.0% [45.2, 64.4] | 23/150 = 15.3% [10.4, 22.0] | 81/150 = 54.0% [46.0, 61.8] | 97 / 2 / 0.000 |
| surround | full | 300 | 291/300 = 97.0% [94.4, 98.4] | 93/100 = 93.0% [86.3, 96.6] | 99/100 = 99.0% [94.6, 99.8] | 99/100 = 99.0% [94.6, 99.8] | 145/150 = 96.7% [92.4, 98.6] | 146/150 = 97.3% [93.3, 99.0] | - |
| surround | no_recovery | 300 | 289/300 = 96.3% [93.6, 97.9] | 95/100 = 95.0% [88.8, 97.8] | 97/100 = 97.0% [91.5, 99.0] | 97/100 = 97.0% [91.5, 99.0] | 140/150 = 93.3% [88.2, 96.3] | 149/150 = 99.3% [96.3, 99.9] | 5 / 3 / 0.727 |
| surround | open_loop | 300 | 264/300 = 88.0% [83.8, 91.2] | 80/100 = 80.0% [71.1, 86.7] | 91/100 = 91.0% [83.8, 95.2] | 93/100 = 93.0% [86.3, 96.6] | 128/150 = 85.3% [78.8, 90.1] | 136/150 = 90.7% [84.9, 94.4] | 32 / 5 / 0.000 |
| surround | slide_verify | 300 | 276/300 = 92.0% [88.4, 94.6] | 92/100 = 92.0% [85.0, 95.9] | 91/100 = 91.0% [83.8, 95.2] | 93/100 = 93.0% [86.3, 96.6] | 134/150 = 89.3% [83.4, 93.3] | 142/150 = 94.7% [89.8, 97.3] | 21 / 6 / 0.006 |
| surround | slide_open | 300 | 244/300 = 81.3% [76.5, 85.3] | 75/100 = 75.0% [65.7, 82.5] | 84/100 = 84.0% [75.6, 89.9] | 85/100 = 85.0% [76.7, 90.7] | 117/150 = 78.0% [70.7, 83.9] | 127/150 = 84.7% [78.0, 89.6] | 54 / 7 / 0.000 |

Paired against `empty` (same shape, thickness, seed): only empty / only scenario / p

- basic: 1 / 2 / 1.000
- broad: 100 / 4 / 0.000
- surround: 7 / 3 / 0.344
