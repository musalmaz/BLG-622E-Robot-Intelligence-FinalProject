**BLG622E Robot Intelligence - Project Progress Report**

# Grasping Thin Objects with a Skill Library: Problem, Benchmark and Preliminary Results

Simulated Franka Panda. Sections 1–3: robosuite / MuJoCo. Section 4: Isaac Sim, with a learned skill and a system that uses only cameras and robot sensors. The skills are named A–E; Section 1.3 explains them.

---

## 1. Problem Statement

### 1.1 Motivation

A parallel-jaw gripper grasps an object by closing its fingers on two opposite faces. A thin object lying flat on a table (a book, a card, a coin, a plate rim, a pen) offers almost nothing to close on: the only graspable feature is the **edge height above the table**, h_e, which can be 2 mm. When the fingertips descend to the table and close, they slide over such a low edge and close on nothing.

In our simulation, a direct top-down pinch succeeds on a 2 mm round rod 20/20 times, but on a 2 mm flat book 0/20 times. The difficulty is therefore set by h_e and the cross-section, not by thickness alone. Humans solve this with non-prehensile pre-manipulation: slide the object over the table edge, lift a plate by its rim, pull a pen out of a holder along its axis, or tip a card against a wall. This project builds and evaluates such a system for a standard Panda hand.

### 1.2 Formal definition

**Scene and object.**
- A scene s ~ D contains one rigid thin object O on a table, possibly with fixtures: walls, a pen holder, a drawer.
- O has length L ≥ width W ≫ thickness t, a cross-section c ∈ {flat, cylindrical}, a pose (lying / upright) and a graspable edge height h_e.
- Mass, friction, size and pose are randomized per episode.
- The true state x_t (object pose, contacts) is **not observed**.

**Observations.** At 20 Hz the robot receives

  o_t = (I^L_t, I^R_t, q_t, τ_t, w_t, p^ee_t),

where:
- I^L, I^R: a calibrated stereo RGB pair (12 cm baseline).
- q: joint positions.
- τ: joint torques.
- w: gripper opening.
- p^ee: end-effector pose.

**Actions.** a_t = (Δp^ee, ΔR^ee, g_t): an operational-space Cartesian command plus a gripper command g_t ∈ {open, hold, close}. Horizon T = 2400 steps (120 s).

**Success.**

  S = 1  ⇔  ∃ an interval of 2 s in which z_bottom(O) − z_table ≥ 0.04 m,

and no safety violation occurred. A safety violation is a robot–table contact force > 40 N or any other robot contact > 80 N; it ends the episode.

**Skill-based formulation.**
- A library of skills K = {A direct pinch, A2 rim lift, B axial extraction, C edge slide, D wall lean}, described in Section 1.3.
- Each skill k ∈ K has:
  - an **applicability predicate** φ_k(f) ∈ {0, 1} on measured scene features f, encoding the physical preconditions;
  - a **phase controller** π_k (a finite-state machine of motion primitives);
  - a **recovery policy** ρ_k triggered by a failure monitor.
- The feature vector is f = g(o_0): edge height, L, W, t, cross-section, pose, distance to the free table edge, whether the path to the edge is blocked, walls, holder, lateral clearance.

The system must:

1. **Perceive**: estimate f̂ = g(o_0) from stereo.
2. **Select**: k̂ = σ(f̂, I) ∈ {k ∈ K : φ_k(f̂) = 1} ∪ {∅}, where ∅ means "report infeasible, do not move".
3. **Execute and monitor**: run π_k̂. A monitor m(o_{t−15:t}) ∈ {normal, failure types} triggers ρ_k̂: re-measure, re-check φ, re-select, restart.

**Objective.**

  max_{g, σ, {π_k, ρ_k}}  E_{s~D} [ S ]  for scenes where some skill can succeed,

and correct refusal (k̂ = ∅) on scenes where none can.

Secondary metrics:
- selection correctness (chosen skill succeeds on that scene, or correct refusal)
- failure detection F1, latency and false-alarm rate
- perception error
- safety stops

**Constraints (Panda hand).** Maximum opening 80 mm, finger width 20 mm, fingertip thickness ~10 mm. Single arm, no tool changes, no custom fingers.

### 1.3 The skills and the two systems

The letters A–E are short names for the skills, used throughout the report. Each skill is a different way of getting the fingers around a thin object:

| skill | what the robot does | for which objects | applicable when (φ_k) |
|---|---|---|---|
| **A, direct pinch** | Lowers the open hand around the object until a fingertip touches, backs off 1 mm and closes the fingers on the object's edges. The simplest grasp. | Objects whose edge is high enough to close on: pens and straws (round), thick books and disks (≥ 7 mm), short flat objects such as coins and small cards (the fingers close over the whole object). | edge height ≥ h_min (2 mm for round, 1.8 / 2.8 / 7 mm for flat objects up to 30 mm / up to 50 mm / longer), object narrower than the opening, lying |
| **A2, rim lift** | Tilts the hand to the slope of a plate's rim, slides the lower finger under the rim and pinches the rim. A variant of A for plates. | Plates and bowls with a raised rim. | a raised rim with a gap under it (≥ 18 mm) near the free table edge |
| **B, axial extraction** | Aligns the hand with the pen's axis, grasps the part sticking out of the holder and pulls the pen out along its axis. | A pen standing in a pen holder. | object in a holder with ≥ 22 mm exposed |
| **C, edge slide** | Pushes the object with a closed finger until part of it hangs over the table edge (20 mm), checks the overhang with the cameras, then grasps the overhanging part from above and below. | Thin flat objects (books, cards, disks 2–10 mm) that are too low for A. | object long enough to overhang 20 mm without falling, reachable, flat, nothing between the object and the edge |
| **D, wall lean** | Pushes or drags the object against a wall so that it tilts up, then grasps the raised edge. | A card or book in a drawer, where there is no free edge for C. | walls around the object (planned). Tested and found infeasible with the standard Panda fingers in simulation; out of scope. |
| **E, preparation** | Moves the object into a position where another skill applies (e.g. pushes a plate back to the table edge). | — | not implemented (future work) |

The project built two systems, compared throughout the report:

- **Edge-slide system ("C only")**: the first system. It always uses skill C, with stereo perception, a check of the overhang after each push, a failure monitor and recovery. It handles thin flat objects on an open table, but not pens, plates or pens in a holder.
- **Skill-based system**: the final system. It measures the scene, keeps only the skills whose applicability condition holds, chooses one (by default the first applicable in the order A > A2 > B > D > C, i.e. fewer contacts first) or reports the task infeasible, and runs it in a closed loop. C inside it is the edge-slide system above.

![Figure 1. Skill C (edge slide) on a 3 mm book, one frame at the end of each phase: the push brings 20 mm over the edge, the hand aligns under the overhang, inserts, closes and lifts.](figures/skill_edge_slide.png)

![Figure 2. Skill A (direct pinch) on a pen lying on the table: approach, descend until a fingertip touches, close, lift.](figures/skill_direct_pinch.png)

![Figure 3. Skill A2 (rim lift) on a service plate: the hand is pitched to the rim slope and the lower finger slides under the rim.](figures/skill_rim_lift.png)

![Figure 4. Skill B (axial extraction) on a pen in a holder: align with the measured pen axis, grasp the exposed part, pull along the axis.](figures/skill_axial_extract.png)

### 1.4 Research questions

- **RQ1 (perception):** how accurately can stereo vision measure thickness, pose and edge distance of 2–10 mm objects, and does perception error limit success?
- **RQ2 (failure detection):** can failures be detected online from observable signals only (torques, gripper width, perception), and does a learned detector beat rules?
- **RQ3 (closed loop):** how much does monitoring and recovery add over open-loop and verified execution?
- **RQ4 (selection):** does a vision-language model (VLM) choose strategies or skills better than a rule, and does it need the applicability filter?
- **RQ5 (skill library):** does a library of skills with geometric applicability filters extend the scenes that can be solved, compared with the single best skill (edge slide)?

---

## 2. Environment, Benchmark and Dataset

### 2.1 Simulator and robot

| item | setting |
|---|---|
| simulator | robosuite on MuJoCo, operational-space controller, 20 Hz control |
| robot | Franka Panda, standard parallel gripper |
| mount | facing the free (+y) table edge, base 58 cm below the table. The default robosuite mount cannot reach the horizontal pinch pose needed for edge slide (wrist joint limit). Pen-holder and wide-drawer scenes: base raised 30 cm (reach to the pen top). |
| gripper | default servo; plate and pen-holder scenes use a stiffer servo (~20 N per finger) |
| safety layer | table force > 40 N or other robot contact > 80 N → retreat and terminate |
| cameras | side stereo pair (−x view, 640×480, 12 cm baseline) used for C, chosen to avoid occlusion by the arm during pushing (mean visibility 97 % vs 43 % from front-top); overhead stereo pair for the pen, plate, holder and drawer scenes; best view selected per object |
| stereo | SGBM (CPU, ~40 ms) or Fast-FoundationStereo (GPU, ~195 ms); object and table textured for matching; object mask from simulator segmentation (an RGB U-Net mask is also implemented: thickness difference ≤ 0.01 mm) |
| other perception modes | oracle (true state) and noisy depth (simulated depth + stereo-like noise) for ablations |

![Figure 5. Simulation setup: the Panda faces the free (+y) table edge with its base below the table (left); a 3 mm book near the edge (right).](figures/setup.png)

![Figure 6. Stereo perception of a 3 mm book: left and right images of the side pair and the SGBM height map above the table (0–10 mm). The book stands out by its 3 mm.](figures/stereo.png)

### 2.2 Objects

| object | geometry | randomized |
|---|---|---|
| book (box, FlatLab textures) | 58–78 × 71–97 mm, t = 2, 3, 5, 7, 10 mm | size ±15 %, mass 5–30 g, friction 0.3–0.8, yaw, position |
| disk | diameter 51–69 mm, same thicknesses | same |
| pen | cylinder, diameter 6–10 mm, ~14 cm long | same; rolling friction |
| service plate | foot, well and sloped rim (modelled on a real service plate), diameter 17–23 cm, rim 22–28 mm | mass 0.10–0.25 kg |
| coin | diameter 21–29 mm, t = 2, 3 mm | same |
| small card / short card | 26–35 × 17–23 mm / 34–46 × 21–29 mm, t = 2, 3 mm | same |
| FlatLab pools (generalization) | books, magazines, photo albums, paintings, cutting boards (seen / unseen instance / unseen class) | — |

### 2.3 Benchmark scenes

| scene | content | skill that should work |
|---|---|---|
| flat_table | book or disk on an open table | C (thin), A (≥ 7 mm) |
| DexDiff-like scenarios | empty, basic (low wall behind), surround (walls on three sides), broad (object at the reach limit) | C |
| pen_table | pen lying on the table | A |
| plate_table | service plate | rim lift |
| pen_holder | pen upright or tilted in a textured holder | B |
| card_drawer | card / book in a four-walled drawer | D (none of A, B, C) |
| coin_table, small_card, short_card | short flat objects | A with the short-object threshold (C cannot: too short to overhang) |

The success criterion (2 s above 4 cm) follows FlatLab. The DexDiff-like scenarios mirror the layouts of that benchmark. Their published numbers come from a different robot, objects and training data, so they are not compared directly.

![Figure 7. Benchmark scenes and the skill expected to work in each. The drawer has no applicable skill; the system must refuse it.](figures/scenes.png)

### 2.4 Datasets built in the project

- **Failure dataset:** 1800 episodes (train 1200 / val 200 / test-seen 200 / test-unseen 200, ~770 k steps).
  - Collected with deliberate control perturbations: push height, speed, grasp offset.
  - Labels generated automatically from MuJoCo contacts and object pose: normal, no contact, overshoot, miss, grasp failure.
  - Model inputs are only observable signals (51 features per step); ground truth is used only for labels.
  - Test-unseen uses unseen objects, sizes and thicknesses.
- **SGBM failure dataset:** same splits and perturbations, collected with stereo perception, used to retrain the learned monitor.
- **Scene × skill matrix:**
  - Every executable skill forced on 180 scene instances, with one scene image each.
  - Ground truth for scoring selectors.

### 2.5 Baselines and protocol

- **Baselines:**
  - open-loop execution (one measurement, no verification, no monitoring)
  - a FlatLab "Slide"-like push with a fixed 14 mm overhang (open loop and verified)
  - the edge-slide system alone ("C only", Section 1.3)
  - rule-based vs. learned monitor
  - rule, logistic-regression, random, oracle and VLM selectors: local gemma3 4B and qwen2.5-vl 3B via Ollama on CPU; no cloud models
- **Protocol:**
  - All conditions are run on the same seeds, so they are paired episode by episode. Differences are tested with the exact McNemar test on the discordant pairs (episodes where only one of the two conditions succeeded).
  - **p** in the tables and text is the two-sided p-value of that test: the probability of a split of discordant pairs at least this uneven if the two conditions were equally good. p < 0.05 is read as a significant difference.
  - Rates are reported with 95 % Wilson intervals.
  - Design decisions were made on one seed range. Final numbers come from seed ranges never used for a decision (edge-slide system 900000+, skill-based system end to end 1100000+, short-object threshold 1200000+, language-commanded scenes 1300000+).
  - Every episode was run once; no repetition across seed sets.

---

## 3. Preliminary Results

### 3.1 Implementation

| component | implementation |
|---|---|
| C edge slide | FSM push → align → insert → close → lift → hold. Push stops when the measured overhang reaches 20 mm, with the center of mass at least 2 mm inside the edge. Push–look loop: retreat, re-measure on a clean image, re-push if short. |
| perception | stereo → depth → RANSAC table plane → thickness, pose, size, shape. For the skill-based system it adds class (box, disk, pen, plate), cross-section, upright pen axis and tip, holder, walls, blocked edge path, clearance. |
| monitors | rule-based (thresholds on observable signals) and learned GRU (64 units, 0.8 s window, 5-step confirmation) |
| recovery | C: per failure type (re-push, re-open and re-align), budget 2 per type and 4 per episode, then one replan. Other skills: open, back off, re-measure, re-check applicability, re-select, restart (2 retries). |
| skills | A direct pinch (touch-down, back off 1 mm, close), A2 rim lift (hand pitched to the rim slope, one finger under the rim), B axial extraction (align with the measured pen axis, grasp the exposed part, pull along the axis), C edge slide |
| applicability | A: h_e ≥ h_min(c, L), width ≤ 80 mm − margin, lying. C: non-empty overhang range, reachable, path to edge free, flat. Rim lift: lip gap ≥ 18 mm. B: in a holder, ≥ 22 mm exposed. |
| selectors | fixed priority rule (A > rim lift > B > D > C), logistic regression, VLM (filtered / unfiltered), oracle; for the language-commanded scenes object grounders: random, fixed-vocabulary parser, VLM (with / without the image), oracle |

**Which components run in each experiment.** Every skill runs in a closed loop, but C and the other skills use different mechanisms. All skill-based experiments, including the language-commanded scenes, use the final configuration: SGBM perception, rule monitor, recovery on.

| layer (all skills) | what is used |
|---|---|
| scene perception (once, at the start) | SGBM stereo depth, RANSAC table plane, object class and dimensions; object mask from simulator segmentation; the stereo pair (side or overhead) that sees most of the object. For a flat book or disk the side-camera estimator refines the measurement. |
| applicability filter and selector | geometric conditions φ_k, then the fixed-priority rule (A > A2 > B > C); no applicable skill → "infeasible" without moving |
| skill execution | a finite-state machine: each skill is a list of phases built from motion primitives |
| safety layer | robot–table force > 40 N or other contact > 80 N → retreat, episode ends (not recovered) |

| closed loop | **C, edge slide** | **A, A2, B** |
|---|---|---|
| loop type | failure-type-specific corrections inside the skill | restart of the whole skill after a fresh measurement |
| monitor | rule monitor with five failure types (no contact, overshoot, miss, grasp failure, perception lost), from the measured object position and thickness, the end-effector position and the gripper opening. A learned GRU monitor exists and performs the same; it was off in these runs. | one rule: during the holding phases the gripper opening falls below half of its value at closing for 5 steps in a row ("grasp lost"); plus the skill's own checks (miss, dropped, slipped, jammed, timeout) |
| verification | after every push: retreat, re-measure with SGBM, push again until the overhang reaches 20 mm | none |
| correction | by failure type: no contact → back off and push again; miss or grasp failure → open, re-align, re-insert, re-grasp; overshoot → unrecoverable | one type: open, back off 8 cm up, re-measure the scene with SGBM, re-check applicability, re-select a skill if needed, restart from the first phase |
| budget | 2 per failure type, 4 per episode, then one full restart | 2 restarts |

**How the failure monitors work.** A monitor watches the execution at 20 Hz and reports, for the current step, one of five classes: normal, no contact (the pusher misses the object), overshoot (the object is pushed too far, over the edge), miss (the fingers close on nothing) and grasp failure (slip, drop or excess rotation after closing). It uses only signals a real robot also has; the simulator's ground truth is used only to label the training data.

- **Rule monitor** (used in the final system). Four hand-set rules with thresholds tuned on the training split:
  - perception lost: the object estimate stops being refreshed for several steps while pushing or aligning (the object has left the camera view) → overshoot;
  - the pusher sweeps behind and past the object's measured position repeatedly without the object moving → no contact;
  - while closing, the gripper opening falls clearly below the measured object thickness → miss;
  - while lifting or holding, the same happens → grasp failure.
- **Learned monitor.**
  - *Input per step (51 features, normalized):*
    - the commanded action, the seven joint torques, the end-effector pose and the gripper opening;
    - the current phase (one-hot);
    - the latest perception estimate (valid and fresh flags, thickness and its uncertainty, position, yaw, measured overhang, distance to the edge);
    - the per-step changes of the kinematic and perception signals;
    - two counters: steps since the perception was last refreshed, and steps spent in the current phase.
  - *Model:* a GRU with 64 hidden units reads the last 16 steps (0.8 s), and a two-layer head outputs the class of the current step. The model is causal and runs online.
  - *Training:*
    - Data: the failure dataset (Section 2.4), 1800 episodes with deliberately injected execution errors (wrong push height or speed, grasp offsets). Each failure episode is labelled automatically from contacts and the object pose, with the step where the failure starts; steps from that point on carry the failure class.
    - Loss: cross-entropy with class weights proportional to 1/√frequency, and the normal class weighted 3× more to reduce false alarms.
    - Optimization: AdamW, 12 epochs. The epoch with the best validation macro-F1 is kept.
  - *Online use:* an alarm needs the same failure class 5 steps in a row. An overshoot is passed on only after the perception has been stale for 5 steps, because the model otherwise anticipates it from the pusher motion alone on hard 2 mm pushes.
  - *What it achieved:*
    - Offline it beats the rules: step macro-F1 0.85 vs 0.59, warnings ~3× earlier.
    - Online the success is the same: 98.6 % vs 98.4 %.
    - It leans heavily on the joint torques: with torques hidden, success falls to 62.4 %.
    - It raises false alarms when the perception differs from the one it was trained with. Retraining on data collected with SGBM fixed this.

**How the recovery works.**
- **C (edge slide).** A failure comes either from a monitor alarm or from a motion primitive that reports failure or times out; both count against the same budget. The correction depends on the failure type:
  - No contact: the pusher backs off and rises, re-measures the object and pushes again.
  - Miss or grasp failure: the gripper opens and backs out of the table edge; the object is re-measured; the hand re-aligns, re-inserts and grasps again.
  - Overshoot: not corrected. In 107 of 113 labelled overshoots the object had already left the table. A primitive that sees the center of mass past the edge ends the episode.

  Each correction restarts the motion with nominal parameters. The budget is 2 corrections per failure type and 4 per episode, then one full restart from the push. Recovery raises success from 95.0 % to 98.6 % (mostly on 3 mm objects and boxes, Section 3.3).
- **A, A2, B.** A failure is the skill's own check (miss, dropped, slipped, jammed, timeout) or the grasp-lost rule. The correction is the same for every type:
  1. open the gripper and back off 8 cm upward;
  2. let the object settle and measure the whole scene again;
  3. re-check every skill's applicability condition and select again;
  4. restart from the first phase, with at most 2 restarts.

  Because the selection is repeated, a failure can also switch the skill, or end with a correct refusal when the object has moved to a place where no skill applies (e.g. a plate pushed away from the edge). With an injected first-attempt grasp error, this raises success from 56.7 % to 100 % (A), 40 % to 76.7 % (A2) and 40 % to 96.7 % (B), Section 3.5.

**Language-commanded scenes, in addition:**
- Objects are found and described on a wide overhead stereo pair: SGBM, the same scene perception per object, colour from the image.
- The target is chosen by the parser or a local VLM (gemma3 / qwen2.5-vl, Ollama, CPU). The grounders were scored offline.
- The run on the target uses the system above. The rule chose C for books, A for pens, coins and cards (C once for a card) and A2 for plates. B does not occur: there is no pen holder in these scenes.
- Grounding is not inside the closed loop. On a restart the same target is re-measured and a skill is re-selected; the object is not re-chosen and the VLM is not asked again.

### 3.2 RQ1: perception

| perception | thickness RMSE (2 / 5 / 10 mm) | notes |
|---|---|---|
| noisy depth (side camera) | 0.03 / 0.10 / 0.31 mm (box) | shape classification 100 % |
| SGBM, textured objects | 0.14–0.39 mm | 1–3 mm error on untextured surfaces |
| scene features of the skill-based system (SGBM) | — | object class and blocked-edge flag correct in 1140 / 1140 measurements |

Perception was not the limiting factor for C: oracle and noisy depth reached the same 112/120 in a matched test. In the full system, stereo costs ~2–3 points compared with noisy depth.

### 3.3 RQ2–RQ3: the edge-slide system (C)

500 paired episodes per condition (box and disk × 2/3/5/7/10 mm × 50 seeds, noisy depth):

| condition | success % | p (McNemar) vs. full |
|---|---|---|
| Slide-like, fixed 14 mm, open loop | 73.2 | < 0.001 |
| open loop (measured 20 mm target) | 85.8 | < 0.001 |
| Slide-like, verified push | 87.2 | < 0.001 |
| verified push, no recovery | 95.0 | < 0.001 |
| **full** (verification + learned monitor + recovery) | **98.6** | — |
| full with rule monitor | 98.4 | 1.0 |
| learned monitor, joint torques hidden | 62.4 | < 0.001 |
| oracle perception + learned monitor | 18.4 | < 0.001 (false alarms) |

- **Verification after the push is the largest gain:** +9.2 points over open loop. Recovery adds another +3.6, mostly on 3 mm and boxes.
- **The measured target beats a fixed one:** the 20 mm overhang target improves on the fixed 14 mm target by +12.6 points (open loop) and +7.8 (verified).
- **Failure detection offline (RQ2, test-unseen):** step macro-F1 0.85 for the GRU vs 0.59 for rules, about 3× earlier warning. Online, though, rule and learned monitors give the same success. The learned monitor depends on torques and raises false alarms when perception differs from its training data (FoundationStereo 69.0 %). Retraining on SGBM data fixes this (96.9 % on FoundationStereo).
- **Robustness:**
  - DexDiff-like scenarios: full system 97–99 %, Slide-like verified 89–92 %, Slide-like open loop 60–81 % (300 episodes per cell).
  - Generalization over FlatLab pools: seen 87.6 %, unseen instance 92.4 %, unseen class 81.2 % (250 each).
- **Final C system** (SGBM, 20 mm target, verification, rule monitor, recovery, no planner), fresh seeds:

| variant | success [95 % CI] | 2 / 3 / 5 / 7 / 10 mm |
|---|---|---|
| rule monitor | **96.4** [94.4–97.7] (482/500) | 92 / 97 / 98 / 97 / 98 |
| learned monitor (SGBM-trained) | 96.0 [93.9–97.4] | 92 / 96 / 97 / 98 / 97 |

### 3.4 RQ4: strategy and skill selection

- **Strategy selection inside C** (how far to push, which grasp variant): picking the best strategy per cell from an oracle table gains only ~5 %.
  - Both VLMs chose the same strategy in every episode.
  - In the full system no planner beat the fixed 20 mm target.
- **Skill selection (180 scenes, scored against the scene × skill matrix):**

| selector | correct decisions % [95 % CI] | vs. rule (only this / only rule correct) | p (McNemar) |
|---|---|---|---|
| oracle (upper bound) | 92.2 [87.4–95.3] | 5 / 0 | 0.062 |
| rule | 89.4 [84.1–93.1] | — | — |
| VLM gemma3, filtered | 89.4 | 0 / 0 | 1.0 |
| VLM qwen2.5-vl, filtered / unfiltered | 88.9 / 88.9 | 0 / 1, 1 / 2 | 1.0 |
| logistic regression / random | 88.9 | 0 / 1 | 1.0 |
| **VLM gemma3, unfiltered** | **77.2** [70.6–82.7] | 4 / 26 | < 0.001 |

- **The applicability filter does most of the selection.** On the pen, the plate and the holder exactly one skill works and the others score 0/15. The filter leaves that one skill, and every filtered selector is equivalent.
- **Without the filter a VLM makes physically impossible choices:** gemma3 picks direct pinch for 10/15 plates, where it works 0/15.
- **Cost:** a VLM decision takes 40–50 s on CPU.

**Language-commanded scenes (where the VLM does contribute).**

Setup:
- A target and 3 coloured distractors on the table; pens, coins and cards always have a same-kind twin in another colour.
- The command names the object. A grounder picks it; the filter and the rule still pick the skill.
- Three command tiers: basic ("pick up the red pen"), synonym ("grab the crimson marker"), descriptive ("hand me the red thing I can write with").
- 100 scenes, 300 commands, fresh seeds 1300000+, SGBM, closed loop.
- The run on the target succeeds 94/100, and 95/100 on the same seeds without distractors.

| grounder | basic | synonym | descriptive | correct object, all | end to end |
|---|---|---|---|---|---|
| random | 31 | 30 | 19 | 26.7 | 24.3 |
| fixed-vocabulary parser | **99** | 17 | 60 | 58.7 | 55.3 |
| gemma3 (image / text only) | 92 / 82 | 72 / 69 | 97 / 84 | 87.0 / 78.3 | 81.7 / 74.3 |
| qwen2.5-vl 3B (image / text only) | 96 / 84 | 78 / 65 | 96 / 84 | **90.0** / 77.7 | **84.7** / 73.7 |
| oracle | 100 | 100 | 100 | 100 | 94.0 |

![Figure 8. Language-commanded scenes as the VLM sees them: the wide overhead view with a numbered tag next to each object. Left: a red and a yellow pen, a book and a yellow card ("pick up the yellow pen" needs the colour). Right: two coins, a plate and a book.](figures/kitchen.png)

Findings:
- The VLMs beat the parser on synonym and descriptive commands (p < 10⁻⁸).
- On basic commands they do not help: the parser gets 99 %, and gemma3 is significantly worse (p = 0.039).
- The image matters (p ≤ 0.002 for both models). Without it, books are found only 28–30 % of the time.

### 3.5 RQ5: the skill library

- **Edge height threshold (direct pinch forced, 20 episodes per cell):**
  - Long flat edges: 2 mm 17/60, 3 mm 40/60, 5 mm 49/60, 7 mm 60/60.
  - Round rods: 20/20 from 2 mm.
  - Short flat objects (≤ 30 mm long): 27/30 at 2 mm.
  - So h_min depends on cross-section and length: 2 mm for rods; 1.8 / 2.8 / 7 mm for flat objects up to 30 mm / up to 50 mm / longer.
- **Individual skills:**
  - Rim lift (plate): 40/40 with simulator features, 39/40 with SGBM.
  - Axial extraction (holder): 38/40 with both.
- **Closed loop for the new skills:** an injected first-attempt grasp error was used; success without → with recovery, paired:
  - direct pinch 56.7 → 100 %
  - rim lift 40 → 76.7 %
  - axial extraction 40 → 96.7 %
  - all p ≤ 0.001.
- **End-to-end** (fresh seeds 1100000+, 20 per cell, SGBM, closed loop). Full system = perception → filter → rule selector → skill → recovery. C only = the edge-slide system on the same episodes.

| scene | full system % | C only % | skill chosen |
|---|---|---|---|
| flat box 2 / 3 / 5 / 7 / 10 mm | 95 / 85 / 95 / 100 / 100 | 95 / 85 / 95 / 95 / 95 | C; A from 7 mm |
| flat disk 2 / 3 / 5 / 7 / 10 mm | 90 / 100 / 100 / 100 / 100 | same | C; A from 7 mm |
| pen on table 6 / 8 / 10 mm | 100 / 100 / 100 | 30 / 25 / 25 | A |
| service plate | 100 | 0 | rim lift |
| pen holder 8 / 10 mm | 100 / 100 | 0 / 0 | B |
| **total (320)** | **97.8** [95.6–98.9] | 64.7 [59.3–69.7] | 106 / 0 discordant, p (McNemar) < 10⁻¹⁹ |

- **Drawer:** all 60 episodes refused, correctly. Forced skills succeeded only 6/120 times there.
- **Short objects:** coins and small cards were expected to be out of scope, but forced direct pinch lifted them (40/40 and 33/40). With the length-dependent h_min, success on fresh seeds rose from 7/120 to 81/120.
- **Wall lean (D):** infeasible with standard Panda fingers in this simulation. 184 trials (push, press-and-drag, scooping, wide drawer) gave 0 lifts; the fingers are too thick under the pad and the tip too blunt. Out of scope.

### 3.6 Findings so far

1. **Feedback beats planning.** The largest gains come from re-measuring after the push (+9.2 points) and from a measured push target (+8–13), not from choosing strategies (≤ 5 % headroom).
2. **The skill library is what extends coverage.** Same success as the edge-slide system on flat objects; pens, plates and pen holders go from 16/120 to 120/120. This comes from the skills and the geometric applicability filter, not from the selector.
3. **VLMs help with language, not with skill choice.** For skill selection small local VLMs only equal the rule, and only with the applicability filter. When a command must be grounded to one of several objects, they raise end-to-end success from 55 % (fixed vocabulary) to 82–85 %; on basic commands a fixed vocabulary is as good. Section 4.8 repeats the question in Isaac Sim with a newer model and real camera masks: again on a par with the rule.
4. **A learned failure monitor equals a rule-based one online.** It is sensitive to the perception it was trained with.
5. **Preconditions should be measured, not assumed.** Both surprises came from forcing skills: D is infeasible, and short objects are the easiest case for direct pinch.

### 3.7 Limitations and next steps (MuJoCo part)

- **Limitations:**
  - Simulation only. Thresholds such as h_min are specific to MuJoCo contact and the simulated fingers.
  - The object mask comes from simulator segmentation.
  - One seed set per result; no repetition across seed sets. Learned models were trained with one seed.
  - Scene-specific robot mount for the pen-holder scene.
  - One object per scene, except the language-commanded scenes; their distractors stand beside the target, not in tight clutter. Its commands are templated. No preparation skill (E).
- **Next steps:**
  - A preparation skill that pushes a plate back to the table edge (5 of the remaining plate failures).
  - Tight clutter, and commands that constrain the skill as well as the object.
  - A learned end-to-end baseline (ACT on demonstrations from the system) for edge slide and pen.
  - A comparison with FlatLab in Isaac Sim: done for its push strategy, re-implemented in our scenes (Section 4.4). Its trained policies could not be compared, because no weights were found. Its evaluation protocol was applied to 15 unused cloth objects (Section 4.7).
  - Testing other VLMs: larger local models and models run on a GPU, for both skill selection and object grounding, to see whether the language-grounding results depend on the two small models used here. Skill choice was tested again with qwen3-vl 4B on a GPU (Section 4.8); language grounding was not.
  - Thin deformable objects: cloth was added in Isaac Sim (Section 4); paper sheets remain open.

---

## 4. Isaac Sim: Towards a System That Could Run on a Real Robot

### 4.1 Goal and setting

The second half of the project moved the system to NVIDIA Isaac Sim 6.2 (PhysX) with FlatLab objects. The goal is a system **ready for a real robot and validated in simulation**: every decision uses only the cameras and the robot's own sensors, and simulator truth is used for scoring only. No real robot was available, so nothing here was tested on one.

- **Objects:** FlatLab (books, boards, disks, keyboards, laptops, plates, fabric, ...) and NVIDIA SimReady (pens, mug, plates with a foot ring), both CC-BY-4.0. No objects were created for the project.
- **Success:** the object is lifted and held for 2 s, as in FlatLab.
- **Skills:** A, A2, B and C were re-implemented. Three were added: *push rim* (push a plate over the edge, then pinch its rim), *cloth pinch* (G) and a **learned edge skill (L)**.
- **Skill L:** pushes the object towards the edge (from behind, or pressing on top and dragging), measures again after every push, and pinches the overhanging part. Two success models (ensembles of 5 networks trained on 5,717 simulated episodes) choose the push and grasp parameters by their lower confidence bound.

![Figure 9. The camera-only system in Isaac Sim. The numbers in the skill boxes come from the main test (4.5), run with the earlier vision (Grounding DINO) and selection rule; the VLM version shown here is evaluated in 4.8.](figures/isaac_system_en.png)

### 4.2 Earlier Isaac results (before the physics correction of 4.3)

| experiment | result |
|---|---|
| skill C, 5 conditions × 500 episodes | open loop 72.2 %, closed loop without recovery 93.4 %, with rule monitor 95.2 %, GRU retrained on Isaac data 91.8 %, GRU from MuJoCo 71.4 % |
| skill C on three FlatLab object pools (750) | rule monitor and recovery 92.1 %, without recovery 87.2 % (p = 0.0002) |
| hand-written skill library, 4 scene families (400) | 93.8 %; C alone 59.5 % (MuJoCo: 97.8 and 64.7 %) |
| same episodes with skill L | 96.5 % (p = 0.043 against the hand-written library) |

As in MuJoCo, the largest gain comes from measuring again after the push, and the library extends the coverage. The failure monitor trained in MuJoCo did not transfer.

### 4.3 A physics error found late, and its correction

One solver setting used during development (255 position iterations at 240 Hz) made pushed objects shoot away: the hand moved at 23 mm/s at most, the objects at a median peak of 495 mm/s. The time step was then refined until the object motion changed little:

| setting | object peak speed, median / max (mm/s) |
|---|---|
| 255 iterations, 240 Hz (rejected) | 495 / 1702 |
| **32 iterations, 480 Hz (used below)** | 172 / 393 |
| 32 iterations, 960 Hz | 144 / 325 |
| 32 iterations, 1920 Hz | 137 / 241 |

The setting was chosen by object speed and by penetration into the table, not by success rate. All results in 4.4–4.8 were measured afterwards on new placements; results obtained with the rejected setting are not reported.

### 4.4 The learned skill against a rule-based skill and FlatLab's push

84 rigid thin objects × 5 thicknesses, same episodes for all methods. All methods get the object mask from the simulator. FlatLab's push is **our re-implementation** of its published strategy, not its original code. It reads the true object pose after every step; L and the rule-based skill measure with the cameras.

| thickness | L (learned) | rule-based | FlatLab push, 5 cm steps | FlatLab push, 8 mm steps |
|---|---|---|---|---|
| 2 mm | 78/84 | 64/84 | 44/84 | 69/84 |
| 3 mm | 78/84 | 69/84 | 46/84 | 78/84 |
| 5 mm | 79/84 | 75/84 | 55/84 | 78/84 |
| 7 mm | 79/84 | 74/84 | 44/84 | 76/84 |
| 10 mm | 79/84 | 71/84 | 47/84 | 68/84 |
| **total** | **393/420 (93.6 %)** | 353/420 (84.0 %) | 236/420 (56.2 %) | 369/420 (87.9 %) |
| p against L (McNemar) | – | 3 × 10⁻⁶ | 5 × 10⁻³⁶ | 0.002 |
| 22 objects never used to train L | **104/110** | 94/110 (p = 0.03) | 57/110 (p < 10⁻¹²) | 97/110 (p = 0.09) |

- 62 of the 84 objects were used to train L. On the 22 others its success is the same (94.5 %), but the advantage over the 8 mm push is no longer significant there.
- Against the 8 mm push the difference comes from 2 and 10 mm; at 3–7 mm the two are about equal.
- FlatLab plates: L 50/50, rule-based 44/50 (p = 0.03).

### 4.5 Main test: cameras and robot sensors only

What replaces the simulator's information:

- **Object outline:** pretrained Grounding DINO and SAM 2. The skill is chosen by a rule on the measured scene. Section 4.8 replaces Grounding DINO and the rule with a VLM.
- **Camera pose:** corrected against the seen table.
- **Contact, grasp and success:** joint-torque-based force, finger opening and hand height.

In both camera arms every simulator-only value is hidden from the skills. The last arm adds four kinds of error, drawn anew per episode: camera pose (3 mm and 0.3° standard deviation per axis), image (brightness, colour, blur, noise), scene (light and table top) and robot sensors (force and finger opening).

| scene | simulator masks | cameras only | cameras + all four errors |
|---|---|---|---|
| cloth | 50/50 | 48/50 | 46/50 |
| pen in holder | 100/100 | 95/100 | 96/100 |
| plate | 50/50 | 50/50 | 49/50 |
| rigid 2 mm | 78/84 | 78/84 | 72/84 |
| rigid 5 mm | 80/84 | 80/84 | 77/84 |
| rigid 10 mm | 82/84 | 81/84 | 80/84 |
| **total** | **440/452 (97.3 %)** | **432/452 (95.6 %)** | **420/452 (92.9 %)** |

- Cameras against simulator masks: no significant difference (14 against 6 discordant episodes, p = 0.12).
- All four errors together cost 2.7 points (22 against 10, p = 0.050).
- On the 22 objects L never saw: 63/66, 63/66 and 60/66.
- The robot's own judgement of success was right in all 904 camera episodes.
- **Force:** in 7 of the 1,356 episodes the measured force exceeded 100 N. In the worst one a marker in a mug was classified as a plate, and the arm pressed on it: 230 N measured, with a momentary 1,362 N between robot and table in the simulator. The 120 N stop acts only after the force has built up.

### 4.6 Plates with a real gap under the rim

FlatLab plates have no gap under the rim, so rim lift (A2) succeeded only 2/50 times on them. Two deep SimReady plates have one. With 70 N grip force and simulator-provided plate geometry:

| condition | success |
|---|---|
| nominal | 48/50 |
| first grasp moved by 25 mm, no retry | 33/50 |
| first grasp moved by 25 mm, measure again and retry | 45/50 (12 against 0 episodes, p = 0.0005) |
| nominal, plate measured with the stereo cameras (first 20 episodes) | 13/20 (simulator geometry on the same 20: 20/20, p = 0.016) |

- With a real gap the skill works, and the closed loop recovers most of the injected error.
- With camera measurement most failures happened in the lift or in the measurement after it. This is not ready for a camera-only system.
- The camera-only system does not use rim lift; it pushes plates over the edge with L. On all six SimReady plates it reached **48/60**: 30/30 on the three smaller ones and 18/30 on the three large ones (24–27 cm). The large plates failed because the push point was out of reach (4), the force stop triggered (6; in 3 of these the plate had been classified as a flat object) or the plate was dropped or not held (2). In one of these episodes the robot wrongly believed it had succeeded.

### 4.7 FlatLab's protocol on unused objects

FlatLab has 104 objects; 89 had appeared in our training or tests and were excluded. The 15 left are all large cloths (scarves, towels, shorts, skirts). From FlatLab we took the object size, the yaw range (±10°), 5 trials per object and the success criterion (highest cloth point above the lowest point of the raised hand). One arm, the table and the cloth physics are ours; the criterion must also hold for 2 s.

| | cameras, first run | cameras, after the vision fix | simulator masks | published by FlatLab |
|---|---|---|---|---|
| scarf | 0/15 | 11/15 | 15/15 | 14/20 |
| towel | 2/20 | 18/20 | 16/20 | 16/20 |
| shorts | 4/20 | 20/20 | 18/20 | 18/20 |
| skirt | 0/20 | 18/20 | 19/20 | 13/20 |
| **total** | **6/75** | **67/75** | **68/75** | 61/80 |
| stricter criterion | 5/75 | 49/75 | 43/75 | – |

- **The untouched test result is 6/75.** Large boxes were discarded as "table", so cloths over about 25 cm were not found. The fix was developed on other cloths, but the need for it was learned from this test, and the second run repeats the same 75 episodes.
- **The stricter criterion** (at least 30 % of the cloth lifted, fingers nearly closed) shows that many successes are partial lifts.
- **The FlatLab column is only a rough reference.** It uses two arms, another scene and another cloth model, and its scarf row includes a fourth scarf that we had already used. For towel, shorts and skirt the objects are the same: 56/60 after the fix, 47/60 published. This does not show that our system is better.
- **Force and self-judgement:** in one episode of the second run the force reached 188 N (a scarf taken for a plate), and in one the robot wrongly believed it had succeeded.

### 4.8 A VLM that finds the object and chooses the skill

Grounding DINO needs a fixed word list, and the rule needs hand-set thresholds. Both were replaced by a local VLM (qwen3-vl 4B, 3.3 GB):

1. The VLM lists everything on the table with a name and a box. SAM 2 turns the boxes into masks. Grounding DINO remains as a reserve.
2. The VLM is asked what the object is, on an enlarged crop, and its answer gives the skill. Measurements only rule out what is impossible, such as cloth pinch on an object higher than 4 mm.

**On saved images:**

| | Grounding DINO / rule | VLM |
|---|---|---|
| object masks right in both cameras (358 scenes) | 334 | **345** (p = 0.003) |
| first skill right (268 held-out images) | 250 | 257 |
| – of which cloth | 26/30 | 21/30 |

- 30 of the 358 scenes had been used to correct the VLM flow. Without them the masks differ in 9 scenes, 8 in favour of the VLM (p = 0.04).
- For skill choice there is no consistent difference: on the development images the rule was ahead. Half of the 268 images are artificially disturbed copies of the other half.
- Asking "which skill?" directly failed on cloth (at best 21 of 50 development images). Asking "what is this object?" worked best.
- Passing the VLM's names to Grounding DINO was worse (first box right in 88 of 94) than the VLM's own boxes (94 of 94).

**End to end, cameras only, same 164 new placements:**

| scene | Grounding DINO + rule | VLM + VLM |
|---|---|---|
| plate | 15/15 | 15/15 |
| pen in holder | 20/20 | 19/20 |
| small cloth | 12/15 | 15/15 |
| rigid 5 mm (84 objects) | 78/84 | 78/84 |
| large cloth (the 15 objects of 4.7, twice) | 26/30 | 28/30 |
| **total** | **151/164 (92.1 %)** | **155/164 (94.5 %)** |

- **No significant difference** (8 against 4 discordant episodes, p = 0.39). No loss was measured with the VLM, but it is not shown to be better either. It is now the default because it needs no fixed word list.
- The three small cloths gained had been classified as flat objects by the rule.
- On large cloth the stricter criterion of 4.7 gives 20/30 and 19/30.
- Two disks and two keyboards failed in both systems although their masks were right: there the skill is the limit, not the vision.
- The robot's own judgement of success was right in all 328 episodes.
- Vision takes about 1.2 s per episode instead of 0.6 s, once at the start.

### 4.9 VLMs for failure prevention

- qwen3-vl (4B), asked between push rounds, did not predict failures (AUC 0.49), and in the closed loop it made no significant difference.
- Robometer-4B recognised a failure at the end of an episode (AUC 0.88) but gave no early warning.
- Neither is used for this purpose in the system.

### 4.10 Comparison with a general robot model: pi0.5-DROID

The open-weight pi0.5-DROID was run on 20 placements of the end-to-end test with its own robot setup (Robotiq gripper, side and wrist camera). Both systems got the same language command; in our system it only enters the VLM's questions. Success: the object is picked up at any moment (for the pen, its lowest point is above the mug's rim); there is no holding time, as the command does not ask for one.

| | pi0.5-DROID | our system |
|---|---|---|
| flat object, 5 mm | 1/5 | 5/5 |
| plate | 1/5 | 5/5 |
| pen in a mug | 4/4 | 3/4 |
| small cloth | 3/5 | 5/5 |
| total | 9/19 | 18/19 |

- Paired difference 10 to 1 (p = 0.012). The model is ahead on pens; our gain comes from flat objects and plates.
- The criterion was changed after seeing the results: with the earlier one, 2 s in the air, the totals are 4/19 and 18/19 (p = 0.0005). One pen episode in which the simulator threw the arm away is left out for both systems.
- The setup was checked on the model's ready-made scenes: 13 of 15 episodes succeeded.
- With the pen command "pick up the pen and hold it in the air", added after the first results, the model reached 3/5 and our system 5/5.
- **Limits:** this is a small trial. Our skills were developed for these kinds of objects, while the model was not adapted to them. The objects lie near a free table edge, and the grippers and cameras differ. The result does not show that the general model is poor at other tasks.

### 4.11 What is shown and what is not

- **Shown:** in simulation, a system limited to a real robot's sensors handles four families of thin objects at 95.6 %, and at 92.9 % with calibration, image, scene and sensor errors. With the VLM in place of the fixed word list and the rule, success stays at the same level (4.8). The robot interface is separate from the simulator; the whole pipeline also ran with the simulator modules blocked, on recorded images and a kinematic arm.
- **Not shown:** that it works on a real robot. Driver delay, real torque-estimation error, soft contact and cables are not modelled. The VLM version was not tested with the four added errors in the full simulation, only on artificially disturbed images.
- **Object overlap:** the plate, pen and cloth objects of the main test were also used during development; only the placements are new. Other objects were tested for the rigid family (same success) and for plates (lower: 48/60, Section 4.6).
- **Scope:** the system assumes one object on the table (or a pen in its holder). Cluttered tables are not supported.
- **Before a real trial:** measure the table and the robot base, calibrate the cameras, start at low speed with the robot's own collision stop enabled, and add protection against the misclassification above.
