# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests.common import tagged

from .common import RepairSalesCommon


@tagged('post_install', '-at_install', 'base_localizacion_clientes')
class TestRepairSalesInvoice(RepairSalesCommon):
    """Invoice option: list the Ventas lines instead of parts and operations."""

    def _line_signature(self, invoice):
        return sorted(
            (line.product_id.id, line.quantity, line.price_unit,
             tuple(sorted(line.tax_ids.ids)), line.discount, line.name)
            for line in invoice.invoice_line_ids
        )

    def _flagged_repair(self, lines=((1.0, 25000.0),), discount=10.0, **extra):
        self.repair_config.invoice_sales_detail = True
        repair = self._create_invoiceable_repair(**extra)
        for qty, price in lines:
            self._add_sale_line(repair, product_uom_qty=qty, price_unit=price)
        repair.sales_discount_percent = discount
        return repair

    # ------------------------------------------------------------------
    # Option off: identical to the core
    # ------------------------------------------------------------------
    def test_option_off_matches_core_invoice(self):
        control = self._create_invoiceable_repair()
        with_ventas = self._create_invoiceable_repair()
        self._add_sale_line(with_ventas)
        with_ventas.sales_discount_percent = 10.0
        self.assertFalse(with_ventas.invoice_sales_detail)

        control._create_invoices()
        with_ventas._create_invoices()

        self.assertEqual(len(control.invoice_id.invoice_line_ids), 2)
        self.assertEqual(
            self._line_signature(with_ventas.invoice_id),
            self._line_signature(control.invoice_id),
        )
        for field in ('amount_untaxed', 'amount_tax', 'amount_total'):
            self.assertEqual(with_ventas.invoice_id[field], control.invoice_id[field])
        self.assertFalse(with_ventas.sales_line_ids.invoiced)
        self.assertTrue(with_ventas.operations.invoiced)
        self.assertTrue(with_ventas.fees_lines.invoiced)

    # ------------------------------------------------------------------
    # Option on
    # ------------------------------------------------------------------
    def test_option_on_invoices_only_ventas_lines(self):
        repair = self._flagged_repair()
        repair._create_invoices()
        invoice = repair.invoice_id

        self.assertEqual(invoice.state, 'draft')
        self.assertEqual(len(invoice.invoice_line_ids), 1)
        line = invoice.invoice_line_ids
        self.assertEqual(line.product_id, self.service)
        self.assertEqual(line.quantity, 1.0)
        self.assertEqual(line.price_unit, 25000.0)
        self.assertEqual(line.tax_ids, self.tax_19)
        self.assertEqual(line.discount, 10.0)
        # Ventas block: 25.000 net, 2.500 discount, 4.275 tax, 26.775 total.
        self.assertEqual(invoice.amount_untaxed,
                         repair.sales_amount_untaxed - repair.sales_discount_amount)
        self.assertEqual(invoice.amount_tax, repair.sales_amount_tax)
        self.assertEqual(invoice.amount_total, repair.sales_amount_total)
        self.assertEqual(invoice.amount_total, 26775.0)

    def test_option_on_matches_block_with_several_lines(self):
        prices = [(1.0, 1050.0), (2.0, 3330.0), (1.0, 7770.0)]
        repair = self._flagged_repair(lines=prices, discount=10.0)
        repair._create_invoices()
        invoice = repair.invoice_id
        self.assertEqual(len(invoice.invoice_line_ids), 3)
        self.assertAlmostEqual(
            invoice.amount_untaxed,
            repair.sales_amount_untaxed - repair.sales_discount_amount, places=2)
        self.assertAlmostEqual(invoice.amount_tax, repair.sales_amount_tax, places=2)
        self.assertAlmostEqual(invoice.amount_total, repair.sales_amount_total, places=2)

    def test_option_on_marks_ventas_lines_and_not_core_lines(self):
        repair = self._flagged_repair()
        repair._create_invoices()
        self.assertTrue(repair.sales_line_ids.invoiced)
        self.assertFalse(repair.operations.invoiced)
        self.assertFalse(repair.fees_lines.invoiced)
        self.assertTrue(repair.invoiced)

    def test_option_on_creates_no_stock_move(self):
        repair = self._flagged_repair()
        moves_before = self.env['stock.move'].search_count([('repair_id', '=', repair.id)])
        repair._create_invoices()
        moves_after = self.env['stock.move'].search_count([('repair_id', '=', repair.id)])
        self.assertEqual(moves_before, moves_after)

    def test_invoice_stays_in_draft_without_fiscal_document(self):
        repair = self._flagged_repair()
        repair._create_invoices()
        self.assertEqual(repair.invoice_id.state, 'draft')
        self.assertFalse(repair.invoice_id.posted_before)

    def test_empty_ventas_with_option_on_raises_and_creates_nothing(self):
        self.repair_config.invoice_sales_detail = True
        repair = self._create_invoiceable_repair()
        with self.assertRaises(UserError):
            repair._create_invoices()
        self.assertFalse(repair.invoice_id)
        self.assertFalse(repair.invoiced)
        self.assertFalse(repair.operations.invoiced)

    def test_empty_flagged_repair_blocks_the_whole_batch(self):
        """Pre-check runs before super(): no invoice for any RMA of the batch."""
        self.repair_config.invoice_sales_detail = True
        empty_flagged = self._create_invoiceable_repair()
        normal = self._create_invoiceable_repair()
        with self.assertRaises(UserError):
            (empty_flagged | normal)._create_invoices()
        self.assertFalse(normal.invoice_id)
        self.assertFalse(empty_flagged.invoice_id)

    def test_empty_flagged_repair_not_eligible_does_not_block(self):
        """A flagged RMA that the core would skip (draft) is not checked."""
        self.repair_config.invoice_sales_detail = True
        draft_flagged = self._create_invoiceable_repair()
        draft_flagged.write({'state': 'draft'})
        normal = self._create_invoiceable_repair()
        self._add_sale_line(normal)
        (draft_flagged | normal)._create_invoices()
        self.assertTrue(normal.invoice_id)
        self.assertFalse(draft_flagged.invoice_id)

    def test_grouped_invoice_applies_company_policy_to_every_repair(self):
        flagged = self._flagged_repair()
        normal = self._create_invoiceable_repair()
        self._add_sale_line(normal)
        (flagged | normal)._create_invoices(group=True)
        invoice = flagged.invoice_id
        self.assertEqual(invoice, normal.invoice_id)
        products = invoice.invoice_line_ids.mapped('product_id')
        self.assertEqual(len(invoice.invoice_line_ids), 2)
        self.assertNotIn(self.storable, products)
        self.assertTrue(flagged.sales_line_ids.invoiced)
        self.assertFalse(flagged.operations.invoiced)
        self.assertFalse(normal.operations.invoiced)
        self.assertTrue(normal.sales_line_ids.invoiced)
        self.assertTrue(normal.invoice_sales_detail)

    # ------------------------------------------------------------------
    # Option guard
    # ------------------------------------------------------------------
    def test_option_default_is_off(self):
        self.assertFalse(self.repair_config.invoice_sales_detail)

    def test_company_option_applies_to_preexisting_uninvoiced_repair(self):
        repair = self._create_invoiceable_repair()
        self.assertFalse(repair.invoice_sales_detail)
        self._add_sale_line(repair)
        self.repair_config.invoice_sales_detail = True
        repair._create_invoices()
        self.assertTrue(repair.invoice_sales_detail)
        self.assertEqual(repair.invoice_id.invoice_line_ids.product_id, self.service)

    def test_order_flag_cannot_override_company_policy(self):
        repair = self._create_invoiceable_repair(invoice_sales_detail=True)
        self._add_sale_line(repair)
        repair._create_invoices()
        self.assertFalse(repair.invoice_sales_detail)
        self.assertEqual(len(repair.invoice_id.invoice_line_ids), 2)
        self.assertTrue(repair.operations.invoiced)

    def test_company_change_preserves_existing_invoice_and_snapshot(self):
        repair = self._flagged_repair()
        repair._create_invoices()
        signature = self._line_signature(repair.invoice_id)
        self.repair_config.invoice_sales_detail = False
        repair._create_invoices()
        self.assertTrue(repair.invoice_sales_detail)
        self.assertEqual(self._line_signature(repair.invoice_id), signature)

    def test_settings_persist_separately_per_company(self):
        other = self.env['res.company'].create({'name': 'RMA policy company B'})
        settings_a = self.env['res.config.settings'].create({
            'company_id': self.company.id,
            'invoice_sales_detail': True,
        })
        settings_b = self.env['res.config.settings'].create({
            'company_id': other.id,
            'invoice_sales_detail': False,
        })
        self.assertNotEqual(settings_a.repair_config_id, settings_b.repair_config_id)
        self.assertTrue(self.repair_config.invoice_sales_detail)
        self.assertFalse(settings_b.repair_config_id.invoice_sales_detail)
        settings_b.invoice_sales_detail = True
        settings_a.invoice_sales_detail = False
        self.assertFalse(self.repair_config.invoice_sales_detail)
        self.assertTrue(settings_b.repair_config_id.invoice_sales_detail)

    def test_batch_policy_uses_each_repair_company_not_active_company(self):
        other = self.env['res.company'].create({'name': 'RMA policy company B'})
        other_config = self.env['repair.config'].get_company_config(other)
        self.repair_config.invoice_sales_detail = True
        other_config.invoice_sales_detail = False
        # Unsaved orders isolate policy selection from company B's accounting setup.
        Repair = self.env['repair.order']
        repairs = (Repair.new({'company_id': self.company.id})
                   | Repair.new({'company_id': other.id}))
        selected = repairs.with_company(other)._get_sales_detail_repairs()
        self.assertEqual(selected.company_id, self.company)
        self.repair_config.invoice_sales_detail = False
        other_config.invoice_sales_detail = True
        self.assertEqual(repairs._get_sales_detail_repairs().company_id, other)

    def test_option_cannot_change_after_invoice(self):
        repair = self._flagged_repair()
        repair._create_invoices()
        self.assertTrue(repair.invoice_id)
        with self.assertRaises(UserError):
            repair.invoice_sales_detail = False

    def test_writing_same_value_after_invoice_is_allowed(self):
        repair = self._flagged_repair()
        repair._create_invoices()
        repair.write({'invoice_sales_detail': True})
        self.assertTrue(repair.invoice_sales_detail)

    # ------------------------------------------------------------------
    # View structure
    # ------------------------------------------------------------------
    def test_invoice_option_is_in_settings_not_order_form(self):
        arch = self.env['repair.order'].get_view(view_type='form')['arch']
        self.assertNotIn('name="invoice_sales_detail"', arch)
        view = self.env.ref(
            'base_localizacion_clientes.res_config_settings_view_form_repair_configuration')
        settings_arch = self.env['res.config.settings'].get_view(
            view_id=view.id, view_type='form')['arch']
        self.assertIn('name="invoice_sales_detail"', settings_arch)
