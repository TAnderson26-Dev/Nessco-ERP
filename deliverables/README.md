# NEMS deliverables

Governance deliverables for **NEMS (Nessco Enterprise Management System)** cover:

- what **Paul Elliff**, technical and development governance lead, has asked for;
- what the Nessco *Rules for the Secure Development of Software and Systems*
  (ISO/IEC 27001 Control 8.25), called "the Policy" below, requires.

The numbering (D1–D18, E1–E5, R1) matches
[NEMS_Scope_Document_v1.0.pdf](./NEMS_Scope_Document_v1.0.pdf) §9 and §10. Target
dates run from the date the scope is approved. They allow for part-time work
between project assignments.


**Workstreams:**
- **A:** Operations Data Hub (SharePoint / Power Automate). Owner: Trey Anderson.
- **B:** AP Inventory Tracker (Excel/VBA, barcode scanners). Owner: Allen Parker.

**Current limits:** B works for a single person; live multi-person operation is
not supported. Both pilot estimates exclude integration between A and B and
integration with the current SharePoint hub. Hub requirements, architecture,
permissions, ownership and support remain unresolved. D16 covers assessment,
not implementation.

Outstanding Policy controls require completion or authorised exceptions before
the affected activity proceeds. Tool approval, classification and retention
requirements remain to be confirmed.

**Status key:** ✅ done · 📝 drafted, in review · ⏳ not started · 🔒 blocked or waiting on someone else

## 1. Requested by Paul Elliff

| Item | Request | Status | Notes |
|---|---|---|---|
| P1 | Agreed scope document before any further tool work | 📝 | D1. Draft 1.0 is due for Paul's review on the morning of 27 Oct (UK time). |
| P2 | Code base snapshot ("zip of today's snapshot") | ⏳ | Code only: no production data, no org chart. Share through Teams or SharePoint, not WeTransfer or Dropbox (scope §11). |
| P3 | Agents.md: the agent team used for development, QA and implementation | ⏳ | D17. Today the setup is one coding assistant (GitHub Copilot), guided by [.github/copilot-instructions.md](../.github/copilot-instructions.md), plus the automated test suite. |
| P4 | Pointer to the test environment | ⏳ | Houston Operations ERP site (alpha sandbox) and the GitHub Codespace. See scope §6 and exception E1. |
| P5 | Meeting | ✅ | Wed 28 Oct 2026, 09:30 US Central / 14:30 UK. |
| P6 | Standard folder structure, implementation method, sprint/wave plan | ⏳ | D18, owned by Paul, after D1 is agreed. |
| P7 | Updates published through sites (future) | ⏳ | Paul raised this as future work; not yet scheduled. |

## 2. Policy and project deliverables

Policy references identify the relevant control. They do not mean the Policy
prescribes every document or target date. D17 and D18 also address management
requests. Scope approval does not grant exceptions or release approval.

| # | Deliverable | Policy | WS | Owner | Target | Status |
|---|---|---|---|---|---|---|
| D1 | **Scope document** | §2, §4 | A, B | T. Anderson, A. Parker, B. Murphy | Review 27 Oct 2026 | 📝 [PDF](./NEMS_Scope_Document_v1.0.pdf) · [Print-faithful Word mirror](./NEMS_Scope_Document_v1.0.docx) · [Editable Word copy](./NEMS_Scope_Document_v1.0_Editable.docx) |
| D2 | Register of exceptions and accepted risks (E1–E5) | §4, §8, §12 | A, B | T. Anderson / G. Veitch (TBC) | With D1 | 📝 Exceptions listed in scope §9 |
| D3 | Security risk assessment and security requirements: classification, regulatory, logging, authentication, resilience | §5 | A, B | Workstream owners / C. Petrie (TBC) | +6 weeks | ⏳ |
| D4 | Architecture review: boundaries, OneDrive/local data, external services, threat-modelling applicability and hub dependencies | §6 | A, B | Workstream owners / C. Petrie (TBC) | +6 weeks | ⏳ |
| D5 | Rules for handling production data in development and test | §11 | A, B | T. Anderson / C. Petrie (TBC) | +6 weeks | ⏳ |
| D6 | Change-control procedure (branch → pull request → approval) and segregation of duties | §9, §10 | A, B | P. Elliff | +6 weeks | ⏳ |
| D7 | Release register and approval template; retrospective register of alpha releases | §10, §14 | A, B | Workstream owners / J. Bertrand | +60 days | ⏳ |
| D8 | Component/service register; approval, licence review, vulnerability assessment, composition analysis and monitoring owner | §8, §12 | A, B | Workstream owners | +60 days | ⏳ |
| D9 | Secure coding standard: Python, Power Automate, Office Scripts, PowerShell, VBA | §7 | A, B | P. Elliff / workstream owners | +12 weeks | ⏳ |
| D10 | Security test plan, with results kept for each release | §12 | A, B | Workstream owners | +12 weeks | ⏳ |
| D11 | Emergency-change procedure | §14 | A, B | P. Elliff / J. Bertrand | +12 weeks | ⏳ |
| D12 | Plan to sanitise alpha data and decommission | §4 | A | T. Anderson | Before Stage 3 | ⏳ |
| D13 | Secure-development training records | §15 | A, B | C. Doverty (TBC) | TBC | 🔒 |
| D14 | Evidence index: where every record is kept | §16 | A, B | Workstream owners / C. Doverty (TBC) | Ongoing | ⏳ |
| D15 | Credential remediation (R1) with evidence | §7 | B | A. Parker | Before pilot | ⏳ |
| D16 | A/B and current SharePoint hub integration assessment: requirements, feasibility, ownership, permissions, support and separate estimate; no implementation approval | §6 | A, B | T. Anderson, A. Parker / P. Elliff | After D3, D4; before integration decision | ⏳ |
| D17 | Coding-assistant set-up description: instructions and guardrails (AGENTS.md) | §7, §10 | A, B | Workstream owners | +4 weeks | ⏳ (same as P3) |
| D18 | Folder structure, implementation method, sprint/wave plan | §4 | A, B | P. Elliff | After D1 | ⏳ (same as P6) |

### Required remediation before pilot

R1 is a project release condition. No waiver is requested.

| # | Item | Policy | WS | Required before | Status |
|---|---|---|---|---|---|
| R1 | Remove the API credentials stored in the inventory workbook, store them in a secure store the Information Security Officer approves, and rotate the keys | §7 | B | Any pilot use beyond the developer | ⏳ |

### Requested exceptions (need approval)

Each exception requires a separate D2 record with its risk, activity, controls,
owner, authorised acceptor and expiry. Management must confirm the accepting
authority. Scope signatures do not activate exceptions. At expiry, the affected
activity stops unless the deviation is closed or renewal is approved.

| # | Exception | Policy | Expires |
|---|---|---|---|
| E1 | Shared alpha development/test runtime; separation and connection privileges require review. Separate tenant is not expressly required. | §11 | Before validation or +60 days, whichever first |
| E2 | Minimum necessary unmasked diagnostic copies; explicit masking deviation, risk, access, storage, processing and deletion approval required before further use | §11 | Approved deletion date; no later than sanitise or +60 days |
| E3 | Temporary continuation of listed alpha versions pending retrospective release review | §10, §14 | +60 days |
| E4 | Temporary use of specifically listed components/services pending D8 review | §8 | +60 days |
| E5 | Branch-protection capability/plan decision; independent pull-request approval proposed as compensation, not full compliance | §9 | Repository decision or +60 days, whichever first |

Exception periods run from each exception's approval, not automatic scope approval.

## 3. Timelines to a test pilot (scope §7.3–7.5)

Each workstream has its own conservative timetable, allowing for defects, review,
rework and project workload. Reviewer-owned effort is not included in developer
hours. Calendar estimates retain a twelve-week planning allowance for reviews
and controls, not a Policy waiting period. Dates require reviewer availability
and an agreed delivery plan. Licensing, reviewer effort and ongoing support are
additional and unpriced.

### Workstream A: Operations Data Hub (Trey)

| Work package | Hours |
|---|---|
| A's input to governance deliverables | 24–40 |
| Diagnostic runs, PDF recovery, intake/processor acceptance and remaining PO-line processing implementation | 80–140 |
| Validation and security testing | 30–50 |
| Sanitise, clean re-import, portal and theme | 20–40 |
| Pilot preparation | 10–20 |
| **Total** | **164–290** |

| Availability | Hours/week | Time from approval | If approved early Nov 2026 |
|---|---|---|---|
| Part-time between projects (current) | ~10 | 17–29 weeks | Early Mar – late May 2027 |
| Allocated part-time | ~20 | 12–15 weeks, including review allowance | Late Jan – mid-Feb 2027 |
| Dedicated | ~35 | ~12 weeks, including review allowance | Late Jan 2027 |

### Workstream B: AP Inventory Tracker (Allen; hours to be confirmed by Allen)

Pilot scope is controlled use by one designated operator, with R1 complete and
Phase I checks accepted. No live multi-person operation is included. Task
allocations remain provisional; Allen's six-month concern is not a committed
pilot date.

| Work package | Hours |
|---|---|
| Credential remediation (R1) | 8–12 |
| Phase I stabilisation | 50–60 |
| Regression and acceptance testing | 16–24 |
| B's input to governance deliverables | 16–20 |
| Pilot preparation | 10–14 |
| **Total** | **100–130** |

| Availability (2 weeks field / 2 weeks office) | Hours per office week | Time from approval | If approved early Nov 2026 |
|---|---|---|---|
| Part-time in office weeks (current) | ~10 | 20–26 weeks (about 5–6 months) | Late Mar – early May 2027 |
| Allocated time in office weeks | ~20 | 12–13 weeks, including review allowance | Late Jan – early Feb 2027 |

Integration of A/B or the current SharePoint hub and multi-person inventory
development are not included in either timetable.

### Pilot acceptance (scope §7.6)

Approve the sample, duration and acceptance record before testing. A must
demonstrate source traceability, arithmetic/currency accuracy, duplicate handling,
required processing paths and recovery, with zero source modifications. B must
demonstrate single-operator identity/quantity accuracy, blocked unresolved
identities, duplicate prevention and backup restoration. Measure time against the
existing reporting/inventory process. Retain security results, accepted
limitations, operator instructions, support ownership and separate release approval.

## 4. Points to confirm (scope §13)

- The approved development tools and how to request approval for a new one. This covers GitHub, Codespaces, Copilot, Excel/VBA and the external product-information providers (D8, D9).
- The information classification scheme and the list of approved software and components (D3, D8).
- Named data owners: the SI project libraries and warehouse inventory (D3, D5).
- The records-retention schedule (D14).
- Whether dedicated engineering laptops, with an agreed route for installing approved software, are appropriate (scope §12, §13).
- Any existing secure-development training to complete (D13).

## Files

- [NEMS_Scope_Document_v1.0.pdf](./NEMS_Scope_Document_v1.0.pdf): D1, draft for review.
- [NEMS_Scope_Document_v1.0.docx](./NEMS_Scope_Document_v1.0.docx): print-faithful Word mirror; each PDF page is placed as a full-page image to prevent reflow.
- [NEMS_Scope_Document_v1.0_Editable.docx](./NEMS_Scope_Document_v1.0_Editable.docx): native editable text and tables for comments or redlines; Word may reflow this copy.
