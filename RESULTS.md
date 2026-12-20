# Q-RIN results index

Release: `finale-2026-12-21` · Grand Finale, GIFT FutureLab Grand Challenge 2026–27 · Team Jalebi

Every number used in the finale deck and video is listed below with the command that produces it. All results come from a synthetic bank and a controlled testbed. Exposure is a relative index ("harvest debt" is shorthand), not rupees, losses or a recognised liability.

## Environment

- Simulation and checks: Python 3.12, NumPy 2.x, SciPy ≥ 1.9 (HiGHS MILP). Random seed 7 for the base bank.
- Harvest Lens: Python 3.12, Node.js ≥ 22 with OpenSSL 3.5, GnuPG 2.4, cyclonedx-python-lib for schema validation.
- No network access, customer data or production systems are used at runtime.

## 1. Harvest Lens on the controlled bank twin

`cd lens && python run_demo.py` (default) and `LENS_SCALE=9 python run_demo.py` (scale run).

| Item | Value | Output |
|---|---|---|
| Default run | 48 handshakes, 7 encrypted files, 2 certificates, about 3 s | `lens/output/` |
| Scale run | 432 sessions over two runs: 216 before and 216 after one change, about 4 s | `lens/output/scale9/` |
| Simulated UPI-style gateway (hybrid enabled) | 54 of 72 sessions hybrid; 18 of 72 fell back to classical X25519 (legacy clients) | `scale9/demo_results.json` |
| Replication after the change | 36 of 36 test sessions used X25519MLKEM768 | `scale9/demo_results.json` |
| Modelled monthly exposure rate, before → after | 33,621 → 6,147 units (−81.7%) | `scale9/demo_results.json` |
| CBOM | 15 components, valid against CycloneDX 1.6 | `scale9/cbom_*.json` |

The −82% is set mostly by the synthetic weight on replication (27,474 of 33,621 units). It shows that the loop of measuring, ranking, changing and re-measuring works. It does not validate the ranking method. Traffic passes through a relay (`tap.py`) standing in for a mirror port. Production readiness is untested.

## 2. Synthetic bank: 35 tasks, 4 teams, 187 team-months

`cd simulation && python harvest_debt_sim.py` and `python independent_checks.py`.

| Ordering rule | Exposure (M units) | Finish month | Q-RIN lower by |
|---|---|---|---|
| Mosca-style shelf life + duration (our implementation) | 2.9484 | 48 | 50.0% |
| Static risk score | 2.8345 | 48 | 48.0% |
| External exposure first | 3.0816 | 50 | 52.2% |
| Quick wins first | 3.9170 | 52 | 62.4% |
| Rate ÷ effort + prerequisite credit | 1.5740 | 52 | 6.3% |
| Q-RIN starting order (before search) | 1.4853 | 49 | 0.73% |
| **Q-RIN after search** | **1.4744** | **48** | reference |
| Exact 48-month MILP | 1.4743 | 48 | 0.0084% below Q-RIN |

- **Where the gain comes from:** two workstreams (UPI credential work, month 47 → 20; AePS biometric work, 33 → 20) explain 81.9% of the net improvement over Mosca. Both are unlocked by finishing the shared HSM upgrade in month 6 instead of month 19. Cutting their two rates to a tenth reduces the gain vs Mosca to 37.5%.
- **Regret** per arrival scenario, checked afterwards and not minimised: 1.30%, 2.78% and 4.90%.
- **Delay scenario:** moving every finish date 12 months later raises the score from 1.474M to 3.229M (+119%). The order is held fixed and no interim improvement is assumed. This is a scenario, not a loss forecast.
- **First four decisions** (stable as a set in 120 of 120 noisy-input trials): HSM upgrade, data-lake export, inter-DC replication, DR link.

## 3. Deadlines and staffing (independent extension)

`python decision_report.py` (about 2 s) or `python independent_checks.py`. Three services are protected by month 24: SWIFT, SFMS/RTGS/NEFT and IFSC exchange order flow. This is an analytical choice inspired by the Q-SAFE milestones. Neither a regulator nor an institution selected them.

| Plan | Teams by year | Capacity (team-months) | Finish | Exposure (M) |
|---|---|---|---|---|
| Original Q-RIN plan, no deadlines | 4 / 4 / 4 / 4 | 192 over 48 months | 48 | 1.474 |
| Deadlines, four teams | 4 / 4 / 4 / 4 | 192 over 48 months | 48 | 1.662 (+12.7%) |
| Deadlines, early staffing | 6 / 6 / 4 | 192 | 36 | 1.307 |
| Deadlines, late staffing | 4 / 6 / 6 | 192 | 36 | 1.485 |
| Deadlines, six teams | 6 / 6 / 6 | 216 | 32 | 1.303 |

- Four teams provide only 144 team-months in three years, against 187 needed.
- Early staffing gives 11.96% less exposure than late staffing. By arrival scenario the gap is 11.5%, 13.3% and 9.5%.
- **Present-value example** (illustrative prices, 10% annual discount rate, month-end payments; the early plan pays each extra team-month one year sooner):

| Price per extra team-month | Nominal cost, either plan | Extra present cost of starting early |
|---|---|---|
| ₹3 lakh | ₹1.44 crore | ₹11.9 lakh |
| ₹5 lakh | ₹2.40 crore | ₹19.8 lakh |
| ₹8 lakh | ₹3.84 crore | ₹31.7 lakh |

The exposure index cannot establish a rupee benefit. Saved labour, avoided contract extensions and approved loss scenarios have to be tested separately.

Tests in `tests/test_qrin_planning.py` pin these numbers (exposures, 11.96%, ₹19.8 lakh), and check capacity, dependencies and deadlines in every exact schedule.

## 4. Sensitivity

`python independent_checks.py --trials` (output saved in `simulation/independent_checks_output.txt`).

| Test | Median | Middle half | Range |
|---|---|---|---|
| 120 randomised banks: vs best of four simple rules | 46.9% | 43.4–51.0% | 23.4–58.6% |
| Same draws: vs rate ÷ effort + prerequisite credit | 6.9% | 5.0–8.9% | 1.3–14.1% |
| Same draws: vs Q-RIN starting order | 1.6% | 0.9–2.7% | 0.1–6.3% |
| 120 trials with noisy rate estimates (×0.5 to ×2), scored on the original inputs | +0.99% cost | n/a | 3 trials worse than the starting order |

These are parameter variations around one task network. Dependencies, data classes and team structure stay fixed. They are not deployments at independent institutions.

## 5. Sector simulation

`python sector_sim.py` (`sector_results.json`) models one payment operator and three banks with two-ended UPI-credential and NACH links. Ordering every institution by exposure gives 55% less sector exposure than Mosca ordering. Coordinating the operator with the banks adds 0.1–2.4%, and only when the operator has 1–2 teams. This covers one network and one objective. It does not settle sector policy: joint acceptance and resilience are not scored.

## Tests

`python -m unittest discover -s tests -v` from the repository root (about 10 s). It covers module imports, the base result, the exact planner (capacity, dependencies, deadlines, bound), the staffing decision, present value, model-state restoration and the deck's claim boundaries.

## 6. Slide-to-output index (finale deck `Jalebi.pptx`)

| Slide | Numbers | Source |
|---|---|---|
| 2 | Q-SAFE survey and milestones; IFSCA MII circular | References below |
| 3 | 4,400 vs 5,000 two-task example | Arithmetic on slide |
| 4 | 432 sessions, 15 CBOM assets, 0.0084% MILP gap | §1, §2 |
| 5 (video) | 18/72 fallback, 36/36 hybrid, −82% modelled rate, about half vs Mosca | §1, §2 |
| 6 | 2.95M → 1.47M; stronger baselines; 81.9% from two workstreams; 37.5% | §2 |
| 7 | 187 vs 144 team-months; 6/6/4 vs 4/6/6; 11.96%; ₹19.8 lakh | §3, `decision_report.py` |
| Backup | Sensitivity, regret, delay, deadlines, sector, Lens | §1–§5 |

## References

- RBI (9 Dec 2026), *Report of the Expert Committee on Quantum Secure and Adaptive Financial Ecosystem (Q-SAFE)*
- IFSCA (20 Apr 2026), *Guidelines on Cyber Security and Cyber Resilience for MIIs in IFSC*, IFSCA-CSD/MSC/2/2026-DCS
- *PQC Planner: Post-Quantum Cryptographic Migration Planner*, COMSNETS 2026
- A. Shaw (2026), *Cost of Delay for Post-Quantum Migration*, arXiv:2610.09029
- C. Yanes-Perez, P. Caballero-Gil, H. Reboso-Morales, *Scheduling the Migration of Cryptographic Assets to PQC to Minimise Quantum Exposure*, submitted to IEEE TIFS
