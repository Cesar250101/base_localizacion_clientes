@# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this module is

`base_localizacion_clientes` is a cross-cutting localization/customization layer for Method's Chilean Odoo 16 clients. It does not introduce one feature — it patches many core and third-party modules (`base`, `stock`, `product`, `point_of_sale`, `crm`, `account`, `project`, `hr_timesheet`, `sale`, `purchase`, `repair`) listed in `__manifest__.py`. Because of this, a change here can ripple across sales, invoicing, POS, CRM and purchasing simultaneously — check all of `models/`, not just the file that looks relevant.

See [README.md](README.md) for the full functional feature list (already accurate, don't duplicate it here).

## Commands

Run from the server root (`c:\Program Files\Odoo 16\server`), not from this module directory.

```bash
# Update this module only (run after any model/view/data change)
python odoo-bin -c odoo.conf -u base_localizacion_clientes -d <database> --stop-after-init

# Full install (e.g. on a fresh DB) — demo/demo.xml is present but currently empty/commented out
python odoo-bin -c odoo.conf -i base_localizacion_clientes -d <database> --stop-after-init
```

Tests live in `tests/` (`TransactionCase`). Run them against a **clone** of a database, never against a real one:

```bash
python odoo-bin -c odoo.conf -d <clone> -u base_localizacion_clientes --stop-after-init --test-tags /base_localizacion_clientes
```

The purchase-lines Excel import wizard (`wizard/import_purchase_lines_wizard.py`) requires `openpyxl`; it raises a `UserError` at runtime if the library is missing rather than failing on import.

## Architecture

### Plan/Topes (subscription limits) — logic is duplicated in 3 places

`base_localiazcion_clientes.planes_topes` (note: misspelled model name, matches what's actually defined in [models/res_company.py](models/res_company.py) — don't "fix" it without a data migration) defines named plans with `max_dtes` and `max_ventas`. Seed data lives in [data/planes_topes.xml](data/planes_topes.xml): `Inicia`, `Emprende`, `Empresa`, `Empresa PRO`. A company is linked via `res.company.planes_topes_id`.

Enforcement only applies to the `Inicia` and `Emprende` plans (checked by plan **name**, not a flag) and is independently reimplemented in three places, each recomputing month-to-date totals from scratch:
- [models/sale_order.py](models/sale_order.py) `create()` — blocks new sale orders past `max_ventas`.
- [models/account_move.py](models/account_move.py) `create()` — blocks posted invoices past `max_ventas` (Inicia) or `max_dtes` (Inicia/Emprende).
- [models/pos_config.py](models/pos_config.py) `open_ui()` — blocks opening a POS session past the same limits.

When changing limit behavior, update all three. Note `pos_config.py`'s error messages reference `planes_topes_id.max_monto` / `max_dts`, which are not real fields on the model (only `max_ventas`/`max_dtes` exist) — that branch will raise `AttributeError` instead of the intended `UserError` if it's ever hit.

### Multi-company segmentation beyond Odoo's standard company rules

Many models get an explicit `company_id` added on top of (or instead of) Odoo's built-in company security rules: `product.template`, `product.category`, `pos.category`, `res.partner`. The recurring domain pattern is `[('company_id', 'in', [False, current_company.id])]` (e.g. `product_template.py` `_get_company_domain()`), i.e. "global or belongs to my company."

POS categories carry this further into the frontend: [models/pos_session.py](models/pos_session.py) exposes `company_id` to the loaded POS data, and the legacy POS JS module [static/src/js/pos_category_filter.js](static/src/js/pos_category_filter.js) (old `odoo.define`/`Registries` system, not OWL) filters `pos.category` records client-side by the session's company before they're loaded into the POS UI.

### Partner with several companies (`partner_company_ids`, BASELOCCLI-009)

`res.partner.company_id` stays a Many2one (the **main** company; its type, column and default must not change: `res.partner.bank.company_id` is `related='partner_id.company_id'`, `check_company` and core `write` assume a single company). All the contact's companies live in `partner_company_ids` (Many2many, table `res_partner_company_rel`). Empty list = global contact. A literal One2many is not possible (it needs a Many2one inverse on `res.company`).

- Invariant: if `company_id` is set it is in `partner_company_ids`, kept by `res.partner.create`/`write` ([models/res_partner.py](models/res_partner.py)). Changing `company_id` adds the new one and keeps the old; clearing `company_id` (without touching the list) clears the list (global again); removing the main company from a list that keeps others moves `company_id` to the lowest-id company left; emptying the list re-adds `company_id`. The list is not propagated to child contacts.
- Domains (`contacts.action_contacts`, `account.res_partner_action_customer`, filter `company_contacts`, `res.company._sync_contacts_action_domain`, MatchPoint `_matchpoint_find_partner`, `product.supplierinfo.partner_id`, merge wizard duplicates) use `('partner_company_ids', 'in', [company])` and `('partner_company_ids', '=', False)` for global. New code that means "contacts of the company" must do the same, not `company_id`.
- [security/res_partner_rule.xml](security/res_partner_rule.xml) redefines core `base.res_partner_rule` through a `<function>` (`res.partner._update_partner_company_rule`, run on every `-u`; a `<record>` would be ignored because the core record is `noupdate` in `ir_model_data`) so a contact is also visible in each company of the list; `partner_share=False` and `company_id` empty keep their old behaviour.
- Merge wizard unions the companies of the merged contacts into the destination.
- `account.payment.partner_id` and `account.move.partner_id` (BASELOCCLI-010; [models/account_payment.py](models/account_payment.py), [models/account_move.py](models/account_move.py)) validate against `partner_company_ids`: both override `_check_company` so the document's company only has to be in the contact's list (or the contact be global), through ONE predicate, `res.partner._is_valid_for_company(company)` (+ `_documents_with_foreign_partner`, [models/res_partner.py](models/res_partner.py)). Only `partner_id` is relaxed: every other `check_company` field goes to `super()`, and a contact that fails the predicate is NOT rejected: `res.partner._link_document_companies` adds the document's company to its `partner_company_ids` (sudo write; `company_id` stays), so the core error "Empresas incompatibles con los registros" no longer appears for `partner_id`. Side effect: validating a payment/move writes on `res.partner`, i.e. any user can share a contact with their company by using it there. Both are needed: paying a customer invoice of company B for a contact whose main company is A (B only in the list) fails first on the draft payment and then, once that is relaxed, on the payment's journal entry (`account.move`), both with "Empresas incompatibles con los registros" from the core `partner.company_id <= document.company_id` check. `account.move.line.partner_id`, `account.partial.reconcile` and `account.payment.register` have no such check. If you add another model whose `partner_id` has `check_company=True` and you want contacts of the list to work, reuse the predicate instead of copying it.
- Deliberately still on `company_id` (main company): the GestiOO webhook partner lookup ([controllers/controllers.py](controllers/controllers.py)) and the `account.move.partner_id` picker domain ([views/account_move.xml](views/account_move.xml)). The move model now accepts a contact of the list, but the form still only offers contacts whose main company is the active one, so such a contact cannot be picked on a new invoice from the UI (it is valid for existing documents, imports and payments); aligning the domain is a view change (needs `-u`) left as a follow-up. `sale.order`, `purchase.order` and `product.supplierinfo` do not validate the partner's main company on save. The webhook lookup was left on `company_id` on purpose (BASELOCCLI-010 did not touch it): it was kept there because the invoice that comes out of its order used to reject a contact whose main company was another one; with the relaxed `account.move` that reason no longer holds, so widening the lookup to `partner_company_ids` is now possible but is a separate change.
- Install/uninstall: `post_init_hook` (`-i`; migrations only run on `-u`) and migration 0.8 share `hooks.populate_partner_companies`. `uninstall_hook` puts back the core `base.res_partner_rule` domain (otherwise every non-superuser `res.partner` search fails with `Invalid field ... partner_company_ids`) and clears the `partner_company_ids` domain / `company_contacts` default from the two core actions.
- Known behaviours: (a) changing the main company keeps the previous one in the list, so e.g. a portal user created for B while working in company 1 stays visible in both until its tag is removed; (b) a contact with a list `[A, B]` but no main company is still visible in every company through the rule (`company_id` empty), and is only hidden in the actions; (c) the list is not propagated to child contacts.
- Migration [migrations/0.8/post-migrate.py](migrations/0.8/post-migrate.py) copies each `company_id` into the list (idempotent).

### `allowed_company_ids` context convention

Several places read `self.env.context.get('allowed_company_ids')[0]` instead of `self.env.company` to determine "the active company," notably [models/crm_lead.py](models/crm_lead.py) (forces new/updated leads onto the first CRM stage configured for that company), [models/account_payment.py](models/account_payment.py) `_compute_available_journal_ids`, and [models/res_config_settings.py](models/res_config_settings.py) `set_values`. This assumes a single selected company in context and will raise/behave oddly if `allowed_company_ids` is empty — follow this same convention if extending company-scoped logic here rather than mixing in `self.env.company`.

### Botón «Desactivar/Activar» en el listado de compañías (SQL + widget OWL)

El listado `base.view_company_tree` (heredado en [views/res_company.xml](views/res_company.xml)) tiene por fila el widget de campo OWL `company_deactivate_button` (sobre `id`; `<widget>` no está permitido en `<tree>` por el RNG de Odoo 16; [static/src/js/company_deactivate_widget.js](static/src/js/company_deactivate_widget.js), bundle `web.assets_backend`), solo para `base.group_system`. Dice «Desactivar» si `active` y «Activar» si no (por eso el listado carga `active` invisible) y llama, sin confirmación ni mensaje, a `res.company.action_desactivar_compania_sql` / `action_activar_compania_sql`, que ejecutan `UPDATE res_company SET active = FALSE|TRUE WHERE id = %s` con el cursor de la BD conectada. Una vista de búsqueda nueva (el core no trae ninguna para `res.company`) agrega los filtros «Activas» y «Desactivadas»; sin filtro solo salen las activas. Es SQL a propósito: se salta `_check_active` del core (no deja archivar la compañía por defecto de usuarios activos), así que `_set_active_sql` revalida `base.group_system`, rechaza desactivar la compañía activa de la sesión, invalida cachés (`registry.clear_caches()`, plural) y no actualiza `write_date`/`write_uid` (queda un `warning` en el log). No reemplazar por `write({'active': False})` sin aceptar que vuelve a aplicar esa restricción.

### GestiOO integration (external workshop-management system)

[controllers/controllers.py](controllers/controllers.py) exposes a public, token-authenticated webhook at `/base_localizacion_clientes/gestioo`. Auth is a per-company token (`res.company.token_gestioo`, toggled by `integrar_gestioo`, configured via [models/res_config_settings.py](models/res_config_settings.py)); the webhook URL itself is computed on `res.company` (`url_webhook_gestioo`).

The handler ingests a GestiOO "orden" JSON payload and upserts, in order: `res.partner` (matched by `gestioo_id`, falling back to `vat`, else created), `res.users` (matched by `gestioo_id`, falling back to name match, else created with `base.group_user`), `sale.order` (deduped by `gestioo_id`), and `sale.order.line` per product (matched by `gestioo_id` → `default_code` → `name`, else created with a hardcoded 19% sale tax lookup). All cross-model linkage to GestiOO records goes through a `gestioo_id` char field added to `res.partner`, `res.users`, `product.product`, and `sale.order`.

### Purchase order Excel line import

[wizard/import_purchase_lines_wizard.py](wizard/import_purchase_lines_wizard.py) is a `TransientModel` wizard opened from `purchase.order` via `action_open_import_lines_wizard()` ([models/purchase_order.py](models/purchase_order.py)). It reads an uploaded `.xlsx` (columns: SKU, Cantidad, Precio starting row 2), resolves products by `default_code`, and creates `purchase.order.line` records — collecting all row errors before raising a single `UserError` rather than failing on the first bad row. The downloadable template is served as a static file at `/base_localizacion_clientes/static/archivos/ImportPOL.xlsx`, separate from the `archivos/`-prefixed working copy used elsewhere.

### Custom account grouping

`account.group.custom` ([models/account_group.py](models/account_group.py)) is a parallel, hierarchical (`_parent_store`) chart-of-accounts grouping with a recursive computed `display_name` (`Parent / Child`) and an M2M to `account.account`. This is independent from Odoo's built-in `account.group` model — don't conflate the two when navigating account-grouping code.

### Sale order report override

[report/report_saleorder_document.xml](report/report_saleorder_document.xml) inherits `sale.report_saleorder_document` to restructure the customer address block into a table, add two always-visible product columns (SKU = `default_code`, Producto = `line.name`), and relabel "Untaxed Amount" to "Monto Neto." See the README's table for the full behavior list — treat that XML as the single source of truth for layout details, not the README.

The base `sale.report_saleorder_document` view itself is **not identical across databases** — in `clicksale` it was hand-edited (outside any module) to add an extra `th_producto`/`td_product_id` column (`line.product_id.name`) ahead of the description column; other databases (`emsin`, `taller4`, `PosSuiteDemo`, `asvetec`) use the vanilla core structure. The inert `report_saleorder_document_inherit_localizacion_std` template below is a leftover attempt at handling this kind of per-database divergence — its comment references a `_desactivar_report_std_sin_anclas()` function that was never implemented, so it's permanently `active="False"` everywhere; don't rely on it as precedent.

The **working** pattern for this divergence is `report_saleorder_document_inherit_localizacion_legacy_producto` (also `active="False"` in XML) plus [models/ir_ui_view.py](models/ir_ui_view.py) `_register_hook()`, which runs on every registry load, inspects `sale.report_saleorder_document`'s raw `arch_db` for the `th_producto`/`td_product_id` node names, and flips that template's `active` flag accordingly. If you add another xpath that only applies to a subset of databases, follow this hook-based detection pattern rather than a hardcoded always-on xpath — an unconditional xpath against a node that doesn't exist in the base view breaks that entire view (and therefore all sale order/quotation printing) on every database missing the node.

### Partner merge override

[wizard/base_partner_merge.py](wizard/base_partner_merge.py) inherits the core `base.partner.merge.automatic.wizard` to scope duplicate detection to the active company (`self.env.company.id`, partners whose `partner_company_ids` contain it or are empty) and to union the companies of the merged contacts into the destination and to let admins bypass the core 3-contact merge safety check.

### RMA "Ventas" tab (services) and invoice option

[models/repair_sale_line.py](models/repair_sale_line.py) defines `repair.sale.line`: service lines of an RMA (`product_id` must be `type = service`, enforced by a constraint so RPC/import also obey; quantity > 0, net price >= 0; name, UoM, price and taxes are stored computes with `precompute`, editable). It is a separate model on purpose: the core `fees_lines` feed the header totals and the core invoice. These lines never create stock moves. [models/repair_order.py](models/repair_order.py) adds `sales_line_ids`, `sales_discount_percent` (0-100) and four NON-stored totals (`sales_amount_untaxed/discount_amount/amount_tax/amount_total`): tax is `compute_all` per line on the price after the percentage discount; the header `amount_*` still sum only parts and operations. The "Ventas" page sits before `parts` in [views/repair_order.xml](views/repair_order.xml).

`repair.config.invoice_sales_detail` is a company-wide option (default False), edited through the related field on `res.config.settings` in **Reparaciones > Configuración > Configuración de reparaciones**. Enable it once per company: pending RMAs, including existing ones, invoice the Ventas lines (with `discount` = the percentage on each line) instead of parts and operations. It is no longer a checkbox on the RMA form. The entire Ventas page is hidden when the company option is False and shown when True, through the non-stored show_repair_sales flag; changing the order company recomputes it. Reopen the form after changing configuration. Hiding the page does not delete service lines and does not use the historical invoice snapshot. `_get_sales_detail_repairs()` reads the configurations in one batch using each order's `company_id`, never the active session company. The old stored `repair.order.invoice_sales_detail` remains only as a readonly historical snapshot, is not copied on duplication, and cannot override the company setting. No existing invoices or historical snapshots are rewritten when the setting changes.

`_create_invoices` pre-checks that every eligible RMA whose company enables the option has Ventas lines (one `UserError` before any invoice or snapshot update), records the company's policy on those uninvoiced orders, calls `super()`, then replaces the core lines of each selected RMA in its DRAFT invoice and resets the `invoiced` flag the core put on operations/fees. Grouped invoices (`group=True`) replace only lines linked to the selected RMA's operations/fees; all uninvoiced RMAs of the same company follow the same policy. The historical snapshot cannot change once `invoice_id` is set (`write` guard). Upgrade to 0.11 with `-u base_localizacion_clientes` to add the configuration column and reload the views; enable the setting in the intended company. Tests: `tests/test_repair_sales_tab.py`, `tests/test_repair_sales_invoice.py` (helpers in `tests/common.py`), including persistence per company, existing uninvoiced orders, grouped invoices and preservation of invoices already created.

### RMA invoicing address = client

`repair.order.partner_invoice_id` ("Dirección de facturación") is hidden in the form (`invisible=1` and the core `required` attrs dropped, but kept in the arch so it is loaded and saved) and always equals `partner_id`: [models/repair_order.py](models/repair_order.py) redefines it as a stored, `readonly=False`, `precompute` compute on `partner_id`, and the `onchange_partner_id` override sets it to the client after `super()` (the core would pick `address_get(['invoice'])`, possibly a child contact). An explicit value on create/write (RPC, import) is respected. The column already existed, so `-u` does not recompute existing RMAs (checked on a DB copy: unchanged). Extra requested outside spec 003. Tests: `tests/test_repair_invoice_partner.py`.
### RMA quotation/order printing follows the company policy

`report/repair_order_report.xml` (inheriting `repair.report_repairorder`, used by **Presupuesto / Pedido** and the Print Quotation button) reads `o.show_repair_sales`, the current company's invoice_sales_detail policy. When True, only sales_line_ids are printed (description, quantity, UoM, unit price and pre-discount subtotal); parts and operations are omitted. The totals show the sales subtotal and percentage discount when applicable, net after discount, sales taxes and sales total in sales_currency_id. When False, the existing parts/operations and core amount_* totals remain unchanged. Empty Ventas never falls back to parts. The shared **RMA sin Valores** wrapper follows the same line selection while still hiding all prices, discount amounts and totals. No order/invoice values are changed by rendering. Tests: tests/test_repair_sales_report.py renders the actual report actions, including another active company, both policies, discount/zero discount and no-values output.

### Checkout address autocomplete (Google Places API New)

[controllers/address_autocomplete.py](controllers/address_autocomplete.py) replaces the two Google calls of the core `website_sale_autocomplete` (legacy Places API, not enablable on new Google projects) and maps Chilean regions to the `res.country.state` codes 01-16. No dependency is declared: the override only applies where `website_sale_autocomplete` is installed. Suggestions are limited to the website company's country. The Google project of the website key needs **Places API (New)** enabled, and the key must not be restricted by HTTP referrer (the call is made by the server). Tests: `tests/test_address_autocomplete.py` (Google is mocked).

On websites of a Chilean company the checkout form preselects Chile and the Metropolitana region when the address has none ([controllers/checkout_defaults.py](controllers/checkout_defaults.py), [views/website_sale_address.xml](views/website_sale_address.xml)). Saved values are never replaced. Tests: `tests/test_checkout_address_defaults.py`.

On those same websites the address form is compact: no company name, VAT or second street line, the zip code is never mandatory, and spacing is tightened ([static/src/scss/checkout_address.scss](static/src/scss/checkout_address.scss)). Without the VAT field a new web customer cannot enter a RUT at checkout.
