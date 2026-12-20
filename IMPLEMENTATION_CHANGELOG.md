# Implementation Changelog

Branch: `implementation/finale-improvements`

## Implemented

- Added `simulation/planning.py` with reusable exact-MILP scheduling.
- Integrated the exact solver into `simulation/independent_checks.py`.
- Added deadline enforcement and monthly/lifetime team-capacity support.
- Added a fixed-cohort first-event probability helper.
- Added decision-stability helpers and a base-bank stability report.
- Added automated planning and import tests.
- Corrected a dependency constraint in the integrated MILP implementation.

## Verified behavior

- Base 35-task bank: Q-RIN score 1.474416M versus Mosca 2.948449M.
- Exact 48-month schedule: 1.474292M.
- Relative exact-solver gap: 0.0084%.
- Protected-deadline plan: 1.661982M.
- Early staffing: 1.307007M.
- Late staffing: 1.484504M.
- Six-team plan: 1.303206M.
- Static 0.5% monthly cohort probability over 48 months: 21.3846%.

All figures remain synthetic or illustrative. No currency, avoided-loss or real-institution claim is implied.

## Classification

- A, implemented: exact constrained planner, deadline/staffing model, cohort probability helper, automated tests.
- B, pilot-only: institutional evidence ledger, real budget inputs and privacy controls.
- C, future: SSH/IKE/S-MIME/pcap/Zeek parsers, real loss scenarios, two-ended acceptance evidence.
- D, rejected: AI, blockchain, dashboard expansion, unsupported universal claims and fixed 25% pilot threshold.
- E, already implemented: CBOM, Lens, sector model, local search and existing sensitivity tests.
