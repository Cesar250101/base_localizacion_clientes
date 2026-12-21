# Data Model: Journal Entries Import Wizard

Only transient models are added. Persistent data written by the feature: `account.move`, `account.move.line` (standard models), and `res.partner` (create / `partner_company_ids` link).

## `import.journal.entries.wizard` (TransientModel)

| Field | Type | Notes |
|-------|------|-------|
| `company_id` | Many2one `res.company` | default `env.company`, readonly; the company all records are created in (FR-003) |
| `journal_id` | Many2one `account.journal` | required; domain `[('company_id','=',company_id)]`, all types (FR-002/014) |
| `post_after_import` | Boolean | default False (FR-002) |
| `file` / `filename` | Binary / Char | uploaded `.xlsx` |
| `template_file` / `template_filename` | Binary / Char | generated on **Download template** |
| `state` | Selection `draft` / `done` / `error` | drives which footer buttons and panels show (FR-029) |
| `line_ids` | One2many `import.journal.entries.wizard.line` | errors and warnings, capped at 200 displayed |
| `error_count` / `warning_count` | Integer | true totals even when display is capped (FR-031) |
| `error_file` / `error_filename` | Binary / Char | full error list as `.xlsx` |
| `entries_created` / `items_created` | Integer | result (FR-030) |
| `contacts_created` / `contacts_linked` | Integer | result (FR-015b) |
| `created_move_ids` | Many2many `account.move` (transient relation) | opened by the result button |

Constraints: `file` required to import; button hidden unless `state == 'draft'` and `journal_id` and `file` set.

State transitions:

```text
draft --validate fails--> error   (lines written, nothing else written; user can fix the file and re-upload, which resets to draft)
draft --validate ok, create ok--> done
draft --validate ok, create raises--> error (savepoint rolled back; one error line with entry key and Odoo message)
```

Re-upload (`onchange file`) clears lines/counters and returns `state` to `draft`.

## `import.journal.entries.wizard.line` (TransientModel)

| Field | Type | Notes |
|-------|------|-------|
| `wizard_id` | Many2one, ondelete cascade | |
| `severity` | Selection `error` / `warning` | warnings never block |
| `sheet_row` | Integer | 1-based row in `Entries`; 0 for file-level problems |
| `column` | Char | header text of the column, empty for entry-level problems |
| `value` | Char | offending cell value as read |
| `message` | Char | Spanish, plain language |
| `entry_key` | Char | for entry-level errors (balance, mixed dates) |

## In-memory structures (no tables)

- **ParsedRow**: `sheet_row`, raw cells, typed cells (Decimal debit/credit, `date`, normalised RUT, trimmed text).
- **EntryPlan**: `entry_key`, `date`, `ref`, `narration`, `rows[]`, totals; produced by grouping on Entry Key (FR-008).
- **PartnerPlan**: key (normalised RUT or normalised name), action `use` | `link_company` | `create`, `partner_id`, `rows[]`.

## Standard records created

| Record | Values the wizard sets |
|--------|------------------------|
| `account.move` | `move_type='entry'`, `company_id`, `journal_id` (wizard), `date`, `ref`, `narration`, `line_ids`; plus a chatter note "Importado desde asistente: <file name>" (FR-033) |
| `account.move.line` | `account_id`, `name`, `partner_id`, `debit`, `credit`, `currency_id`, `amount_currency`, `date_maturity`, `analytic_distribution={id:100}`; no `tax_ids` |
| `res.partner` (created) | `name`, `vat='CL'+9 digits`, `document_number` formatted, `document_type_id=l10n_cl_fe.dt_RUT` when RUT given, `company_id=company`, `partner_company_ids=[company]` |
| `res.partner` (existing, not valid for company) | only `partner_company_ids += company`; nothing else edited |

## Validation rules (field level)

See the rule catalogue in [spec.md](spec.md) FR-011 to FR-027 and the code-evidence table in [research.md](research.md) R5; error messages are listed in [contracts/wizard-ui.md](contracts/wizard-ui.md).
