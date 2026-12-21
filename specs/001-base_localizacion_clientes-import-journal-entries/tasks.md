---

description: "Task list for the Journal Entries Import Wizard"
---

# Tasks: Journal Entries Import Wizard

**Input**: Design documents from `addons/base_localizacion_clientes/specs/001-base_localizacion_clientes-import-journal-entries/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/template-format.md](contracts/template-format.md), [contracts/wizard-ui.md](contracts/wizard-ui.md), [quickstart.md](quickstart.md)

**Tests**: INCLUDED. The constitution (Principle V) requires a failing test before implementation wherever a deterministic runnable test exists. Every story lists its tests first; run them, observe RED, then implement to GREEN.

**Organization**: grouped by user story. Paths are relative to the repository root `C:\Program Files\Odoo 16\server`; `MOD` = `addons/base_localizacion_clientes`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1..US4 map to the user stories in [spec.md](spec.md)
- Delivery rule: commit each task group as a work unit with a Conventional Commit message and NO `Co-Authored-By` or AI attribution line (project `CLAUDE.md`); no push, no PR without the user's say-so.
- Size heuristic: about 400 authored changed lines per work unit; planning aid only.

## Path Conventions

| Short | Path |
|-------|------|
| Parser | `MOD/wizard/import_journal_entries_parser.py` (pure Python, no Odoo imports) |
| Template | `MOD/wizard/import_journal_entries_template.py` (openpyxl builders) |
| Wizard | `MOD/wizard/import_journal_entries_wizard.py` (TransientModels) |
| View | `MOD/views/import_journal_entries_wizard_views.xml` |
| Tests | `MOD/tests/test_import_je_*.py`, shared helpers in `MOD/tests/import_je_common.py` |

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: environment and empty scaffolding.

- [ ] T001 Identify the VS Code debugger Odoo process serving `localhost:8069` and ask the user to confirm before stopping it (it applies `-u` on its own when files are added; project memory), and note its command line in `scratchpad/` so it can be restarted after the work; reference config `odoo.conf`.
- [ ] T002 Create the disposable test database `clicksale_test_import_je` from `clicksale` with `pg_dump | pg_restore` (credentials from `odoo.conf`); do NOT use Odoo's duplicate-database service, because it terminates the live connections to the source database. Record the database name in `scratchpad/test_db.txt`. It is dropped in T055; it is not a backup.
- [ ] T003 [P] Create empty module files `MOD/wizard/import_journal_entries_parser.py`, `MOD/wizard/import_journal_entries_template.py`, `MOD/wizard/import_journal_entries_wizard.py`, `MOD/tests/import_je_common.py` and register the three wizard modules in `MOD/wizard/__init__.py`.
- [ ] T004 [P] Register the new test modules (`test_import_je_parser`, `test_import_je_foundation`, `test_import_je_template`, `test_import_je_import`, `test_import_je_validation`, `test_import_je_partners`, `test_import_je_currency_analytic`) in `MOD/tests/__init__.py`, each starting as an empty `TransactionCase`/`BaseCase` placeholder file under `MOD/tests/`; name the classes `TestImportJE<Area>` and tag them `import_je`, so the whole set runs with `--test-tags import_je`.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: pure parsing helpers, the two transient models, access rights, menu and view shell. Blocks all stories.

**CRITICAL**: no user story starts before this phase is complete.

### Tests first (RED)

- [ ] T005 [P] Write pure-Python tests in `MOD/tests/test_import_je_parser.py` for: RUT normalization (`76.086.428-5`, `760864285`, `CL760864285`, `76086428-5` all equal), check-digit validation (valid, invalid, `K`), generic RUT detection (`55555555-5`, `66666666-6`, zeros), header matching (case/accent-insensitive, missing/extra/reordered column), number parsing (`1500`, `1500.5`, text rejected), date parsing (`date`, `datetime`, `YYYY-MM-DD` text, other text rejected), blank-row skipping, grouping by Entry Key (non-contiguous rows), limits (5,000 rows, 10 MB), and that an extra column such as an entry number is rejected (FR-016).
- [ ] T006 [P] Write `TransactionCase` tests in `MOD/tests/test_import_je_foundation.py`: both models load; the menu `Importar asientos contables` exists under `account.menu_finance_entries_accounting_miscellaneous`; a user with only `base.group_user` cannot read the wizard model or see the menu; a user in `account.group_account_user` can create the wizard; an accountant without access to the active company, or whose rights exclude the selected journal or an account of the file, cannot import (spec FR-032: no `sudo` on entries or lines); `company_id` defaults to the active company and is read-only (see `data-model.md` `import.journal.entries.wizard.company_id`).

### Implementation

- [ ] T007 Implement in `MOD/wizard/import_journal_entries_parser.py`: `normalize_rut`, `is_valid_rut` (same algorithm as `check_vat_cl` in `addons/l10n_cl_fe/models/res_partner.py:314`), `is_generic_rut`, header contract constants from `contracts/template-format.md`, cell parsers, row grouping into entry plans, and size/row-limit guards; make T005 pass.
- [ ] T008 Implement the transient models in `MOD/wizard/import_journal_entries_wizard.py`: `import.journal.entries.wizard` and `import.journal.entries.wizard.line` with every field of [data-model.md](data-model.md), citing `import.journal.entries.wizard.company_id`, `.journal_id` (required, domain on the company), `.state` (draft/done/error), `.post_after_import` (default False), `.file` (required to import), `.line_ids`, `.error_count`, `.warning_count` and `import.journal.entries.wizard.line.wizard_id` (ondelete cascade), `.severity` (error/warning), `.sheet_row`; an `onchange` on `file` that clears lines and counters and returns `state` to `draft`.
- [ ] T009 [P] Add the two access rows for `account.group_account_user` (read/write/create/unlink) to `MOD/security/ir.model.access.csv` for `model_import_journal_entries_wizard` and `model_import_journal_entries_wizard_line`.
- [ ] T010 Create `MOD/views/import_journal_entries_wizard_views.xml` with the form shell from `contracts/wizard-ui.md` (company, journal, file, post checkbox, template button, import button, footer), the `ir.actions.act_window` (`target="new"`) and the menu item under `account.menu_finance_entries_accounting_miscellaneous`, `groups="account.group_account_user"`, all with explicit external IDs.
- [ ] T011 Register `views/import_journal_entries_wizard_views.xml` in `MOD/__manifest__.py` and bump `version` from `0.11` to `0.12`.
- [ ] T012 Apply the module on the disposable clone (`python odoo-bin -c odoo.conf -d clicksale_test_import_je -u base_localizacion_clientes --stop-after-init`) and run `/base_localizacion_clientes:TestImportJEFoundation` and the parser tests; they must be GREEN. Commit work unit: `feat(base_localizacion_clientes): add journal entries import wizard shell`.

**Checkpoint**: foundation ready; story work can begin.

---

## Phase 3: User Story 1 - Download the template and import a valid file (Priority: P1) 🎯 MVP

**Goal**: download the template, choose a journal, upload a valid file, get draft (or posted) entries in the selected journal with a result summary.

**Independent Test**: on `clicksale` company 3, download the template, fill two balanced entries (3 items each), pick "Operaciones varias", import; two draft entries appear. Maps to quickstart steps 3-5 and 8.

### Tests for User Story 1 (write first, observe RED)

- [ ] T013 [P] [US1] In `MOD/tests/test_import_je_template.py` test the generated workbook: sheets `Entries`, `Instructions`, `Accounts`, `Currencies`; exact 14 headers in contract order; `Instructions!B1` equals `1`; `Accounts` lists only the active company's non-deprecated accounts; `Currencies` lists only active currencies; the template does not change with the selected journal; regenerated per call (FR-004/006/007).
- [ ] T014 [P] [US1] In `MOD/tests/test_import_je_import.py` test the happy path: two balanced entries, 3 items each, journal chosen in the wizard; result `done`, 2 entries / 6 items, entries are `move_type='entry'`, draft, in the selected journal and the active company, dates/reference/notes/labels/amounts as in the file, origin note present on each entry (FR-033); and the temporary `COLUMN_NOT_SUPPORTED_YET` guard: a row with data in Partner Tax ID, Partner Name, Currency Code, Amount in Currency or Analytic Account Code is rejected and nothing is created (removed step by step by T040, T041 and T046, which update this test).
- [ ] T015 [P] [US1] In the same file test `post_after_import=True` posts the entries, including a posted entry in a company on the `Inicia` plan to prove `MOD/models/account_move.py` plan limits do not block entries (research R9); also test posting does nothing to a non-ticked import.
- [ ] T016 [P] [US1] In the same file test the double-click guard: a second `action_import` on a `done` wizard creates nothing; a locked wizard row raises a clear message (FR-029); and the result action returns the created entries (FR-030).

### Implementation for User Story 1

- [ ] T017 [P] [US1] Implement the workbook builders in `MOD/wizard/import_journal_entries_template.py`: `build_template(company)` per `contracts/template-format.md` (headers, required styling, cell comments, number/date formats, currency list validation, instructions text, Accounts and Currencies sheets) and make T013 pass.
- [ ] T018 [US1] Implement `action_download_template` in `MOD/wizard/import_journal_entries_wizard.py`: stores the workbook in `template_file`/`template_filename` and returns the `ir.actions.act_url` to `/web/content` (research R3).
- [ ] T019 [US1] Implement file reading in `MOD/wizard/import_journal_entries_wizard.py`: decode the upload, enforce size/type/version/header/row limits through the parser, produce entry plans (FILE_TYPE, FILE_SIZE, FILE_ROWS, FILE_VERSION, HEADERS messages from `contracts/wizard-ui.md`). Also add the temporary guard `COLUMN_NOT_SUPPORTED_YET` ("Columna aún no soportada: {}"): a row with data in Partner Tax ID, Partner Name, Currency Code, Amount in Currency or Analytic Account Code is rejected, so US1 never drops data silently before US3/US4 exist; T040, T041 and T046 remove it column by column.
- [ ] T020 [US1] Implement entry creation in `MOD/wizard/import_journal_entries_wizard.py`: `action_import` with `FOR UPDATE NOWAIT` lock and `state == 'draft'` re-check (research R8), one `account.move.create` per entry with all lines (`move_type='entry'`, explicit `company_id` and `journal_id`), inside `cr.savepoint()`, optional `action_post()` (entries and lines are created and posted with the user's own rights, no `sudo`), origin note via `message_post`, counters and `created_move_ids`.
- [ ] T021 [US1] Complete the form in `MOD/views/import_journal_entries_wizard_views.xml`: Import button enabled only with journal and file and `state == 'draft'` (`attrs`), result block for `done` (counts, draft/posted, **Ver asientos** button opening the created entries), Spanish labels from `contracts/wizard-ui.md`.
- [ ] T022 [US1] Run T013-T016 on the disposable clone until GREEN. If the posting test of T015 shows that the plan limits block posted entries, restrict those limits to invoices in `MOD/models/account_move.py` (minimal change, same work unit, noted in the commit body); otherwise leave that file untouched. Commit work unit: `feat(base_localizacion_clientes): import journal entries from an Excel template`.

**Checkpoint**: US1 delivers an MVP that imports valid files.

---

## Phase 4: User Story 2 - See every problem before anything is created (Priority: P1)

**Goal**: all-or-nothing import with the complete error report, downloadable, plus the non-blocking warnings.

**Independent Test**: upload a file with an unknown account on row 4, an unbalanced entry and a missing date; nothing is created and all three are listed with their rows. Maps to quickstart step 7.

### Tests for User Story 2 (write first, observe RED)

- [ ] T023 [P] [US2] In `MOD/tests/test_import_je_validation.py` test file/structure errors: not `.xlsx`, corrupt, wrong headers, wrong version, > 5,000 rows, > 10 MB, empty file, text-typed numbers, bad dates, required cells empty, debit and credit both set / both zero / negative.
- [ ] T024 [P] [US2] In the same file test entry-level errors: different date or reference inside one Entry Key, one-line entry, unbalanced entry at the company-currency precision, non-contiguous rows of the same key grouped as one entry.
- [ ] T025 [P] [US2] In the same file test account errors: unknown, duplicated code, deprecated, account `allowed_journal_ids` excluding the chosen journal, journal `account_control_ids` excluding the account (default/suspense exempt), account forcing a different currency, off-balance mixed with normal accounts, journal from another company.
- [ ] T026 [P] [US2] In the same file test lock dates: fiscal lock and period lock (adviser vs non-adviser), a date on or before a tax lock date is NOT rejected by the importer (FR-023), due date before entry date, plus the non-blocking warnings `PARTNER_MISSING`, `DATE_FAR`, `ENTRY_REPEATED` (same journal, date and reference; entries without reference not checked; nothing blocked).
- [ ] T027 [P] [US2] In the same file test atomicity and reporting: a file with errors in several entries lists all of them with sheet row, column, value, message; entry count unchanged afterwards (SC-004); only the first 200 shown with true totals in `error_count`; the error workbook contains every error; a creation-time Odoo rejection rolls everything back and reports `CREATE_FAILED` with the entry key (FR-027).

### Implementation for User Story 2

- [ ] T028 [US2] Implement the structural and required-cell validators in `MOD/wizard/import_journal_entries_wizard.py` (`_validate` phase producing error lines without writing records): REQUIRED, DATE, NUMBER, AMOUNT_SIDE, ENTRY_MISMATCH, ENTRY_LINES, UNBALANCED using the company currency rounding.- [ ] T029 [US2] Implement account and journal validators in `MOD/wizard/import_journal_entries_wizard.py`: ACCOUNT_MISSING, ACCOUNT_AMBIGUOUS, ACCOUNT_DEPRECATED, ACCOUNT_JOURNAL (allowed journals and control accounts with default/suspense exemption), ACCOUNT_CURRENCY, OFF_BALANCE, JOURNAL_COMPANY, with one batched account lookup per file (not per row).
- [ ] T030 [US2] Implement the fiscal/period lock-date and due-date validators (no tax-lock validator: spec FR-023, items carry no taxes) and the three warnings (`PARTNER_MISSING`, `DATE_FAR`, `ENTRY_REPEATED` via one grouped query per research R11b) in `MOD/wizard/import_journal_entries_wizard.py`.
- [ ] T031 [US2] Wire validation before creation in `action_import` (`MOD/wizard/import_journal_entries_wizard.py`): any error sets `state='error'`, persists up to 200 `import.journal.entries.wizard.line` records (`sheet_row`, `column`, `value`, `message`, `severity`) plus the true `error_count`/`warning_count`, writes nothing else and returns the same wizard; a creation exception inside the savepoint rolls back and adds a `CREATE_FAILED` line.
- [ ] T032 [P] [US2] Add the error workbook builder to `MOD/wizard/import_journal_entries_template.py` and `action_download_errors` to `MOD/wizard/import_journal_entries_wizard.py` using `error_file`/`error_filename`.
- [ ] T033 [US2] Add the error panel to `MOD/views/import_journal_entries_wizard_views.xml`: list of lines with severity decoration, counts, **Descargar errores** button, shown when `state == 'error'`; warnings also visible on `done`.
- [ ] T034 [US2] Run T023-T027 on the disposable clone until GREEN, then re-run T013-T016 to confirm no regression. Commit work unit: `feat(base_localizacion_clientes): validate journal entries import with a full error report`.

**Checkpoint**: US1 and US2 together cover the P1 scope (valid import plus safe rejection).

---

## Phase 5: User Story 3 - Multi-currency, partner and due-date items (Priority: P2)

**Goal**: foreign-currency items, partner resolution by RUT/name (create or make visible), due dates.

**Independent Test**: import an entry with one USD item and one partner-linked item and check currency, amount in currency, partner and due date. Maps to quickstart steps 4-6.

### Tests for User Story 3 (write first, observe RED)

- [ ] T035 [P] [US3] In `MOD/tests/test_import_je_currency_analytic.py` test currency: USD item keeps the supplied company-currency debit/credit and `amount_currency` after creation (research R11), missing or wrong-sign `Amount in Currency` rejected (CURRENCY_AMOUNT), unknown/inactive currency rejected (CURRENCY_MISSING), company-currency item with empty or equal amount accepted, `date_maturity` stored.
- [ ] T036 [P] [US3] In `MOD/tests/test_import_je_partners.py` test resolution: existing contact by RUT in any stored format (`CL761234567`, `76123456-7`, `76.123.456-7`) is reused and no contact is created; RUT only in another company adds the active company to `partner_company_ids` while `company_id` and the other companies stay; global contact untouched.
- [ ] T037 [P] [US3] In the same file test creation: no match plus name creates one contact (name, `vat='CL'+9 digits`, `document_number`, `company_id` and `partner_company_ids` equal to the active company, no customer/supplier rank); rows with the same new partner share one contact; invalid RUT, not found without name, and name-only with several matches are errors.
- [ ] T038 [P] [US3] In the same file test the clarified rules: several contacts with the same RUT resolve to the lowest id visible to the company (else lowest overall plus company link) with `PARTNER_DUPLICATE` warning; generic RUTs (`55555555-5`, `66666666-6`, zeros) fall back to name matching; differing name on an existing RUT gives `PARTNER_NAME_DIFF` warning and never renames.
- [ ] T039 [P] [US3] In the same file test all-or-nothing for contacts: a creation failure leaves no new contact and no company link (FR-015b, US3 scenario 6); the result reports contacts created and made visible; an accountant-only user is tested for contact creation rights (plan risk "who may create contacts").

### Implementation for User Story 3

- [ ] T040 [US3] Implement currency and amount validation and line values (`currency_id`, `amount_currency`, `date_maturity`) in `MOD/wizard/import_journal_entries_wizard.py` (CURRENCY_MISSING, CURRENCY_AMOUNT per FR-020/021); remove the `COLUMN_NOT_SUPPORTED_YET` guard for Currency Code and Amount in Currency (T019) and update its test in `MOD/tests/test_import_je_import.py`.
- [ ] T041 [US3] Implement the partner resolver in `MOD/wizard/import_journal_entries_wizard.py` per spec FR-015a and research R6: variant-based `vat`/`document_number` search confirmed by normalization, generic RUT fallback, oldest-id rule with `PARTNER_DUPLICATE`, name matching, in-file dedupe, errors RUT_INVALID / PARTNER_NAME_AMBIGUOUS / PARTNER_NOT_FOUND and warning PARTNER_NAME_DIFF; no writes during validation, only a `PartnerPlan` per key; remove the `COLUMN_NOT_SUPPORTED_YET` guard for Partner Tax ID and Partner Name (T019) and update its test in `MOD/tests/test_import_je_import.py`.
- [ ] T042 [US3] Apply partner plans inside the creation savepoint in `MOD/wizard/import_journal_entries_wizard.py`: create contacts using `with_company` and the user's own rights, setting `res.partner.name`, `res.partner.vat`, `res.partner.document_number`, `res.partner.document_type_id`, `res.partner.company_id` and `res.partner.partner_company_ids` as listed in `data-model.md` "Standard records created > res.partner (created)" and add the company with `sudo().write({'partner_company_ids': [(4, company.id)]})` for contacts that fail `_is_valid_for_company` (`MOD/models/res_partner.py:55`); fill `contacts_created`/`contacts_linked`.
- [ ] T043 [US3] Show the contact counts (`contacts_created`, `contacts_linked`) in the `done` result block of `MOD/views/import_journal_entries_wizard_views.xml`; there is no preview step (spec FR-015b).
- [ ] T044 [US3] Run T035-T039 on the disposable clone until GREEN and re-run the US1/US2 tests. If the accountant-only user cannot create contacts, stop and report to the user instead of widening rights. Commit work unit: `feat(base_localizacion_clientes): resolve and create partners when importing journal entries`.

**Checkpoint**: US1-US3 independently functional.

---

## Phase 6: User Story 4 - Optional analytic account (Priority: P3)

**Goal**: assign an item 100 % to an analytic account by code.

**Independent Test**: import one item with a valid analytic code (distribution 100 %) and one with an unknown code (row error, nothing created).

### Tests for User Story 4 (write first, observe RED)

- [ ] T045 [P] [US4] In `MOD/tests/test_import_je_currency_analytic.py` test: valid code gives `analytic_distribution == {str(id): 100}`; unknown or duplicated code gives `ANALYTIC_MISSING` and nothing is created; an analytic account of another company is not accepted; a global one (`company_id` empty) is.

### Implementation for User Story 4

- [ ] T046 [US4] Implement the analytic lookup (domain `company_id in (False, company)`, exact `code`, one batched query) and the `analytic_distribution` line value in `MOD/wizard/import_journal_entries_wizard.py`; add the `ANALYTIC_MISSING` message handling; remove the `COLUMN_NOT_SUPPORTED_YET` guard for Analytic Account Code (T019) and update its test in `MOD/tests/test_import_je_import.py`.
- [ ] T047 [US4] Run T045 on the disposable clone until GREEN and re-run all earlier tests. Commit work unit: `feat(base_localizacion_clientes): support analytic accounts in the journal entries import`.

**Checkpoint**: all four stories complete.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [ ] T048 [P] Add a performance test in `MOD/tests/test_import_je_import.py` for a 5,000-row valid file (about 1,000 entries): validation plus import under 2 minutes on the clone (SC-002); record the observed time in this file's notes.
- [ ] T049 [P] Add a view-load/rendering test in `MOD/tests/test_import_je_foundation.py` covering the form in `draft`, `error` and `done` states and the Spanish labels.
- [ ] T050 [P] Document the wizard in `MOD/CLAUDE.md` (new section: models, savepoint/lock design, RUT matching rules, partner side effects) and `MOD/README.md` (functional description, template columns).
- [ ] T051 Run the whole module suite on the clone: `python odoo-bin -c odoo.conf -d clicksale_test_import_je -u base_localizacion_clientes --stop-after-init --test-tags /base_localizacion_clientes`; report observed pass/fail counts, including any pre-existing failures, honestly.
- [ ] T052 With the user's confirmation, restart the dev instance on `localhost:8069` against `clicksale` (`-u base_localizacion_clientes`) and run the manual scenario in [quickstart.md](quickstart.md) section 2 on company 3, counting entries and contacts before and after the rejected-import steps (SC-003/SC-004).
- [ ] T053 [P] Verify spec success criteria SC-001, SC-005 (10-entry sample) and SC-007 (manual entry, invoice and payment still work in company 3) and note results in this file.
- [ ] T054 Check `git status` shows only files under `MOD/` (and `specs/` and the clone note), that nothing under `odoo/` changed (constitution IX), and restart any debugger process stopped in T001.
- [ ] T055 Drop the disposable database `clicksale_test_import_je` and delete `scratchpad/test_db.txt` (T002 note); confirm no database other than the original remains.
- [ ] T056 Commit docs and final cleanup as a work unit: `docs(base_localizacion_clientes): document the journal entries import wizard`.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: none. T001, T002 first; T003/T004 parallel.
- **Foundational (Phase 2)**: after Setup. Tests T005/T006 before T007/T008; T009 parallel with T008; T010 after T008; T011 after T010; T012 closes the phase.
- **US1 (Phase 3)**: after Phase 2. Tests T013-T016 are parallel and first; T017 parallel with T018; T019 then T020; T021 after T020.
- **US2 (Phase 4)**: after US1 (it hardens `action_import` and the form built there).
- **US3 (Phase 5)**: after US2 (uses the validation/report pipeline).
- **US4 (Phase 6)**: after US2; may run parallel to US3 only if the two stories touch different parts of `import_journal_entries_wizard.py` in separate branches (same file: default is sequential).
- **Polish (Phase 7)**: after all desired stories; T055 is always last before T056.

### Story independence

- US1 works alone (valid files only); US2 adds safety; US3 and US4 add data resolution and can be delivered separately after US2.

### Within each story

- Tests first and RED; implementation until GREEN; then the story commit. Same-file tasks (the wizard file) are sequential even when their stories are independent.

## Parallel Execution Examples

```text
Phase 2 tests together:    T005 (parser tests)  ||  T006 (foundation tests)
US1 tests together:        T013  ||  T014  ||  T015  ||  T016
US1 builders together:     T017 (template builder)  ||  T018 (download action)   # different concerns, T018 waits for T017 to call it
US2 tests together:        T023  ||  T024  ||  T025  ||  T026  ||  T027
US3 tests together:        T035  ||  T036  ||  T037  ||  T038  ||  T039
Polish together:           T048  ||  T049  ||  T050  ||  T053
```

## Implementation Strategy

### MVP first

1. Phase 1 and Phase 2 (T001-T012).
2. Phase 3 (US1, T013-T022): an accountant can already import valid files.
3. Phase 4 (US2, T023-T034): required before any real use, because without the report a bad file fails with one Odoo error. Treat US1 + US2 as the first deliverable.

### Incremental delivery

4. US3 (partners/currency) then US4 (analytic), each with its own commit, tests green and checkpoint.
5. Polish, manual check in `clicksale` company 3, drop the clone.

### Safety notes

- Never run the automated tests against `clicksale` itself; manual checks on company 3 are the only live checks, and they delete what they create.
- Push, pull request and deployment to the VPS are not part of these tasks and need the user's explicit decision.

## Notes

- [P] = different files and no dependency on an incomplete task.
- Verify tests fail before implementing, and record the RED/GREEN evidence per story in the commit message body or a note under the story.
- Stop at any checkpoint to validate a story independently.
