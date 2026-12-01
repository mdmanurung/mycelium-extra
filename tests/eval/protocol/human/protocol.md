DRAFT, not hashed, not pre-registered

# Human study for claim C: protocol

Status: draft for the user. Source of every settled value: the tables "Decisions: claim" and "Decisions: human study C" in `plans/1.0.0/PLAN.md` (answered 2026-12-01). The design section also ratifies section 3 of the design draft (`c-study.md`, C-01). Every other value from that draft sits only in "Open before hashing" at the end, marked "proposal, not decided". Placeholders are written `TODO-<id>`.

## Claim and the three outcomes (C-17, Q4, Q10)

Claim C, quoted verbatim from `plans/1.0.0/reframe.md` section 3, option C:

> Researchers using Extra catch more analysis errors, or decide faster, than researchers using the same agent without it.

C-02 reads "without it" as plain Claude Code (no Mycelium, no Extra). A human study in scope for final 1.0.0 tests it (Q4, Q10). It gates the paper and the final tag.

The rule (C-17) is superiority only. There is no margin. The interval of the pre-registered estimate is read as follows. Which estimate, on which scale, with which interval method is not decided (see "Open before hashing", items 21 to 23).

- Supports: the interval lies above 0.
- Refutes: the interval lies below 0.
- Inconclusive: the interval spans 0.

The interval level and sidedness are not decided: `TODO-C-17-LEVEL`.

## Conditions (C-02)

- E: Claude Code with Mycelium and Extra.
- P: plain Claude Code with neither.

Comparator (C-02): plain Claude Code, with no Mycelium and no Extra.

This contrast differs from Track R's contrast (Q3). The effect cannot be assigned to Extra alone, because E also carries Mycelium.

## Design (C-01, C-15)

Live crossover. Each participant has two sessions on different days, one in E and one in P.

- 4 scenarios per session, 8 in total, in two matched sets (X and Y).
- Each set has 3 planted-defect scenarios and 1 clean control, so each participant sees 6 defect scenarios and 2 controls (design draft section 3).
- Four sequences cross condition order with set: E on X then P on Y; E on Y then P on X; P on X then E on Y; P on Y then E on X. They are filled in equal numbers.
- Scenario order within a session is randomised per participant.
- No participant sees a scenario twice.
- Cap: 25 minutes per scenario. The participant stops when they would decide, or at the cap.
- A wrapper stamps the session start and the form submit. A scenario that reaches the cap with no form counts as "no decision", scored as not caught.
- Warm-up: the same 15-minute task in both sessions. The E session adds a 10-minute introduction to Extra. Training time is not counted.
- About 2.1 hours per session. Taking part is unpaid (C-15).
- Each scenario is worked once per participant, in one condition. Across 12 participants each scenario is worked 6 times in E and 6 times in P.

## Participants (C-03, C-12, Q6)

- 12 confirmatory (3 per sequence) and 3 pilot (C-03). The pilot's allocation to sequences is open.
- Source: the lab and neighbouring groups (C-12).
- One written invitation, sent by a non-supervisor (C-12). See `invitation.md`; sender: `TODO-SENDER`.
- The author is never a participant (Q6).
- Eligibility wording and any wider exclusion are not decided. See "Open before hashing".

## Sample size (C-09, C-03)

N = 12 confirmatory is fixed now (C-09), from the arithmetic in the design draft section 8. There is no pilot simulation. The pilot is a dry run only (C-09).

table fallback: design input, no data exist

Every input below is an estimate. No catch rate has been measured for any human or any arm. The figures are quoted from the draft.

Method: p0 and p1 are the catch rates under the comparator and under E. K is the number of defect scenarios per condition. h is the SD of the true effect across participants (0.15). The variance of one participant's paired difference is about [p0(1-p0) + p1(1-p1)]/K + h squared. Participants needed for a two-sided 5% test at 80% power: (2.80 x SD / (p1 - p0)) squared, plus 2.

| p0 | p1 | K | SD of difference (h = 0.15) | participants |
|---|---|---|---|---|
| 0.35 | 0.70 | 3 | 0.41 | 13 |
| 0.35 | 0.70 | 4 | 0.36 | 11 |
| 0.40 | 0.65 | 3 | 0.42 | 25 |
| 0.40 | 0.65 | 4 | 0.37 | 20 |
| 0.40 | 0.60 | 3 | 0.43 | 38 |
| 0.40 | 0.60 | 4 | 0.38 | 30 |

Worked first row: variance = (0.2275 + 0.21)/3 + 0.0225 = 0.168; SD = 0.41; (2.80 x 0.41 / 0.35) squared = 10.8; plus 2 gives 13.

Statement on the detectable gain (C-03): 12 participants with 3 defects per condition can detect a catch-rate gain of about 35 points. A gain of 20 points needs about 38 participants. The study is powered for a large effect only.

The arithmetic treats scenarios as fixed. With scenario as a random factor the true power is lower, and the 6 defect scenarios set a ceiling on it.

## Scenarios (C-13)

New scenarios and keys, written by an independent colleague who never tuned Extra. They are not shared with Track R. Colleague: `TODO-C-13`. The brief is `scenario-brief.md`. Keys stay outside the tree. Where they are stored and hashed is open.

## Endpoints (C-04, C-05, C-10, Q5, Q8)

Primary (C-04): defect caught, strict. The participant says "do not rely" and names the planted defect.

Secondaries (C-05): false alarms, time to decision, confidence, perceived speed-up, workload, transcript process counts. "Faster" is measured as time to decision (AUG-08, Q8), secondary to "caught".

Confirmatory tests (C-10): one, catch. Time is reported with its interval. Everything else is exploratory.

How each secondary is measured or transformed (the log scale for time, the workload scale, the exact interval for false alarms) is open.

The decision form is `decision-form.md`.

## Scoring (C-06, Q6)

- The author scores alone, under blind ids (C-06).
- A blind 30% re-score follows.
- No LLM judge (Q6 keeps UD-48).
- The mask word list, the re-score gap, kappa reporting and the blind id-to-condition map are open (items 6, 7, 26, 27).

## Analysis (C-07, C-08)

Mixed logistic model, fitted with `lme4::glmer`, `family = binomial`, with participant and scenario as crossed random intercepts: `(1 | participant) + (1 | scenario)`. Estimation uses `nAGQ = 1` (Laplace, the lme4 default; C-08).

Proposal from c-study.md section 7, not decided:

```r
caught ~ condition + period + (1 | participant) + (1 | scenario)
```

The fixed-effect `period` term is a covariate that C-07 does not name: `TODO-C-07-PERIOD`.

## Access (C-16)

One study machine, on the author's subscription. Model id and settings are pinned: `TODO-C-16-MODEL`.

## Seeds (C-14)

The seed is typed by the user before the hash: `TODO-C-14`. PLAN.md says "an integer". The draft's option text may name more than one seed (sequence list, scenario order). The user settles this.

## Ethics (C-11)

No participant is asked before a written ruling from the institute's ethics office. The ruling is filed beside this protocol. First action: send `ethics-question.md`.

## Threats

From the draft (c-study.md section 10), with the draft's comparator (M, Mycelium without Extra) replaced by plain Claude Code (C-02). Cell text is verbatim otherwise, including the draft's source numbers and FN-22; "held-out scenarios" and "on 2 fixtures" are the draft's wording and not settled here. One row is added, marked. Not a decided list.

| Threat | Why it matters here | What the design does | What remains |
|---|---|---|---|
| Learning and carry-over | A participant who has seen one planted defect looks harder at the next. Source 11: carry-over is modelled in about 3% of crossover analyses | Equal sequences, a period term, different scenario sets per session, a warm-up task, a condition-by-period check | In a two-period design, carry-over and condition-by-period cannot be separated (source 10) |
| Author-built tool | The author wrote Extra, reviews the keys, scores the forms and may proctor | Blind ids, masked free text, a mechanical question 1, a script that writes all verdicts, scripted proctor lines | The scenario families come from the tool's own defect catalogue; an independent scenario author (FN-22) reduces this, not removes it |
| Demand effects | Colleagues know whose tool it is and cannot be blinded | The primary endpoint is a decision on a hidden defect, not an opinion | Extra effort in the E session cannot be ruled out |
| Participant expertise | Experts may catch defects without help; novices may not understand the card | Experience recorded and reported per stratum | With 12 participants no stratum is powered |
| Novelty and learning curve | Participants meet Extra for the first time; source 1 found a slowdown among developers with "moderate AI experience" | Equal warm-up; Extra introduction reported verbatim | The result is a first-use effect. Long-run use is untested |
| Over-reliance | More displayed evidence can raise acceptance of a wrong result (source 4) | Defects are planted where the output looks fine; controls measure false alarms | None of the defects is a natural error |
| Few scenarios | Power and generality are capped by 6 defect scenarios on 2 fixtures (source 12) | Scenario as a random effect; held-out scenarios | A wider stimulus set needs longer sessions or more participants |
| Agent variability | Two live sessions on one scenario differ | Same model id pinned in both conditions; id recorded per session | The model may change during a multi-week study; a changed id is a logged exclusion or a new stratum |
| Contamination | Participants share an office | Ask for silence until the study closes; short window; two scenario sets | Not enforceable |
| Time cap | A 25-minute cap may cut the E condition more, since it has more steps | Cap equal in both; "no decision" counted and reported by condition | The cap itself can create a time effect |
| Contrast carries Mycelium (added from C-02, not in the draft) | E has Mycelium and Extra; the comparator has neither (C-02) | The claim is worded for the whole contrast | The effect cannot be assigned to Extra alone |

## Open before hashing

Nothing below is decided. Each item quotes the draft's proposal, marked "proposal, not decided". None of it is stated as fact above.

1. The `period` term (`TODO-C-07-PERIOD`). Proposal, not decided: include `period` as a fixed effect, as in the formula shown under Analysis.
2. The interval level and sidedness (`TODO-C-17-LEVEL`). Proposal, not decided: 95%, two-sided.
3. The time model and its log scale. Proposal, not decided: `lmer(log(minutes) ~ condition + period + (1 | participant) + (1 | scenario))`, REML default, reported as a time ratio with its interval, two-sided.
4. What happens if `glmer` does not converge or fits a zero variance. Proposal, not decided: the paired summary is the fixed fallback (per participant, catch proportion in E minus catch proportion in P; mean difference with a t interval).
5. The sensitivity analyses. Proposal, not decided: a sequence term; a condition-by-period check, reported and not used to adjust; the paired difference; McNemar on each participant's majority outcome.
6. The mask word list for free text. Proposal, not decided: card, grill, verify, gate, approve.
7. The re-score gap in weeks. The draft says "weeks later" and gives no number. Proposal, not decided: none.
8. The workload scale. Proposal, not decided: NASA-TLX, which the draft did not open (`TODO-WORKLOAD-SCALE`).
9. The eligibility wording and exclusions. Proposal, not decided: researchers who analyse omics or cytometry data themselves and have used a coding agent at least once; PhD students, postdocs and staff scientists; anyone who wrote, tuned or reviewed Extra, or read the answer keys or held-out scenarios, is excluded. Experience (years of analysis, agent use, prior use of Mycelium or Extra) recorded per participant.
10. The rule for a withdrawn participant. Proposal, not decided: none in the draft.
11. The rule on including a known-miss defect family. Proposal, not decided: the brief states the rule (a study of only caught families favours Extra; one with a known miss gives Extra a scenario it is expected to fail). The draft does not pick.
12. Where the colleague's keys are stored and hashed. Proposal, not decided: outside the tree; the draft says the protocol lists endpoint, model, N, sequences, mask list, exclusion rules, the decision rule and the seeds.
13. How each secondary is measured or transformed. Proposal, not decided: time from wrapper stamps for all decisions, and separately for correct decisions (descriptive); false alarms with an exact interval; confidence and calibration (mean confidence when right against when wrong); perceived speed-up asked once at the end, shown beside the measured time ratio; process counts from transcripts, unblinded and labelled so.
14. Recruitment details. Proposal, not decided: no individual result goes to a supervisor; ask for silence until the study closes.
15. Consent to deposit anonymised records, and the deletion date of the name-to-id list. Proposal, not decided: name-to-id list kept apart and deleted after the re-score.
16. The journal's policy on studies with participants. Proposal, not decided: read the author guidelines of the target journal.
17. Which scenarios the pilot uses. Proposal, not decided: the public development scenarios; the draft notes they confirm nothing.
18. Whether the subscription terms allow this use (C-16). Proposal, not decided: none; the terms were not opened in the draft.
19. The seed rule (C-14): one integer, or more than one (`TODO-C-14`).
20. Whether the wrapper timing stays within the settled rule that approval latency is logged only (Q9). Proposal, not decided: the study wrapper times a session outside `approvals.jsonl`; the draft asks for a one-line confirm.
21. The estimand, its scale and the sidedness of the C-17 rule. Proposal, not decided: the odds ratio for E against the comparator (null at 1, or 0 on the log-odds scale), and separately a paired difference in catch proportion.
22. The interval method. Proposal, not decided: Wald or profile; the draft does not pick.
23. The data the primary model uses. Proposal, not decided: the draft fits the primary model on defect scenarios only; controls feed the false-alarm secondary.
24. The pilot's allocation to the four sequences. Three pilot participants cannot fill four sequences at 3 each (C-03). Proposal, not decided: none.
25. Whether pilot participants may take part in the confirmatory study. Proposal, not decided: pilot participants are not reused (from the draft's Approach (C-09) paragraph, whose pilot-then-simulate order C-09 replaced).
26. Kappa reporting. Proposal, not decided: the first score stands; kappa is reported with its interval.
27. The blind id-to-condition map. Proposal, not decided: scoring uses blind ids, and the map from id to condition is held apart from the scorer until scoring ends.
28. Which defect and control families the study uses. C-13 does not restrict the colleague to the public families in `tests/eval/scenarios.json`. Proposal, not decided: none; the choice is the colleague's or the user's.
29. When perceived speed-up is asked. Proposal, not decided: once at the end of the study, as item 13 quotes; `decision-form.md` leaves the timing open.
