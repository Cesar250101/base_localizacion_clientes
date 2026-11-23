# -*- coding: utf-8 -*-
import json

from lxml import etree

from odoo.exceptions import ValidationError
from odoo.tests.common import tagged

from .common import RepairSalesCommon


@tagged('post_install', '-at_install', 'base_localizacion_clientes')
class TestRepairSalesTab(RepairSalesCommon):
    """Ventas tab of the RMA: service lines, discount and own totals."""

    def _currency(self, repair=None):
        repair = repair or self.repair
        return repair.pricelist_id.currency_id or repair.company_id.currency_id

    # ------------------------------------------------------------------
    # Totals
    # ------------------------------------------------------------------
    def test_line_subtotal(self):
        line = self._add_sale_line(product_uom_qty=2.0, price_unit=10000.0)
        self.assertEqual(line.price_subtotal, 20000.0)

    def test_totals_with_discount(self):
        """25.000 net, 19 % tax, 10 % discount -> 2.500 / 4.275 / 26.775."""
        self._add_sale_line()
        self.repair.sales_discount_percent = 10.0
        self.assertEqual(self.repair.sales_amount_untaxed, 25000.0)
        self.assertEqual(self.repair.sales_discount_amount, 2500.0)
        self.assertEqual(self.repair.sales_amount_tax, 4275.0)
        self.assertEqual(self.repair.sales_amount_total, 26775.0)

    def test_totals_without_discount(self):
        self._add_sale_line(product_uom_qty=2.0, price_unit=10000.0)
        self._add_sale_line(price_unit=5000.0)
        self.assertEqual(self.repair.sales_amount_untaxed, 25000.0)
        self.assertEqual(self.repair.sales_discount_amount, 0.0)
        self.assertEqual(self.repair.sales_amount_tax, 4750.0)
        self.assertEqual(self.repair.sales_amount_total, 29750.0)

    def test_totals_with_discount_100_percent(self):
        self._add_sale_line()
        self.repair.sales_discount_percent = 100.0
        self.assertEqual(self.repair.sales_discount_amount, 25000.0)
        self.assertEqual(self.repair.sales_amount_tax, 0.0)
        self.assertEqual(self.repair.sales_amount_total, 0.0)

    def test_tax_is_rounded_per_line_on_discounted_price(self):
        """Several lines with fractions: tax is the sum of per-line taxes."""
        currency = self._currency()
        prices = [105.0, 333.0, 777.0]
        for price in prices:
            self._add_sale_line(price_unit=price)
        self.repair.sales_discount_percent = 7.5
        expected_tax = sum(
            currency.round(price * (1 - 7.5 / 100.0) * 0.19) for price in prices
        )
        untaxed = currency.round(sum(currency.round(price) for price in prices))
        discount = currency.round(untaxed * 7.5 / 100.0)
        self.assertAlmostEqual(self.repair.sales_amount_tax, expected_tax, places=2)
        self.assertAlmostEqual(self.repair.sales_amount_untaxed, untaxed, places=2)
        self.assertAlmostEqual(self.repair.sales_discount_amount, discount, places=2)
        self.assertAlmostEqual(
            self.repair.sales_amount_total,
            currency.round(untaxed - discount + expected_tax),
            places=2,
        )

    def test_line_without_tax_adds_no_tax(self):
        self._add_sale_line(tax_id=[(5, 0, 0)])
        self.assertEqual(self.repair.sales_amount_untaxed, 25000.0)
        self.assertEqual(self.repair.sales_amount_tax, 0.0)
        self.assertEqual(self.repair.sales_amount_total, 25000.0)

    def test_empty_tab_has_zero_totals(self):
        self.assertFalse(self.repair.sales_line_ids)
        self.assertEqual(self.repair.sales_amount_untaxed, 0.0)
        self.assertEqual(self.repair.sales_discount_amount, 0.0)
        self.assertEqual(self.repair.sales_amount_tax, 0.0)
        self.assertEqual(self.repair.sales_amount_total, 0.0)

    def test_sales_lines_do_not_change_header_totals(self):
        before = (
            self.repair.amount_untaxed,
            self.repair.amount_tax,
            self.repair.amount_total,
        )
        self._add_sale_line()
        self.repair.sales_discount_percent = 10.0
        after = (
            self.repair.amount_untaxed,
            self.repair.amount_tax,
            self.repair.amount_total,
        )
        self.assertEqual(before, after)
        self.assertEqual(before, (0.0, 0.0, 0.0))

    # ------------------------------------------------------------------
    # Defaults
    # ------------------------------------------------------------------
    def test_defaults_from_service(self):
        line = self.env['repair.sale.line'].create({
            'repair_id': self.repair.id,
            'product_id': self.service.id,
        })
        self.assertEqual(line.product_uom, self.service.uom_id)
        self.assertEqual(line.product_uom_qty, 1.0)
        self.assertIn(self.service.display_name, line.name)
        self.assertEqual(line.tax_id, self.tax_19)
        self.assertEqual(line.company_id, self.repair.company_id)
        self.assertFalse(line.invoiced)

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def test_rejects_storable_product(self):
        with self.assertRaises(ValidationError):
            self._add_sale_line(product_id=self.storable.id)

    def test_rejects_consumable_product(self):
        with self.assertRaises(ValidationError):
            self._add_sale_line(product_id=self.consumable.id)

    def test_rejects_changing_service_to_physical_product(self):
        line = self._add_sale_line()
        with self.assertRaises(ValidationError):
            line.product_id = self.storable

    def test_rejects_zero_quantity(self):
        with self.assertRaises(ValidationError):
            self._add_sale_line(product_uom_qty=0.0)

    def test_rejects_negative_quantity(self):
        with self.assertRaises(ValidationError):
            self._add_sale_line(product_uom_qty=-1.0)

    def test_rejects_negative_price(self):
        with self.assertRaises(ValidationError):
            self._add_sale_line(price_unit=-1.0)

    def test_accepts_zero_price(self):
        line = self._add_sale_line(price_unit=0.0)
        self.assertEqual(line.price_subtotal, 0.0)

    def test_rejects_discount_below_zero(self):
        with self.assertRaises(ValidationError):
            self.repair.sales_discount_percent = -0.01

    def test_rejects_discount_above_100(self):
        with self.assertRaises(ValidationError):
            self.repair.sales_discount_percent = 100.01

    def test_accepts_discount_limits(self):
        for percent in (0.0, 100.0):
            self.repair.sales_discount_percent = percent
            self.assertEqual(self.repair.sales_discount_percent, percent)

    # ------------------------------------------------------------------
    # View structure (manual check of quickstart section 2 is separate)
    # ------------------------------------------------------------------
    def test_sales_visibility_follows_company_policy_without_deleting_lines(self):
        line = self._add_sale_line()
        # A per-order snapshot must not expose the tab when the company disables it.
        self.repair.invoice_sales_detail = True
        self.assertFalse(self.repair.show_repair_sales)
        for enabled in (True, False):
            self.repair_config.invoice_sales_detail = enabled
            # Reopening the form starts a fresh read of these non-stored settings.
            self.repair.invalidate_recordset(['show_repair_sales'])
            self.assertEqual(self.repair.show_repair_sales, enabled)
            self.assertEqual(self.repair.sales_line_ids, line)

    def test_sales_visibility_follows_order_company_on_change(self):
        other = self.env['res.company'].create({'name': 'RMA visibility company B'})
        self.env['repair.config'].get_company_config(other).invoice_sales_detail = True
        record = self.env['repair.order'].with_company(other).new({
            'company_id': self.company.id,
        })
        self.assertFalse(record.show_repair_sales)
        record.company_id = other
        self.assertTrue(record.show_repair_sales)

    def test_form_view_has_ventas_page_before_parts(self):
        arch = self.env['repair.order'].get_view(view_type='form')['arch']
        self.assertIn('name="sales_line_ids"', arch)
        self.assertIn('name="sales_discount_percent"', arch)
        ventas = arch.index('name="sales"')
        parts = arch.index('name="parts"')
        self.assertLess(ventas, parts)
        root = etree.fromstring(arch)
        page = root.xpath("//page[@name='sales']")[0]
        self.assertEqual(json.loads(page.get('modifiers'))['invisible'],
                         [['show_repair_sales', '=', False]])
        self.assertTrue(root.xpath("//field[@name='show_repair_sales']"))
