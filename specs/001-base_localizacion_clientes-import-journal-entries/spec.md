# Feature Specification: Journal Entries Import Wizard

**Feature Branch**: `001-base_localizacion_clientes-import-journal-entries`

**Created**: 2026-12-21

**Status**: Draft

**Target module**: `base_localizacion_clientes` (transversal; see Assumptions)

**Target database / company**: `clicksale`, `company_id = 3` (COMERCIAL VITUCO SPA., CLP), Odoo 16 at `localhost:8069`

**Input**: User description: "Add, in the Accounting menu, a wizard to import journal entries. The wizard offers a downloadable Excel template the user must fill in, and in the same wizard the user uploads the file and presses an Import button. Validate that the account code exists plus any other validation that can be derived from the Odoo source for the journal entry model. Build the Excel template from the fields relevant to the Odoo 16 accounting models."

## Clarifications

### Session 2026-12-21

- Q: When a RUT in the file matches several existing contacts, what should the wizard do? → A: Use the oldest one (lowest id) and show a warning.
- Q: What should happen when the same file is imported again into the same journal in another session? → A: Warn, without blocking, if an entry with the same journal, date and reference already exists.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Download the template and import a valid file (Priority: P1)

An accountant opens **Accounting > Journal Entries (section) > Import Journal Entries**, selects the **Journal** the entries will belong to, downloads the Excel template, fills in one row per journal item (several rows share an entry key to form one entry), uploads the file in the same window and presses **Import**. The system creates the entries in the selected journal of the active company, in draft, and shows how many entries and items were created with a link to open them.

**Why this priority**: It is the whole point of the feature. Without it nothing else has value, and it replaces manual keying of opening balances, adjustments and migrations.

**Independent Test**: On `clicksale` with company 3 active, download the template, fill two balanced entries (3 items each) using real account codes, select the journal "Operaciones varias" in the wizard, import, and confirm two draft entries with the expected items appear in Journal Entries.

**Acceptance Scenarios**:

1. **Given** the wizard is open, **When** the user presses **Download template**, **Then** an `.xlsx` file is downloaded containing the data sheet with the documented columns, an instructions sheet, and a reference sheet listing the active company's valid accounts. The template does not depend on the journal selected.
2. **Given** a filled template with two balanced entries and a journal selected in the wizard, **When** the user uploads it and presses **Import**, **Then** two draft entries are created in company 3, all in the selected journal, each with the dates, reference, items, partners and amounts of the file, and the wizard reports "2 entries / 6 items created".
3. **Given** the user ticks **Post entries after import**, **When** the import succeeds, **Then** the entries are posted instead of left in draft.
4. **Given** a successful import, **When** the user clicks the result link, **Then** the list of the created entries opens.

---

### User Story 2 - See every problem in the file before anything is created (Priority: P1)

If the file has any problem, nothing is created. The wizard lists every error with the sheet row number, the column, the offending value and a plain-language reason, so the user can fix the whole file in one pass instead of one error at a time.

**Why this priority**: Accounting data must never be half-imported. Row-level feedback is what makes the feature usable at volume.

**Independent Test**: Upload a file with an unknown account code on row 4, an unbalanced entry and a missing date; confirm no entry is created and all three problems are listed with their rows.

**Acceptance Scenarios**:

1. **Given** a file whose row 4 uses an account code that does not exist in company 3, **When** the user imports, **Then** no entry is created and the report states "Row 4, Account Code: account '999999' does not exist in this company".
2. **Given** a file with an entry whose debits differ from its credits, **When** the user imports, **Then** the report names the entry key, the total debit and total credit, and nothing is created.
3. **Given** a file with errors in several entries, **When** the user imports, **Then** the report lists the errors of all entries, not only the first one.
4. **Given** the report is shown, **When** the user wants to work offline, **Then** they can download the errors as a file keyed by row number.

---

### User Story 3 - Multi-currency, partner and due-date items (Priority: P2)

The user imports items in a foreign currency (amount in currency plus the currency code), items tied to a customer or supplier (by tax ID and/or name, creating the contact when it does not exist), and items with a due date, and the created entries carry them correctly.

**Why this priority**: Needed for receivable/payable opening balances and foreign-currency adjustments, but the basic flow works without it.

**Independent Test**: Import an entry with one USD item and one partner-linked item and confirm currency, amount in currency, partner and due date on the created items.

**Acceptance Scenarios**:

1. **Given** an item with currency `USD` and an amount in currency, **When** imported, **Then** the item stores both the currency amount and its company-currency debit/credit as given in the file.
2. **Given** an item whose partner tax ID matches exactly one existing contact, **When** imported, **Then** the item is linked to that contact and no new contact is created.
3. **Given** an item with a partner name (and optionally a tax ID) that matches no existing contact, **When** imported, **Then** a new contact is created for company 3 with that name and tax ID, and the item is linked to it; the result reports how many contacts were created.
4. **Given** several rows naming the same new partner (same tax ID, or same name when no tax ID), **When** imported, **Then** only one contact is created and all rows link to it.
5. **Given** an invalid tax ID, or a tax ID not found with no partner name, **When** imported, **Then** the row is reported as an error and nothing is created, including contacts.
6. **Given** an import that fails for any reason, **When** the user checks Contacts, **Then** no contact from the file was created.
7. **Given** a tax ID that matches several existing contacts, **When** imported, **Then** the oldest one (lowest id) is used and a warning names the contacts that were not used.

---

### User Story 4 - Optional analytic account (Priority: P3)

The user may give an analytic account code on an item; the created item is assigned 100 % to that analytic account.

**Why this priority**: Useful for cost-center reporting but not required for correct books.

**Independent Test**: Import one item with a valid analytic account code and confirm the distribution; import one with an unknown code and confirm the row error.

**Acceptance Scenarios**:

1. **Given** a valid analytic account code, **When** imported, **Then** the item is distributed 100 % to it.
2. **Given** an unknown analytic account code, **When** imported, **Then** the row is reported as an error and nothing is created.

---

### Edge Cases

- Empty rows between data rows are ignored; a row with only some columns filled is validated as a normal row.
- Header row altered, columns renamed, reordered or missing: the file is rejected with a message pointing to the template version.
- Uploaded file is not `.xlsx`, is empty, is password-protected or corrupt: rejected with a clear message.
- Numbers typed as text (`"1.500,00"`, `"$ 1500"`) or with thousands separators: rejected with a row error unless unambiguously numeric.
- Dates typed as text instead of dates: accepted only for the unambiguous `YYYY-MM-DD` format; otherwise a row error.
- An item with both debit and credit greater than zero, with both zero, or with a negative value.
- One entry key used with different dates or references on different rows.
- No journal selected in the wizard: the Import button stays disabled.
- The user changes the selected journal after uploading the file: validation runs against the journal selected at import time, so the same file can be re-imported into another journal.
- The same entry key appears in non-contiguous rows: still treated as one entry.
- Entry date on or before a fiscal or period lock date, or before a tax lock date for items affecting tax reports.
- Selected journal whose control accounts or the accounts' allowed journals exclude accounts used in the file.
- Account marked deprecated, or forcing a secondary currency different from the item's currency.
- Off-balance-sheet account mixed with normal accounts in the same entry.
- Very large file (above the row limit): rejected before processing with the limit stated.
- The user double-clicks **Import**: entries must not be created twice.
- The same file is imported again later into the same journal: a warning per repeated entry (FR-029a), but the import proceeds.
- User switches active company between downloading the template and importing: the import uses the company active at import time, and the reference sheets must be regenerated per download.
- Same person written with different names in different rows and no tax ID: treated as different contacts (exact-name matching only).
- A new partner's name or tax ID collides with a contact the user cannot see (another company): for a tax ID, rule 3 adds the active company to that contact's Companies list; for names, a new contact is created.
- Entry sequence name already used in a posted entry of the same journal (only possible if the file provides a name; see FR-016).

## Requirements *(mandatory)*

### Functional Requirements

**Menu and wizard**

- **FR-001**: The Accounting menu MUST contain a new item **Import Journal Entries**, in the *Journal Entries* section next to **Journal Entries** and **Journal Items**, visible only to users in the Accountant group or higher.
- **FR-002**: The item MUST open a single wizard window that contains, together: a required **Journal** selector (listing all the active company's journals, of every type), a **Download template** button, a file upload field, an optional **Post entries after import** checkbox (default off), and an **Import** button. The Import button MUST stay disabled until a journal and a file are selected. All entries of one import belong to the selected journal; importing into several journals requires one import per journal, reusing the same template.
- **FR-003**: The wizard MUST operate on the company active in the session at the time of import; entries MUST be created only in that company.

**Template**

- **FR-004**: **Download template** MUST produce an `.xlsx` file with these sheets: **Entries** (data entry, with a header row and one example row), **Instructions** (column meaning, required/optional, format, examples, template version) and reference sheet **Accounts** (code and name of the active company's non-deprecated accounts), plus **Currencies** (active currency codes).
- **FR-005**: The **Entries** sheet MUST have one row per journal item, with these columns (required marked *):
  - Entry-level (repeated on every row of the same entry): **Entry Key*** (free text that groups rows), **Date***, **Reference**, **Notes**.
  - Item-level: **Account Code***, **Label**, **Partner Tax ID**, **Partner Name**, **Debit**, **Credit**, **Currency Code**, **Amount in Currency**, **Due Date**, **Analytic Account Code**.
- **FR-006**: The template MUST mark required columns visually and include cell guidance (date format, decimal format, list validation for Currency Code where the format supports it). The template has no journal column: the journal is chosen in the wizard.
- **FR-007**: The template MUST carry a version marker; the importer MUST reject files whose marker or column headers do not match a supported version.

**Parsing and grouping**

- **FR-008**: Rows MUST be grouped into entries by **Entry Key**. All rows of one entry MUST share the same Date and Reference; any difference MUST be reported as an error naming the entry key and rows.
- **FR-009**: Empty rows MUST be ignored. Cells MUST be trimmed. Amounts MUST be read as numbers; dates as dates.
- **FR-010**: Files above a maximum of 5,000 item rows or 10 MB MUST be rejected before processing, stating the limit.

**Validations (all executed before anything is created; any error blocks the whole import)**

*File and structure*

- **FR-011**: The file MUST be a readable `.xlsx` with the supported headers (FR-007).
- **FR-012**: Required cells MUST be filled: Entry Key, Date, Account Code, and at least one of Debit or Credit.

*Master data existence (company-scoped)*

- **FR-013**: **Account Code** MUST match exactly one account of the active company. Unknown, ambiguous or deprecated accounts MUST be rejected, naming the code.
- **FR-014**: The journal selected in the wizard MUST belong to the active company; this MUST be re-checked at import time. Journals of every type are valid.
- **FR-015**: **Currency Code**, when given, MUST match an active currency. **Analytic Account Code**, when given, MUST match exactly one analytic account usable by the active company.
- **FR-015a**: Partner resolution, per item, using **Partner Tax ID** and **Partner Name** (both optional; an item with neither has no partner):
  1. A given Tax ID MUST be a valid Chilean RUT (format and check digit, ignoring dots, dashes and case). Invalid ones are rejected.
  2. If a Tax ID is given, it is matched first against existing contacts visible to the active company (its own, global and shared ones). One match is used. When several contacts match the same RUT, the oldest one (lowest id) among those visible to the active company is used and a non-blocking warning lists the other matching contacts; if none of them is visible to the active company, rule 3 applies to the oldest of all matches.
  3. If a contact with that Tax ID exists only in other companies (the active company is not in its **Companies** list, `partner_company_ids`), the active company MUST be added to that list so the contact becomes visible in the active company, instead of creating a duplicate. The contact's main company is NOT changed and its existing companies are kept (module rule BASELOCCLI-009). A global contact (empty list) needs no change.
  4. If no Tax ID is given, the Partner Name is matched exactly (case- and accent-insensitive) among the active company's contacts: one match is used, several are an error.
  5. If nothing matches and a **Partner Name** is given, a new contact is created with the active company as its main company and as the only entry in its **Companies** list, with that name and the Tax ID (if given); it is a plain contact, with no customer or supplier role set.
  6. If nothing matches and no Partner Name is given, the row is an error.
  7. If a Tax ID matches an existing contact and a different Partner Name is given, the existing contact wins and a non-blocking warning shows the difference; the existing contact is never renamed.
  8. Rows naming the same new partner (same Tax ID, or same name without Tax ID) MUST share a single created contact.
  9. Generic or placeholder tax IDs (`55.555.555-5`, `66.666.666-6`, all zeros) MUST be treated as if no Tax ID was given (matching and creation fall back to the Partner Name), because the database holds many contacts sharing them. Stored RUT formats vary (`CL` + 9 digits, with or without dashes and dots), so matching compares normalized RUTs, not raw text.
- **FR-015b**: Contact creation and the addition of the active company to existing contacts' **Companies** list are part of the atomic operation defined in FR-028. The result shown after a successful import MUST state how many contacts were created and how many were made visible in the active company. The wizard has a single **Import** action (no separate preview step), so no count is announced before the import runs.
- **FR-016**: The file MUST NOT set the entry number; numbering follows the journal sequence. This is satisfied by design: the template has no entry-number column, and the header contract rejects any extra column.

*Accounting rules taken from the Odoo 16 journal entry and journal item models*

- **FR-017**: Each entry MUST be balanced: the sum of debits equals the sum of credits, compared at the company currency's decimal precision. Each entry MUST have at least two items.
- **FR-018**: Each item MUST have either a positive debit or a positive credit, never both, never both zero, never negative.
- **FR-019**: The account MUST be allowed in the selected journal: respect the account's *Allowed Journals* and the journal's *Control-Access* accounts (journal default and suspense accounts are always allowed).
- **FR-020**: If the account forces a currency, the item's currency MUST be that currency or the company currency; otherwise it is rejected with the same explanation Odoo gives.
- **FR-021**: If **Currency Code** differs from the company currency, **Amount in Currency** MUST be provided and have the same sign as the item balance (positive for debit, negative for credit); if the currency equals the company currency, **Amount in Currency** MUST be empty or equal to the item amount.
- **FR-022**: Off-balance-sheet accounts MUST NOT be mixed with other account types in the same entry.
- **FR-023**: The entry date MUST be after the user's applicable fiscal lock date (period lock date for non-advisers, fiscal-year lock date for advisers). The tax lock date is not validated by the importer: imported items carry no taxes or tax tags (FR-026), so they cannot affect a tax statement. If the system rejects an entry for that reason anyway, FR-027 applies.
- **FR-024**: Receivable and payable account items SHOULD carry a partner; when missing, the importer MUST show a non-blocking warning. A due date, when given, MUST NOT be earlier than the entry date.
- **FR-025**: Entry date MUST be a valid date; dates too far from today (more than ±10 years) MUST produce a non-blocking warning.
- **FR-026**: Taxes, tax lines, product lines and reconciliation are NOT imported; the entries are manual journal entries (type *Journal Entry*) whose items carry no taxes.

*Consistency with the system at the moment of import*

- **FR-027**: Validations MUST be re-checked against the real system rules at creation time. If the system rejects an entry despite passing the validation-phase checks, the whole import MUST be rolled back and the system's message shown with the entry key.

**Result and safety**

- **FR-028**: The import MUST be atomic: either all entries are created or none.
- **FR-029**: Repeated clicks or re-uploading the same file MUST NOT create duplicates within the same wizard session; the wizard MUST show the result state after success and disable further import.
- **FR-029a**: For each entry that has a Reference, if an entry with the same journal, the same date and the same reference already exists in the active company (any state), the importer MUST show a non-blocking warning naming the entry key and the existing entry, so the user can notice a repeated import. Nothing is blocked and nothing is skipped; entries without a Reference are not checked.
- **FR-030**: After success, the wizard MUST show the number of entries and items created, whether they are draft or posted, and an action to open the created entries.
- **FR-031**: After failure, the wizard MUST show every error (up to 200; with the total count if more) with sheet row, column, value and reason, and offer the full list as a download.
- **FR-032**: A user without access to the target company MUST NOT be able to import into it, and the import MUST respect the user's journal and account access rights.
- **FR-033**: Every created entry MUST record its origin (imported through the wizard, with file name) in its chatter/notes so it can be traced and filtered.
- **FR-034**: All user-facing texts MUST be Spanish (Chile), the module's existing user-facing language; code and technical artifacts MUST be English.

### Key Entities *(include if feature involves data)*

- **Import wizard session**: the transient dialog holding the uploaded file, the "post after import" choice, the active company, the validation result and the creation result.
- **Template file**: the Excel workbook with Entries, Instructions, Accounts and Currencies sheets and a version marker.
- **Journal entry**: header with the journal chosen in the wizard, date, reference, notes, company; created as a manual entry, draft or posted.
- **Contact (partner)**: existing or created during the import, identified by tax ID and name.
- **Journal item**: line of an entry with account, label, partner, debit, credit, currency and amount in currency, due date and optional analytic assignment.
- **Validation error**: row number, column, value, reason; also non-blocking warnings.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user can go from opening the wizard to having a 100-entry file imported in under 5 minutes, excluding the time spent filling the file.
- **SC-002**: A 5,000-row valid file is validated and imported in under 2 minutes.
- **SC-003**: 100 % of the blocking cases in FR-011 to FR-025 (every case defined there as an error or rejection) are rejected with the problem row identified, and in those cases zero entries are created. The non-blocking warnings (missing partner on a receivable/payable account, date more than 10 years from today, repeated import, partner name difference, duplicate RUT) never prevent an import.
- **SC-004**: After any rejected import, the number of journal entries in the company is exactly the same as before (verified by count).
- **SC-005**: Entries created from a valid file match the file exactly: for every entry the totals of debit and credit and the number of items equal the file's (verified on a sample of at least 10 entries).
- **SC-006**: On a first attempt, at least 90 % of the accountants asked to fix a file with 5 seeded errors can correct all of them using only the error report.
- **SC-007**: No existing accounting flow changes behavior: manual entry creation, invoices and payments in company 3 work as before the feature is installed.

## Assumptions

- The user works in database `clicksale` with company 3 (COMERCIAL VITUCO SPA., CLP) active; the feature is generic and uses the active company, so it works in any company where the module is installed, but acceptance is run on company 3. Company 3 has 166 accounts (none deprecated), 13 journals, no lock dates set, and about 85,900 existing entries, so "zero side effects" checks are done by counting entries before/after.
- `base_localizacion_clientes` is transversal and already depends on `account`; adding this wizard adds a menu to every company that has the module (constitution Principle II). The wizard is meant to be harmless elsewhere. If a client must not see it, group-based visibility is the control.
- Reading and writing `.xlsx` relies on the spreadsheet library already used by the module's purchase-lines importer; no new dependency is introduced. A missing library gives a clear message, as the existing wizard does.
- Template version 1 imports manual entries only (no taxes, products, reconciliations, attachments, multi-sheet). These can be added later as new template versions.
- Entries are created in **draft** by default (the safest choice and lets the accountant review); posting is an explicit checkbox.
- The import is **all-or-nothing** for the whole file, not per entry, because partial accounting imports are hard to reconcile and re-run.
- Partner matching uses the Chilean tax ID (RUT) normalized (dots and dashes ignored, check digit case-insensitive); name matching is used only when no tax ID is given. Created contacts are plain contacts (no customer/supplier rank, no address). This reverses the earlier default: the import now has a side effect on contacts, limited to creating contacts and to adding the active company to the **Companies** list of an existing contact found by tax ID in other companies; existing contacts are never edited otherwise. Adding the company is part of the same all-or-nothing operation and is reported in the result (how many contacts were linked to the company).
- Selecting a sale or purchase journal is allowed; the entries are still manual entries (type *Journal Entry*), and Odoo only restricts journals by type for invoices.
- Amounts in the file are already in each currency's units (no thousands separators). Company-currency debit/credit are always supplied by the user; the system does not convert using exchange rates.
- Analytic assignment is 100 % to one account; splits are out of scope.
- The maximum size (5,000 item rows, 10 MB) is a starting limit and may be raised after measuring.
- Menu visibility and the import action use the Accountant access group; posting additionally requires whatever rights Odoo demands to post entries.
- Local verification is done on a **copy** of `clicksale` or an isolated instance, never on production data (constitution Principles IV and V); the existing 8069 instance has the debugger-driven `-u` behavior documented in project memory.
- Core Odoo source is read-only (Principle IX); all behavior is added by inheritance in the module.

### Reference: where each validation comes from (Odoo 16 core, read-only)

| Rule | Source in `odoo/addons/account/models/` |
|------|------------------------------------------|
| Entry balanced at currency precision | `account_move.py` `_check_balanced`, `_get_unbalanced_moves` |
| Fiscal / period lock date | `account_move.py` `_check_fiscalyear_lock_date`; `company.py` `_get_user_fiscal_lock_date` |
| Tax lock date | `account_move_line.py` `_check_tax_lock_date` |
| Journal entry numbering is unique per journal | `account_move.py` `_check_unique_sequence_number` |
| Deprecated account, forced currency, allowed journals, journal control accounts | `account_move_line.py` `_check_constrains_account_id_journal_id` |
| Off-balance accounts cannot be mixed, no taxes, not reconcilable | `account_move_line.py` `_check_off_balance` |
| Receivable/payable consistency (applies to invoices, informs the partner warning) | `account_move_line.py` `_check_payable_receivable` |
| Company consistency of journal, account, partner | `account_move.py` `_check_company_auto = True`; `base_localizacion_clientes` partner predicate (BASELOCCLI-010) |
