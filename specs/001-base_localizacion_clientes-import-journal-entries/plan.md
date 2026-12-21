# Implementation Plan: Journal Entries Import Wizard

**Branch**: `001-base_localizacion_clientes-import-journal-entries` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `addons/base_localizacion_clientes/specs/001-base_localizacion_clientes-import-journal-entries/spec.md`

## Summary

Add a transient wizard under **Contabilidad > Diarios contables** that (1) generates an `.xlsx` template on demand (data sheet plus Instructions, Accounts and Currencies reference sheets built from the active company), (2) takes a journal chosen in the wizard and an uploaded file, (3) validates the whole file in memory against the rules derived from Odoo 16 `account.move` / `account.move.line` and the module's partner rules, and (4) creates manual entries (and, when needed, contacts) inside one savepoint, all-or-nothing. Errors are shown as rows in the wizard and downloadable as a file. Everything lives in `base_localizacion_clientes` by new files plus one manifest/security/menu registration; no core edit and no new dependency (`account`, `l10n_cl_fe`, `openpyxl` are already available).

## Technical Context

**Language/Version**: Python 3.x of the workspace `.venv` (Odoo 16.0); XML views; no JS.

**Primary Dependencies**: Odoo 16 `account`, `analytic`; `l10n_cl_fe` (already in the module's `depends`: RUT check digit, `document_number`, `dt_RUT`); `openpyxl` 3.1.5 (present in `.venv`, already used by `wizard/import_purchase_lines_wizard.py`, which raises a `UserError` at runtime if missing). `stdnum` is available but is NOT used: the RUT rule is `l10n_cl_fe`'s `check_vat_cl` so both agree.

**Storage**: PostgreSQL via ORM. New transient models only (`import.journal.entries.wizard`, `import.journal.entries.wizard.line`). No new persistent tables, no migration.

**Testing**: Odoo `TransactionCase` in `tests/test_import_journal_entries.py` (DB-bound rules, atomicity, partners) plus plain-Python unit tests of the parser/RUT helpers (no DB). Run on a throwaway database, never on `clicksale` data (see Risks).

**Target Platform**: Odoo 16 web client on Windows dev host, `clicksale` company 3 for acceptance (`localhost:8069`).

**Project Type**: Odoo addon feature (wizard + menu + security).

**Performance Goals**: 5,000 item rows validated and imported in < 2 min (SC-002); template download < 5 s on a 166-account company.

**Constraints**: all-or-nothing import; 5,000 rows / 10 MB cap; no Odoo core edits; Spanish user-facing text, English code; transversal module (menu appears wherever the module is installed, restricted to `account.group_account_user`).

**Scale/Scope**: company 3 has 166 accounts, 13 journals, ~85,900 entries, 34,866 contacts with a RUT value in the database.

## Constitution Check

*GATE: passes before Phase 0 and after Phase 1.*

| Principle | Verdict | Evidence |
|-----------|---------|----------|
| I. Odoo 16 conventions | Pass | ORM only; XML views Odoo 16 style (`attrs`, no `invisible="expr"`); the single raw-SQL use is `SELECT … FOR UPDATE NOWAIT` on the wizard row for the double-click guard (no ORM equivalent for a row lock). |
| II. Module isolation / deps | Pass, call-out | No dependency added. The menu appears in every company/DB with this module; mitigated by `account.group_account_user`. Called out in spec Assumptions. |
| III. Safe upgrades | Pass | New view/menu/access records have explicit external IDs and are idempotent under `-u`; files registered in `__manifest__.py`; no `store=True` computes; no stale-data risk. |
| IV. Production safety | Pass | Local only. No VPS/production access planned; deployment is a separate user decision. |
| V. Test-first | Pass | Runnable `TransactionCase` + pure-Python tests exist; tasks must order RED before GREEN. XML/menu rendering is covered by a view-load test plus the manual quickstart. |
| VI. Chilean localization care | Pass, care needed | Creates `res.partner` through `l10n_cl_fe` fields (`vat`, `document_number`, `document_type_id`); no DTE/folio/CAF touched. Created entries are `move_type='entry'`; check that `l10n_cl_fe` `_post` and the module's plan limits (`account_move.create`) leave entries alone (research R9). |
| VII. Minimal, reversible | Pass | New files + one `res.partner` helper call; no refactors. Removing the module registrations removes the feature. |
| VIII. Language / commits | Pass | Code English, UI Spanish (module's existing language), Conventional Commits, no AI attribution. |
| IX. Core read-only | Pass | Nothing under `server\odoo` is modified. |

## Project Structure

### Documentation (this feature)

```text
specs/001-base_localizacion_clientes-import-journal-entries/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── template-format.md
│   └── wizard-ui.md
└── tasks.md              # /speckit-tasks (not created here)
```

### Source Code (module `addons/base_localizacion_clientes`)

```text
wizard/
├── __init__.py                              # + import of the two new files
├── import_journal_entries_parser.py         # NEW pure Python: header check, cell parsing, RUT normalise/check, row grouping (no Odoo imports)
├── import_journal_entries_template.py       # NEW openpyxl workbook builders (template, error report)
└── import_journal_entries_wizard.py         # NEW TransientModels: wizard + error/warning line model, validation, creation
views/
└── import_journal_entries_wizard_views.xml  # NEW form view, window action, menuitem
security/
└── ir.model.access.csv                      # + 2 rows (wizard, wizard line) for account.group_account_user
tests/
├── __init__.py                              # + new test import
├── import_je_common.py                      # NEW shared test helpers
└── test_import_je_*.py                      # NEW: parser, foundation, template, import, validation, partners, currency_analytic
models/account_move.py                       # ONLY IF the plan-limit check also blocks posted entries (research R9): restrict it to invoices
__manifest__.py                              # + data file, version 0.11 -> 0.12
CLAUDE.md / README.md                        # short section describing the wizard (docs ride with the code)
```

**Structure Decision**: split by responsibility so the riskiest logic (parsing, RUT, grouping) is testable without a database, and only the wizard file touches the ORM. Mirrors the existing `wizard/import_purchase_lines_wizard.py` placement.

## Design Decisions (detail in [research.md](research.md))

1. **Template is generated per download**, not a static file, because its Accounts/Currencies sheets depend on the active company. Delivered through the wizard's binary field and `ir.actions.act_url` to `/web/content`.
2. **Two-phase run inside one `import_entries` action**: `_validate()` builds a plain-Python plan (entries, partner resolutions, errors/warnings) without writing; if any blocking error, the wizard goes to state `error` with its lines persisted and nothing else written; otherwise `_create()` runs inside `cr.savepoint()`; any exception rolls back entries and contacts together and is reported as a creation error (FR-027/028).
3. **RUT matching** compares normalised RUTs, not raw `vat` strings: the database mixes `CL761234567`, `76123456-7`, `76.123.456-7` and placeholders (`CL000000000`, `CL555555555`), and 6,017 normalised RUTs are duplicated. Placeholders are treated as "no tax ID" (spec updated), several contacts with the same RUT resolve to the oldest (lowest id), visible to the company first, with a warning listing the rest.
4. **Partner visibility**: `res.partner._is_valid_for_company(company)` decides; if a contact found by RUT is not valid, `(4, company.id)` is written on `partner_company_ids` with `sudo()` (mirrors `_link_document_companies`); `company_id` untouched.
5. **Entries are created with all lines in one `create()`** (`move_type='entry'`, explicit `company_id`, `journal_id`), so Odoo's balance check runs once; posting, when requested, is `action_post()` after creation, still inside the savepoint.
6. **Double click guard**: wizard `state` (`draft`/`done`/`error`) plus a `FOR UPDATE NOWAIT` lock on the wizard row at the start of `import_entries`.

## Risks and Open Points

- **Test database (decided 2026-12-21)**: the user authorized a disposable clone of `clicksale` for automated tests. It is created for the test run and dropped right after; it is not a backup and is never kept. Manual checks use the live local `clicksale` (company 3) as directed. Production and the VPS stay untouched.
- **Debugger `-u` behaviour** (project memory): new files require killing the VS Code debugger Odoo process before `-u base_localizacion_clientes` on port 8069.
- **Plan limits in `models/account_move.py` `create()`**: verify they only count invoices (R9); a test with a posted entry on an `Inicia` company covers it.
- **Who may create contacts**: creation runs with the importing user's own rights (spec FR-032); only the `partner_company_ids` link uses `sudo`. Not verified that `account.group_account_user` also grants contact creation (`base.group_partner_manager` is the group with create on `res.partner`). A test with an accountant-only user decides: if denied, the row error says so, and the decision of widening rights goes back to the user.
- **Contact creation vs `l10n_cl_fe` constraints**: new partners must satisfy `l10n_cl_fe` required fields; verified by a test creating a partner with RUT and one without (R7).

## Complexity Tracking

No constitution violations to justify.
