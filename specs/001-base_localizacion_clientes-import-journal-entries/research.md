# Research: Journal Entries Import Wizard

All items resolved; none left as NEEDS CLARIFICATION. Evidence paths are relative to `C:\Program Files\Odoo 16\server`.

## R1 - Where the wizard lives and how it follows the existing importer

- **Decision**: new `TransientModel` in `addons/base_localizacion_clientes/wizard/`, opened from a window action on a menu item, same placement as `import_purchase_lines_wizard.py`.
- **Rationale**: the module already ships an Excel import wizard (`openpyxl`, error collection before a single `UserError`); same conventions, same dependency, no new moving parts.
- **Alternatives**: a standalone module (rejected: the user asked for this module and company-3 delivery); a controller/endpoint (rejected: no external caller).

## R2 - Menu location

- **Decision**: `parent="account.menu_finance_entries_accounting_miscellaneous"` (the *Journals* section that holds *Journal Entries* and *Journal Items*, `odoo/addons/account/views/account_menuitem.xml:27-28`), `sequence` after the existing items, `groups="account.group_account_user"`.
- **Rationale**: that is exactly the "Diarios contables" block in the user's screenshot. The parent has no groups of its own beyond the grandparent's `group_account_readonly`, so the child group narrows access correctly.
- **Alternatives**: under *Actions* (`menu_finance_entries_actions`, shows "Conciliar") - rejected, the user marked the Diarios block.

## R3 - Template generation and download

- **Decision**: build the workbook in memory with `openpyxl` on demand, store it in a transient `Binary` field, and return `ir.actions.act_url` to `/web/content/?model=import.journal.entries.wizard&id=<id>&field=template_file&filename_field=template_filename&download=true`.
- **Rationale**: Accounts and Currencies sheets must reflect the active company (FR-004), so a static file like `ImportPOL.xlsx` cannot work. The button is `type="object"`, so Odoo saves the unsaved wizard record first and the id exists.
- **Alternatives**: static file in `static/archivos` (rejected: stale account list); a controller route (rejected: extra surface, needs its own access check).

## R4 - Excel parsing

- **Decision**: `openpyxl.load_workbook(io.BytesIO(...), read_only=True, data_only=True)`, read sheet `Entries`, compare the header row with the contract (case/accent-insensitive), reject on mismatch, version marker taken from sheet `Instructions`. Pre-checks before parsing: decoded size <= 10 MB, extension/zip signature, then row count <= 5,000 data rows.
- **Rationale**: `read_only` keeps memory flat for 5,000 rows; `data_only` returns values, not formulas. Dates arrive as `datetime`/`date` when typed as dates; text dates accepted only as `YYYY-MM-DD` (FR spec edge case).
- **Alternatives**: `pandas` (rejected: new dependency); CSV (rejected: user asked for Excel).

## R5 - Odoo rules that must be reproduced in the validation phase (from core source)

| Rule | Evidence | Validation check | Also caught at creation |
|------|----------|---------------|-------------------------|
| Entry balanced at company-currency precision | `odoo/addons/account/models/account_move.py:1751-1796` | sum debit vs sum credit rounded with `company.currency_id.round` | yes (UserError) |
| Fiscal/period lock date | `account_move.py:1800-1809`, `company.py:380-388` | `company._get_user_fiscal_lock_date()`; `move.date <= lock` is an error | yes |
| Tax lock date | `account_move_line.py:1253-1259` | lines carry no taxes/tax tags, so never triggered; kept as creation-time safety net | yes |
| Deprecated account | `account_move_line.py:1191-1193` | `account.deprecated` | yes |
| Account forces a currency | `account_move_line.py:1195-1197` | account currency must equal company or line currency | yes |
| Account allowed journals | `account_move_line.py:1199-1200` | `allowed_journal_ids` vs wizard journal | yes |
| Journal control accounts (default/suspense exempt) | `account_move_line.py:1202-1209` | `journal.account_control_ids`, exempting `default_account_id`/`suspense_account_id` | yes |
| Off-balance accounts cannot mix, no taxes | `account_move_line.py:1211-1220` | `internal_group == 'off_balance'` all-or-none per entry | yes |
| Unique posted name per journal | `account_move.py:1726-1748` | file never sets the name; sequence handles it | yes |
| Journal type vs move type | `account_move.py:1818-1824` | applies to invoices only; entries accept any journal | n/a |
| Company consistency (`_check_company_auto`) | `account_move.py:64` | journal and account must belong to the active company (accounts may be shared: use `company_id` match as the model does) | yes |
| Receivable/payable consistency | `account_move_line.py:1223-1235` | invoices only; used just for the non-blocking "partner missing" warning on receivable/payable accounts | n/a |

- **Decision**: validation-phase checks mirror these in Python for fast, complete feedback; creation still runs the real constraints, and any rejection rolls everything back and is reported with the entry key (FR-027).
- **Alternatives**: rely only on Odoo exceptions (rejected: one error at a time, violates US2); create then post in a loop and keep partial results (rejected: violates FR-028).

## R6 - Partner resolution on real data (`clicksale`)

Measured on `clicksale` (read-only queries):

- 34,866 contacts have a non-empty `vat`; 33,421 look like `CL` + 9 digits; others are `76826701-4`, `79.827.250-0`, `20520256-8`, plain digits, or text junk.
- 12 contacts have `CL0`, many have `CL000000000`; `l10n_cl_fe` itself excludes `CL555555555` (generic RUT) when looking contacts up (`addons/l10n_cl_fe/models/res_partner.py:249-256`).
- 6,017 normalised RUTs map to more than one contact.
- `l10n_cl_fe` writes `vat = "CL" + zfill(9)` and `document_number = "NN.NNN.NNN-D"` with `document_type_id = l10n_cl_fe.dt_RUT` (`res_partner.py:259-288`); `check_vat_cl` (`res_partner.py:314`) is the check-digit rule.
- **Decision**: normalise to `[0-9K]` only, `zfill(9)`, validate with the `check_vat_cl` algorithm, and search `vat in {CL+n9, n9, dashed, dotted}` OR `document_number in {…}`; confirm candidates by normalising in Python. Generic RUTs (`55555555-5`, `66666666-6`, all zeros) are treated as no tax ID and fall back to name matching (spec FR-015a item 9). When several active candidates match, the lowest id among those visible to the company is used (else the lowest id overall, which triggers the company link) and a `PARTNER_DUPLICATE` warning lists the others (clarified 2026-12-21). Name-only matching with several candidates stays a blocking error.
- **Rationale**: exact `vat =` on a single format would miss most matches and create duplicates; placeholders would produce spurious ambiguity errors.
- **Alternatives**: always `vat = 'CL%s'` (rejected, misses legacy formats); fuzzy name matching (rejected, risk of linking to the wrong person).

## R7 - Creating and linking contacts

- **Decision**:
  - Visible to the company: `partner._is_valid_for_company(company)` (`models/res_partner.py:55`). When false, `sudo().write({'partner_company_ids': [(4, company.id)]})`; `company_id` stays (CLAUDE.md BASELOCCLI-009 invariant; `_link_document_companies` does the same, `res_partner.py:81`).
  - New contact: `name`, `vat='CL'+n9`, `document_number` formatted, `document_type_id=l10n_cl_fe.dt_RUT`, `company_id=company`, `partner_company_ids=[(6,0,[company.id])]`, no `customer_rank/supplier_rank`. Created under `with_company(company)`.
  - Dedupe inside the file by normalised RUT (or normalised name when no RUT) so rows share one record.
- **Rationale**: reuses the module's own predicate and write pattern; the user confirmed the "add company to `partner_company_ids`" rule.
- **Open check**: creating a contact with `document_type_id` must pass `l10n_cl_fe` `write/create` constraints; the test in the plan creates one with RUT and one name-only.

## R8 - Atomicity and double click

- **Decision**: wizard `state` selection (`draft`, `done`, `error`); at the start of the import action lock the row with `SELECT id FROM import_journal_entries_wizard WHERE id=%s FOR UPDATE NOWAIT` and re-check `state == 'draft'`; do creation inside `with self.env.cr.savepoint():`. Validation errors do not raise: they are written as wizard lines and the action returns the same wizard so the transaction commits and the user sees the report. Creation errors are caught around the savepoint, which rolls back entries and contacts together, then recorded as one error line.
- **Rationale**: raising `UserError` would roll back the wizard lines themselves and show only a dialog (the existing importer's limitation, single message). Savepoint gives all-or-nothing without losing the report.
- **Alternatives**: unique token per file hash (rejected: re-importing the same file into another journal is explicitly allowed).

## R9 - Interaction with existing module and localization code

- `models/account_move.py` `create()` enforces plan limits (`max_ventas`, `max_dtes`) for posted *invoices* (module `CLAUDE.md`). **Decision**: add a test that a posted `move_type='entry'` is unaffected on an `Inicia` plan company; if it is affected, restrict the check by move type (minimal fix in the same module). Not yet verified in code; tracked as a task.
- `l10n_cl_fe` `account.move._post` acts on `out_invoice/out_refund` only (`addons/l10n_cl_fe/CLAUDE.md` folio section), so entries are untouched.
- `account.move` partner check is relaxed by BASELOCCLI-010; because the importer makes partners valid beforehand, that fallback is not relied on.

## R10 - Analytic accounts

- `account.analytic.account` has `company_id` and a `code` field (`odoo/addons/analytic/models/analytic_account.py:59`); company 3 sees 2 (own or shared). **Decision**: match by `code` exactly one account with `company_id in (False, company)`; assign `analytic_distribution = {str(id): 100}`. Not found, ambiguous -> blocking error.

## R11 - Currency and amounts

- **Decision**: compare amounts rounded with the company currency (balance) and the line currency (`amount_currency`); require `amount_currency` sign equals `debit - credit` sign when currency differs from company currency (spec FR-021); lines are created with explicit `debit`, `credit`, `currency_id`, `amount_currency`. A test creates a USD line and reads back `balance` to confirm Odoo keeps the supplied company-currency amount.
- **Alternatives**: auto-convert with the rate (rejected: spec assumes user-supplied company-currency amounts).

## R11b - Repeated import warning (clarified 2026-12-21)

- **Decision**: one grouped `search_count`/`search_read` on `account.move` per distinct (date, ref) of the file, filtered by `journal_id` and `company_id`, any state; hits produce `ENTRY_REPEATED` warnings (non-blocking). Entries without a Reference are skipped.
- **Rationale**: opening balances and adjustments can legitimately repeat date and reference, so blocking would give false positives; a warning is enough to catch an accidental re-upload.

## R12 - Error reporting model

- **Decision**: `import.journal.entries.wizard.line` (transient, `wizard_id`, `severity` error|warning, `sheet_row`, `column`, `value`, `message`), shown in a list inside the wizard, capped at 200 displayed with the true total stored on the wizard; full list written to an `.xlsx` (`error_file`) offered by a **Download errors** button.
- **Rationale**: lets the form render errors without HTML hacks and keeps text translatable.

## R13 - Language and artifacts

- Module user-facing copy is Spanish (existing wizard strings are Spanish/English mix, README and views Spanish). **Decision**: Spanish labels/messages as plain strings (no `i18n` folder exists in the module), English identifiers and comments.
