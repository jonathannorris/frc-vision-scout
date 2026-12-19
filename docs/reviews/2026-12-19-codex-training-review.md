> Review of the project's model training by an outside model (OpenAI Codex CLI, GPT-6.3-Astra, high effort, read-only), 19 Dec 2026, on the code at commit 96ddd69.
> It read the run history, the experiment folders and a copy of the training scripts and logs; it could not open datasets or most weights.
> Its gains and costs are its own estimates, not measurements.
>
> Checked afterwards by the main Claude session against the files, and found as stated: the pooled simulated fuel figures (9.7 balls mean error, 55 of 72 robots in range), the experiment 72 and 71 progress figures it quotes, the overlap between the bumper reader's training matches and its test-team matches (113 of 120), the CLIP variant in the scripts (ViT-B/16), the reader's result on teams it never trained on (7.3% against 7.5%), the detector test pool (185 robots at three unseen venues) and the 0.01 detection threshold. Everything else in the report is as Codex wrote it and was not re-checked.

# FRC Vision Scout — model-training review

**My recommendation is to keep the production detectors and bumper reader, develop the combined identity method, and put the next substantial training effort into shooter attribution.** The greatest uncertainty in the scouting numbers is now how fuel gets divided between robots.

The project has done unusually good experimental work for its age, particularly its negative results, controls and willingness to reject promising models. Its biggest weakness is that much of its apparent accuracy is measured against labels produced by the system being improved.

I reviewed the supplied checkout at `96ddd69`, all 109 entries in `RUNS`, the experiment folders, training scripts, available checkpoint metadata and result tables. Nothing was changed, trained or downloaded.

**Source notation:** `R` followed by a number means the entry beginning at that line in `docs/architecture/index.html`. `E19`, for example, means `data.nosync/work/exp19_matcher_20261211/`, with the other experiment numbers resolved through your `EXPERIMENTS_INDEX.md`. `W/` denotes that work directory, `S/` denotes `src/frc_vision_scout/`, and `PC/` denotes the supplied `pc_frc-train/` copy.

## 1. Top five recommendations

The gains and costs below are **my estimates**, not measured results. GPU estimates assume the home Radeon, owner present, one training process at a time. None requires renting a GPU initially.

### 1. Establish an independent, permanent real-video benchmark

**Do:** Have the owner trace identities through 12–20 official matches, spanning Ontario, early Houston and low-camera Houston. Include randomly selected matches alongside difficult cases. Label crossings, disappearances, no-shows and approximately 300 shooting windows, including simultaneous shooters and empty windows. Allow “cannot tell.” Reserve half permanently for testing.

**Why:** The celebrated 243/249 identity result uses readable moments labelled by Claude. In the 26-match comparison, Claude could settle only 29 of 218 disagreements. The owner-labelled disagreement sample favours the matcher but is deliberately unrepresentative. [R538, R592, R721, R736; E56/RESULTS.md §§3–4]

**Expected gain:** No immediate accuracy gain. This enables trustworthy model selection and makes regressions that transfer an entire robot’s scoring contribution detectable.

**Cost:** Approximately 12–25 owner-hours, 1–2 engineering days, negligible training GPU time. Extend the existing review interface.

**Risk and measurement:** Difficult cases alone exaggerate error rates. Report random and targeted samples separately. Measure wrong robot-seconds, longest swap, wrong-shooter bursts, coverage, and fuel transferred to the wrong team. Bootstrap uncertainty by match.

### 2. Improve low-camera launch linking and shooter attribution before training another ball detector

**Do:** Complete E72’s camera-specific attribution experiment. Deduplicate overlapping ball tracks before extending the search above the field window. Compare the present assignment rule with a small calibrated classifier using fit margins, trajectory length, competing robots, coasting, camera geometry and stream consistency. Start with logistic regression or shallow boosted trees.

**Why:** The automatic blob-size change already raised simulated Einstein recall from 209 to 635 of 828 and reduced per-robot fuel error from 22.3 to 7.3 balls. Yet 255 found launches lacked a shooter. Among the 171 installed real reruns, 615 robot totals moved by more than 20 balls. E72’s preliminary replay improves Einstein’s correct assignments from 359 to 392 while reducing wrong assignments from 21 to 19. Applying it to Ontario loses 262 correct assignments. [R763–769; E69/tables/install_real_robots.csv; E72/PROGRESS.md]

**Expected gain:** Target 10–20% fewer unattributed launches on difficult cameras and materially lower fuel error. Real-world magnitude remains unknown.

**Cost:** 3–6 engineering days, 150–300 reviewed bursts, 0–2 GPU-hours using cached detections.

**Risk and measurement:** Duplicate flights and confidently wrong shooters can make totals worse. Require improvements in correct-shooter recall **and** per-robot fuel MAE, with separate camera results, false launches and unknowns. Keep the 447 unprocessed matches separate until source videos are legitimately available. [E70/RESULTS.md]

### 3. Finish reader-plus-matcher identity and target crossings

**Do:** Use E71’s existing combined branch as the starting point. Keep confident bumper evidence, supplement unread stretches with consistent matcher evidence, and request additional crops after risky crossings. Require agreement across several temporally separated crops. Preserve uncertainty and no-show flags.

**Why:** Proximity and gaps identified 35/37 known join losses. Simulated post-crossing accuracy was 97.8% for the reader and 90.8% for appearance. E71 found that nearly every owner-reviewed dispute lacked a confident bumper read on the disputed stretch. Its combined mode already implements a 0.25 matcher-margin rule, but validation was unfinished in the supplied files. [R598, R742; E71/PROGRESS.md; E71/wt/src/frc_vision_scout/identity_combine.py:1–15]

**Expected gain:** Target a 20–40% reduction in prolonged swaps on difficult matches. Expect smaller average gains across the whole season.

**Cost:** 2–4 engineering days, 60–100 adjudicated disagreements, 2–5 GPU-hours of comparisons, no initial retraining.

**Risk and measurement:** Correlated errors and bad references can reinforce a swap. Compare reader, matcher-first and combined on identical detections, fresh tracks and chronological libraries. Measure wrong-team fuel, longest swaps, unanswered time, no-show accuracy and end-to-end runtime.

### 4. Retrain the matcher on verified failure cases, with safer references

**Do:** Mine real same-alliance look-alikes, post-crossing crops, changing fuel loads and robots behind people. Verify difficult positive pairs and negatives before training. Include cross-event positives, tighter crops and background randomisation. Keep matcher-generated reference photos provisional until backed by independent reads.

**Why:** Championship data lifted unseen-team accuracy from 86.4% to 93.6%, but hard examples reached only 85.7%. Earlier indiscriminate hard-crop training hurt generalisation. A blanked-out robot box still produced 66% accuracy. The optional live library accepts matcher-generated references. [R616, R619, R721; E56/tables/E_summary.csv; S/identity_library.py:1–25]

**Expected gain:** Target 2–4 percentage points on genuinely difficult unseen robots and fewer catastrophic look-alike swaps.

**Cost:** 300–600 reviewed pairs, 4–8 owner-hours, 2–3 engineering days, 2–4 GPU-hours including three seeds.

**Risk and measurement:** Hard mining amplifies incorrect labels. Compare against unchanged v2 using held-out teams **and** events, missing-reference cases, matched answer coverage, and the benchmark from recommendation 1.

### 5. Calibrate fuel allocation and uncertainty against independent evidence

**Do:** Retain the counter-conserving split. Test camera- and density-dependent detection efficiency, probabilistic shooter assignments and explicit missing-launch evidence. Calibrate ranges on separate simulated matches, then challenge them against real solo-shooter windows and independently reviewed bursts.

**Why:** The existing estimator already fits lag and efficiency. Equal sharing of ambiguous candidates can compress differences between teams. The range parameters were originally chosen on one simulated match. My aggregation of the newer automatic-cap results gives **9.7 balls MAE and just 55/72 robot totals inside their ranges**. [S/fuel.py:22–56; R556, R679; E69/tables/sim12_today_vs_auto.csv]

**Expected gain:** Target 10–20% lower simulated MAE and more informative uncertainty, especially for strong shooters beside much weaker partners.

**Cost:** 2–5 engineering days, reuse recommendation 1’s labels, predominantly CPU work.

**Risk and measurement:** The correct alliance total can conceal a completely wrong division. Measure absolute error, signed error by shooter strength, interval coverage and width, autonomous separately, and held-out event prediction. Reject improvements obtained merely by widening every interval.

## 2. Inventory of trained models

For compactness, **pose recipe** below means Ultralytics box, classification, distribution-focal, keypoint and keypoint-visibility losses, 640-pixel training, restrained hue changes, horizontal flips, translation, scale and mosaic. Robot models predict red/blue and a bumper-centre keypoint unless indicated. [S/detect_train.py:20–32,235–267; W/qm31/detect/train_log.txt]

| Model and purpose | Architecture, training data and recipe | Evaluation and headline result | Code, evidence and present use |
|---|---|---|---|
| Robot v1 | YOLO11n-pose, 2.66M. COCO initialisation, hand-marked qm31, 264 training tiles. Pose recipe, 100 epochs, batch 16. | Held-out qm31 recall/precision .794/.977 at .3 confidence. On qm27 .692/.917. | `S/detect_train.py`, `W/qm31/detect/train_log.txt`, `W/qm*/detect/cmp_v1_v2.json`. Retired. |
| Robot v2r1 and v2 | YOLO11n-pose from v1. Two development matches, qm27 tracker proposals visually corrected, expanded qm31 labels. 50 and 40 epochs respectively, batch 16. | qm27 recall .868 then .912. Final v2 unseen-venue recall .384. | `W/models/robot_pose_v2*.pt` training metadata, `W/qm27/detect/train_labels_src.py`, `cmp_v1_v2*.json`, R446. Retired. |
| Robot v3 | Interim v3a at epoch 5, candidate A nano from v2, B small from COCO. 4,740 tiles from home plus eight venues, agent-corrected proposals. A/B 30 epochs, batches 8/4, scale .5, mosaic closes last five. | B selected before final test. Unseen venues .832/.856, training venues .921/.919. | `W/v3/{progress.txt,FINAL_MODEL.txt}`, `docs/pipeline.md:143–183`. **Production Ontario, default fallback.** |
| E32 robot variants | YOLO11s-pose A0, S, H, SH, SH2, medium M and 960-pixel R. Base 4,740 tiles plus variants using 1,698 synthetic and 682 tracker-mined hard tiles. 30 epochs, AdamW, batch 16. | SH2 .892/.851 versus calibrated v3 .832/.870. At matched precision .849 recall. More phantom detections. | `E32/scripts/{r_train,r_mine,r_sim}.py`, `tables/variants.txt`, `PLAN.md` Q2–3. Candidate only. |
| E49 Houston detector | YOLO11s-pose from COCO. v3 plus 3,120 Houston tiles, Claude-labelled from 52 training matches, nine validation matches. AdamW .001667, batch 16. A/B 30 epochs different seeds, C 50. | 990 scored robots in 22 separate matches. A .929/.956 against v3 .767/.928. C worse. | `E49/scripts/remote/r49_train.py`, `RESULTS.md` steps 1–4, `S/detect.py`. **Production Championship when weights present.** |
| E4 bumper reader | TrOCR-large-STR, 559M, 983,040 trainable LoRA parameters, rank 8. 217,139 eligible crops, 329 matches, 104 teams. Reader-backed tracks. Four 384² windows, jitter/blur, six-candidate cross-entropy with log-sum-exp pooling. AdamW 5e−5, quarter epoch, 3,393 updates. | Field reads 10.9→14.5%, end 31.8→33.4%. With end views, site identity 237→243/249. | `E4/scripts/{label_crops,train_reader,exp4lib}.py`, `runs/ft_legible_r8/config.json`, `tables/counts_sets.csv`, R568,592. **Site uses step 3200, configurable adapter.** |
| E5 HubCount | 155,369-parameter spatial/temporal CNN. 20,745 field/end training windows from score-counter supervision. 50 RGB-plus-difference frames at 112², 10 fps. Eight epochs, AdamW .001, flips, shifts, exposure, soft-target Poisson loss. | Three unseen events. End-view median alliance error 14%, motion baseline 23%, existing camera estimate 43%. Mean error 26%. | `E5/scripts/{hubmodel,labels,train_hubfuel}.py`, `runs/run1/config.json`, R562–565. Experimental. |
| E19 matcher rounds 1–2 | 256-dimensional embeddings. DINOv2-base 196², YOLO11s backbone and scratch four-stage ResNet-style CNN 160². 75,163 weakly labelled track crops plus 1,922 approved photos. CosFace + batch-hard triplet, AdamW, digit masking 60%, fuel/image augmentation. 8–10k steps plus shuffled and hard-data controls. | Known-team masked top-1 99.3%, 95.8%, 96.9% respectively. DINO with 24 teams excluded 94.9%, harder recipe 91.2%. | `E19/scripts/{train19,lib19}.py`, `tables/T1_headline_all.csv`, `round2/scripts/train_r2.py`, R616–619. Research predecessors. |
| E19 matcher rounds 3–4 | DINOv2-base, 256 dimensions, approximately 60–63k images/fold. 196², three blocks frozen, six matches/batch, 2,500 steps, EMA .998. Tested registers, large, resolution, seeds and ensembles. Event-excluded models plus 300-step updates. | Five-fold unseen 93.8%, hard 91.6%, aggregated 96%. Event updates add roughly one point after 20–40 matches. | `E19/round3/scripts/train_r3.py`, `round4/scripts/{train_r4d,upd_r4}.py`, R622–625. **Supported by optional matcher-first.** |
| E19 robot-in-box gate | Frozen DINOv2-base 196², PCA64 plus five geometry features, L2 logistic regression. Claude visibility labels, 867 train/329 validation/800 test, match-grouped five-fold log-loss selection. | 79.4% judge agreement, keeps 86.8% of acceptable crops, rejects 49.4% of bad ones. | `E19/round3/scripts/gate_r3.py`, `tables/{gate_labels,B_gate_agreement}.csv`, `S/identity_match_model.py`. **Optional matcher path.** |
| E56 matcher v2 | Same round-three recipe. 83,038 images, 497 teams, 801 matches, Ontario agreement-filtered labels and seven Houston divisions. Tested 5,000 steps, harder negatives and Ontario-only control. Selected raw step 1000. | Unseen Houston 93.6% per crop, 98.1% per 20-second group. Ontario 96.8% per crop. | `E56/scripts/pc/{train56,data56,eval56}.py`, `RESULTS.md` §§1–2. Experimental weights. |
| E30 heading | YOLO11s-pose 9.72M, six keypoints. 10,590 simulated training tiles, mixed versions add 4,740 real centre-only tiles. 25 epochs, batch 32, ordered or cyclic corner loss. | Simulated median 1.4–1.8° modulo 90°. Real coarse agreement 41%, trivial baseline 43%. | `E30/scripts/{train,corners,add_real}.py`, `tables/runs/`, R652. Experimental. |
| E31 ball detector | YOLO11s detection, stock initialisation. 9,900 synthetic tiles from two renders of one match. 640, 40 epochs, batch 32, flips, mosaic, scale, standard detection losses. | Simulated crowded-ball recall 97% versus 70%. Real launches per 100 counted balls 54 versus classical 67. | `E31/kit/run_box.sh`, `RESULTS.md`, `results/res/train_results.csv`, R658. Experimental. |

Two additional fitted components deserve recognition. The score reader uses 622 stored nearest-neighbour glyph exemplars from qm31/qm27, with 20×30 pixels plus three shape features. The fuel estimator fits a gamma lag and regularised Poisson mixture per match. Neither requires a separately trained neural network. [S/overlay.py:160–205, S/overlay_templates.py, S/overlay_templates.npz, S/fuel.py:22–51]

### Corrections to your summary

- Simulation **has** supplied training data to E30, E31 and E32. The simulated-identity separation rule was respected in the documented E64 comparison. Its pooled reader/matcher figures are correct, with slightly different tracked-time denominators. [E64/RESULTS.md:115–129,260–270,417–428]
- The CLIP experiments I found use **ViT-B/16**. I could not establish use of B/32. Claude start naming was experimental. Sonnet approved the published reference library, while optional matcher-first maintains a separate evolving library. Gemini also filtered review-page photos. [PC/identity/scripts/embed.py:1–15; E19/scripts/lib19.py:1–10; R574,610,715; E57/tables/FILTER_RESULTS.md; S/identity_library.py]
- The 119-team matcher describes the early all-team model. E56’s actual old comparison checkpoint trained on **94 teams**. Its 34,814 Championship crops describe the pool before exclusions. The final mixed training table contains 30,808 more images than the Ontario-only control. [E56/RESULTS.md §1; PROGRESS.md:11–15]
- Offseason exclusion happened after the initial reader, detector and hub training. Those weights retain offseason influence. [R577; E4/tables/counts_venue.csv; E5/tables/counts_split_venue_view.csv]

## 3. Lessons already learned

- **Real camera diversity pays.** v3 and E49 are the strongest demonstrations. Enlarging images and models offered much smaller returns. [R449,661; E49/RESULTS.md steps 2–3]
- **Better observations matter.** End-camera reads fixed more difficult identities than threshold changes. Deinterlacing produced 93–97 reads against 96 untreated, and discarding a field produced only 50. [R544,595]
- **References beat frequent retraining early in an event.** Georgian improved from 78.5% to 92.1% after ten matches of references. Early fine-tuning could hurt. [R625]
- **Optimise the whole pipeline.** Reader engineering cut 165 to 61 seconds. Home batch throughput reached 111 seconds, or 91.8 with CPU pretracking. Two GPU processes exceeded available memory. [R637,646,688]
- **Downstream evaluation changes decisions.** E31’s large simulated ball-detection improvement bought just one percentage point of launch recall. [R658]

## 4. Critique

**The evidence is less independent than the headline numbers suggest.** I joined `E4/tables/sets/train_legible.csv.gz` against its `test_team.csv.gz` and found 113 of 120 test-team matches also represented in training, through different teams. Joining that training manifest against `E19/tables/splits.csv` found 39 of 106 matcher test matches. These are legitimate component tests, but the reader supplying weak labels has already encountered those match environments.

**The matcher’s hardest failures are systematically filtered out.** E56 skips comparisons lacking a complete gallery. Its validation uses the held-out team population, and the crop benchmark permits references from other matches without requiring earlier dates. Its 98.1% figure groups crops into 20-second windows. Actual deployment must cover missing references and survive crossings. [E56/scripts/pc/data56.py:58–72,100–145; eval56.py:89–145; E19/scripts/lib19.py:302–319]

**The controls deserve more investigation.** Round-three shuffled labels yield 58.2% versus 33% chance. Pretrained visual features, true-team batch construction and contextual cues could explain this. It does not establish leakage by itself. Run background-only, tighter-box and shuffled-sampler controls. [R616,622; E19/scripts/train19.py:82–116,194–221]

**Detector evidence is thin.** Only 39 of the often-quoted 143 test frames contain the 185 robots from genuinely unseen venues. E32 repeatedly evaluates variants there. Moreover, production consumes boxes down to .01 while headline comparisons usually use .3. [E32/PLAN.md:11–16; docs/pipeline.md:143–158]

**The reader learns an unusually narrow task.** Its training selection favours numbers the existing reader already ranks well. Unseen-team independent field crops show 7.3% versus 7.5% before training. Extending training indiscriminately risks reinforcing team memorisation. [E4/scripts/build_sets.py:5–16; docs/identity.md:309–320]

**Simulation is excellent for diagnosis and insufficient for certification.** Clean digits, repeated motion, same-match references and known camera fits simplify the problem. E31 splits time within one match. E30 supplies no real corner supervision. The dramatic North Bay rerender sensitivity is particularly concerning. [E30/PLAN.md §1; E31/RESULTS.md; R742]

## 5. Further ideas

- **Quick win:** Version every exported match with detector, adapter, gallery, calibration and attribution settings. The mixed publication history makes comparisons hazardous. [R703,745,766]
- **Quick win:** Assert camera-dependent checkpoint availability before batches. Missing Houston weights currently permit fallback. [docs/pipeline.md:176–183]
- **Quick win:** Make the existing CPU-pretracking switch the benchmark configuration after another memory and latency check. [R688]
- **Larger project:** Train a lightweight digit recogniser with explicit unreadable examples, balanced digit strings and real motion blur. Compare with TrOCR at equal wrong-read rates. [docs/comparisons/parallax/index.html:191–198; R568]
- **Larger project:** Diversify synthetic scoring rates, occlusions, shooter layouts and cameras. Keep synthetic identities permanently isolated. Use rendering for controlled stress tests before considering further synthetic detector training. [R652,658,742]

## 6. What remains undetermined

I could verify scripts, manifests, logs, tables and some local model metadata. I could not independently inspect the complete image datasets, most later weights, NAS-resident outputs or the PC’s active deployment. I therefore cannot certify label accuracy, exclude duplicate imagery across every split, reproduce training, or establish real per-robot fuel accuracy. E71 and E72 were still in progress in the supplied records.

The most valuable missing evidence is **independently checked real shooting and identity sequences**, followed by complete checkpoint-to-dataset manifests and comparable single-match timing runs. I would obtain those before approving a larger model or another season-wide retraining effort.