# Quickstart: validating the Journal Entries Import Wizard

Run from `C:\Program Files\Odoo 16\server`. Do not run automated tests against `clicksale` data; use a throwaway database (see plan Risks).

## 1. Automated tests

```bash
python odoo-bin -c odoo.conf -d <throwaway_db> -u base_localizacion_clientes --stop-after-init --test-tags import_je
```

Expected: all pure-Python and `TransactionCase` tests pass. Order of work: write the failing tests first (constitution V), then implement.

Coverage to expect (maps to spec): parser and RUT helpers (FR-009/011, edge cases), every validation in [contracts/wizard-ui.md](contracts/wizard-ui.md), balanced and unbalanced entries (SC-003/005), atomic rollback including contacts (FR-028, US3 scenario 6), partner resolution (new, existing, other-company link, ambiguous, placeholder RUT), foreign currency line, analytic distribution, posting option, double-click guard, plan-limit non-interference for entries (R9).

## 2. Manual check in `clicksale`, company 3 (user-directed, local instance on 8069)

Prerequisite: apply the module with `-u base_localizacion_clientes`. If the VS Code debugger process serves 8069, stop that PID first when files were added (project memory).

1. Log in, select only **COMERCIAL VITUCO SPA.** (company 3).
2. Open **Contabilidad > Diarios contables > Importar asientos contables**.
3. Select journal **Operaciones varias** and press **Descargar plantilla**. Open the file: sheets `Entries`, `Instructions`, `Accounts` (166 rows), `Currencies`.
4. Fill two balanced entries (3 items each) with real account codes; use one RUT that exists in another company and one new partner name.
5. Upload, press **Importar**. Expect "2 asientos / 6 líneas", 1 contact created, 1 contact made visible; entries are draft in **Operaciones varias**.
6. Open the existing contact and check **Compañías** now includes company 3, main company unchanged.
7. Repeat with an unknown account code, an unbalanced entry and a missing date: expect all three errors listed with rows, no new entries, no new contacts (compare entry count and contact count before/after).
8. Tick **Publicar asientos al importar** with a valid file: entries post.
9. Re-run with the same journal switched to a different one: same file imports into that journal.

## 3. Cleanup

Delete entries and contacts created by manual checks (test entries are draft or can be reversed by the accountant); no backups of `clicksale` are made.
