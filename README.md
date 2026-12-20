# Q-RIN: Harvest-Exposure Planner for Quantum-Ready Finance

**Team Jalebi** — Jash Pasad, Beli Dedhia (IIT Gandhinagar)
Submission to the GIFT FutureLab Grand Challenge 2026–27.

Adversaries can record encrypted traffic and steal encrypted archives today, then decrypt them if a cryptographically relevant quantum computer arrives ("harvest now, decrypt later"). Some of that information must stay confidential for years, so every month a channel stays on RSA or elliptic-curve key exchange can add exposure.

Q-RIN (ऋण, *debt*) uses "harvest debt" as shorthand for this accumulating exposure. It is a relative index, not a recognised liability or a rupee loss, and migration limits new exposure rather than undoing past disclosure. Q-RIN:

1. **Discovers** quantum-vulnerable key exchange and key wrapping without decrypting anything. Built: TLS 1.2/1.3 handshakes, OpenPGP headers, X.509. Planned: IPsec/IKE, SSH, CMS/S/MIME, pcap and Zeek import.
2. **Prices** each flow or archive: volume × value × harvest probability × P(quantum computer arrives before the secret expires).
3. **Plans** the migration order: weighted-completion-time scheduling with dependencies, parallel teams and three quantum-arrival scenarios. It minimises the scenario-weighted expectation and checks regret per scenario afterwards. An exact planner (`simulation/planning.py`, HiGHS MILP) adds service deadlines and month-by-month team capacity; budgets and vendor calendars are not modelled yet.
4. **Devalues** data that may already be stolen: hybrid ML-KEM tunnels, archive re-wrapping, secret rotation.
5. **Sector view** (simulation only): a payment operator and three banks sharing two-ended channels.

**Interactive results page:** open `index.html`, or the GitHub Pages site if enabled.

## Harvest Lens v0.1 (discovery prototype)

`lens/` is a working passive discovery tool. It reads only cleartext metadata and decrypts nothing:

- `tap.py`: transparent TCP relay that copies traffic without altering it (stands in for a mirror port)
- `tlsparse.py`: TLS 1.2/1.3 ClientHello/ServerHello/ServerKeyExchange parser: negotiated key exchange, hybrid ML-KEM detection, static-RSA detection
- `pgpparse.py`: OpenPGP (RFC 9580) packet-header parser: how each file's session key is wrapped
- `x509scan.py`: certificate key and signature algorithms
- `cbom.py`: CycloneDX 1.6 CBOM output (validated against the official schema)
- `run_demo.py`: end-to-end demo on a mini bank twin (Node.js TLS endpoints with OpenSSL 3.5, gpg archive)

```bash
cd lens
pip install numpy scipy cryptography
python run_demo.py        # needs node >= 22 (OpenSSL 3.5) and gpg
```

Demo results on a controlled bank twin (not a production network):

- Default run: 48 handshakes, 7 encrypted files and 2 certificates classified in about 3 s (`lens/output/`).
- Scale run: `LENS_SCALE=9 python run_demo.py` gives 432 sessions over two runs (216 before and 216 after one fix) in about 4 s (`lens/output/scale9/`).
- Hybrid X25519MLKEM768 sessions are confirmed by key-share sizes (1,216 B client, 1,120 B server).
- After the fix, all 36 replication test sessions used the hybrid mode. With our synthetic business weights, the modelled monthly exposure rate fell 82%. Replication carried 27,474 of the 33,621 units before the fix, so this number is set mostly by that weight; it is a testbed figure, not evidence for the ranking method.

## Preliminary results (synthetic bank)

| Finding | Value |
|---|---|
| Base bank vs our Mosca-style ranking (both finish in month 48) | 50.0% less (2.95M → 1.47M units) |
| vs rate ÷ effort with prerequisite credit | 6.3% less |
| vs Q-RIN's own starting order | 0.73% less |
| Gap to an exact 48-month MILP schedule | 0.0084% |
| Median reduction vs best simple rule, 120 randomised banks | 46.9% (IQR 43.4–51.0%, worst 23.4%); 6.9% vs rate ÷ effort with prerequisite credit |
| Q-RIN with 3 teams vs Mosca ranking with 6 teams | 1.77M vs 1.93M units |
| Cost of starting the optimal plan 12 months late | +119% |
| Share of debt in the top 5 of 32 systems | 82% |
| Regret vs per-scenario optimum (checked, not minimised) | 1.3%, 2.8%, 4.9% |
| Share of the gain vs Mosca from two workstreams unlocked by the HSM upgrade | 81.9% |

All bank parameters are synthetic and stylised from public specifications. Exposure is in relative units. The baselines are our implementations of screening rules, not any institution's approved plan. The results show the size of the ordering effect on one synthetic task network, not a forecast for any real institution. Full numbers, commands and a slide-to-output index: [RESULTS.md](RESULTS.md).

## Sector model (finale)

`simulation/sector_sim.py` models one payment operator and three banks (115 tasks, 99 exposures). UPI-credential and NACH links are two-ended: safe only when both sides migrate. It compares a coordinated plan, independent Q-RIN plans and independent Mosca plans, and sweeps the operator's team capacity (`sector_results.json`).

| Operator teams | Coordinated | Independent Q-RIN | Independent Mosca | Coordination gain | Q-RIN vs Mosca |
|---|---|---|---|---|---|
| 3 | 2.88M | 2.88M | 6.47M | 0.1% | 55% less |
| 2 | 2.88M | 2.89M | 6.48M | 0.4% | 55% less |
| 1 | 2.91M | 2.99M | 6.49M | 2.4% | 55% less |

Reading: in this one synthetic network and objective, almost all of the sector gain comes from each institution's own ordering. This does not settle sector policy: coordination can still matter for joint acceptance and resilience, which the model does not score.

## Grand Finale material

`finale/` holds the finale deck (`Jalebi.pptx`), the narrated demo video rendered from the scale-9 captures (`Jalebi_demo.mp4`) and its source (`demo.html`, `render.py`; needs Playwright and ffmpeg).

## Independent checks (December 2026)

`simulation/independent_checks.py` adds an exact mixed-integer benchmark (SciPy/HiGHS), service deadlines, staffing timing, a present-value example and two sets of 120 sensitivity trials. Run `python independent_checks.py --trials` from `simulation/`. See [RESULTS.md](RESULTS.md).

## Integrated constrained planning

`simulation/planning.py` provides the exact constrained planner (`solve_exact`: deadlines, month-by-month team capacity, dependencies; returns objective, dual bound and gap), the staffing decision (`staffing_decision`), a present-value helper, a fixed-cohort probability helper and a decision-stability report. `independent_checks.py` uses the same solver.

```bash
cd simulation && python decision_report.py
```

prints the four-team, early (6/6/4), late (4/6/6) and six-team plans with three services protected by month 24, and the present-value price of starting early (writes `decision_report.json`).

Run automated checks from the repository root:

```bash
python -m unittest discover -s tests -v
```

## Model

```
D_j = ∫₀^{C_j} r_j · F(t + L_j) dt        total debt = Σ_j D_j

r_j  harvestable value per month (flows: records/month × value × P(recorded);
     archives: stored records × value × P(stolen per month))
L_j  secrecy lifetime of the data class
F    CDF of quantum-computer arrival time (three lognormal scenarios)
C_j  completion month of system j's migration
```

## Reproduce

```bash
cd simulation
pip install numpy scipy
python harvest_debt_sim.py     # base bank, all strategies
python robustness.py           # 120 randomised banks
python independent_checks.py --trials   # MILP benchmark, deadlines, staffing, sensitivity
python sector_sim.py           # operator + 3 banks
python decision_report.py      # staffing decision under deadlines
python export_demo_data.py     # data for the page
python export_more.py          # extra analyses
python build_page.py           # rebuilds ../index.html
```

## Closest prior work

- *PQC Planner: Post-Quantum Cryptographic Migration Planner*, COMSNETS 2026, doi:10.1109/COMSNETS67989.2026.11418114
- A. Shaw (2026), *Cost of Delay for Post-Quantum Migration: Putting Classical and Harvest-Now-Decrypt-Later Risk on One Ordered List*, arXiv:2610.09029
- C. Yanes-Perez, P. Caballero-Gil, H. Reboso-Morales, *Scheduling the Migration of Cryptographic Assets to Post-Quantum Cryptography to Minimise Quantum Exposure*, submitted to IEEE TIFS (code: github.com/alu0101430720/pqcplan)
- IBM Quantum Safe (product)

Prior work already covers delay pricing and exposure-minimising scheduling. Q-RIN's contribution is a prototype that links observed session coverage to a constrained plan and re-measures after a change; it has not been compared head-to-head with these.

## Key references

- Gidney (2025), *How to factor 2048 bit RSA integers with less than a million noisy qubits*, arXiv:2505.15917
- Babbush et al. (2026), *Securing elliptic curve cryptocurrencies against quantum vulnerabilities*, PRX Quantum 7, 031001
- Mosca & Piani (2025), *Quantum Threat Timeline Report 2025*, Global Risk Institute
- Auer et al. (2025), *Quantum-readiness for the financial system: a roadmap*, BIS Papers No 158
- G7 Cyber Expert Group (2026), PQC roadmap for the financial sector
- NIST IR 8547 (2026, final), *Transition to post-quantum cryptography standards*
- DST, Government of India (2026), *Report on Quantum-Safe Ecosystem in India*
- RBI (2026), Report of the Expert Committee on Quantum Secure and Adaptive Financial Ecosystem (Q-SAFE), 9 Dec 2026
- IFSCA (2026), Guidelines on Cyber Security and Cyber Resilience for MIIs in IFSC, circular IFSCA-CSD/MSC/2/2026-DCS, 20 Apr 2026
- Smith (1956), *Various optimizers for single-stage production*

Full list on the results page.
