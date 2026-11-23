# -*- coding: utf-8 -*-
from lxml import html

from odoo.tests.common import tagged

from .common import RepairSalesCommon


@tagged('post_install', '-at_install', 'base_localizacion_clientes')
class TestRepairSalesReport(RepairSalesCommon):
    """Render the real quotation action with both company policies."""

    def setUp(self):
        super().setUp()
        self.order = self._create_invoiceable_repair()
        self.order.operations.name = 'REPUESTO DE PRUEBA'
        self.order.fees_lines.name = 'OPERACION DE PRUEBA'
        self.sale_line = self._add_sale_line(
            self.order, name='SERVICIO VENTAS DE PRUEBA', product_uom_qty=2.0)
        self.order.sales_discount_percent = 10.0

    def _render(self, enabled, report='repair.action_report_repair_order', company=None):
        self.repair_config.invoice_sales_detail = enabled
        self.order.invalidate_recordset(['show_repair_sales'])
        renderer = self.env['ir.actions.report']
        if company:
            renderer = renderer.with_company(company)
        content, _ = renderer._render_qweb_html(report, self.order.ids)
        return html.fromstring(content)

    def _table(self, root, css_class):
        return root.xpath(
            "//table[contains(concat(' ', normalize-space(@class), ' '), ' %s ')]"
            % css_class)[0]

    def _money(self, amount):
        converter = self.env['ir.qweb.field.monetary'].with_context(
            lang=self.order.partner_id.lang or self.env.lang)
        markup = converter.value_to_html(amount, {
            'display_currency': self.order.sales_currency_id,
        })
        return ' '.join(html.fragment_fromstring(
            str(markup), create_parent='div').text_content().split())

    def _assert_total(self, root, label, amount):
        for row in self._table(root, 'totals').xpath('./tbody/tr'):
            cells = row.xpath('./td')
            title = ' '.join(cells[0].text_content().split())
            if title == label or (label == 'Descuento' and title.startswith(label)):
                self.assertEqual(' '.join(cells[1].text_content().split()),
                                 self._money(amount))
                return
        self.fail('Missing report total: %s' % label)

    def test_disabled_prints_parts_and_operations_with_core_totals(self):
        self.order.invoice_sales_detail = True  # Old snapshot is not the policy.
        root = self._render(False)
        detail = self._table(root, 'lines-table').text_content()
        self.assertIn('REPUESTO DE PRUEBA', detail)
        self.assertIn('OPERACION DE PRUEBA', detail)
        self.assertNotIn('SERVICIO VENTAS DE PRUEBA', detail)
        self._assert_total(root, 'Total Sin Impuestos', 13000.0)
        self._assert_total(root, 'Impuestos', 2470.0)
        self._assert_total(root, 'Total', 15470.0)

    def test_enabled_prints_only_sales_with_discount_and_sales_totals(self):
        self.assertFalse(self.order.invoice_sales_detail)
        root = self._render(True)
        detail = self._table(root, 'lines-table').text_content()
        self.assertIn('SERVICIO VENTAS DE PRUEBA', detail)
        self.assertNotIn('REPUESTO DE PRUEBA', detail)
        self.assertNotIn('OPERACION DE PRUEBA', detail)
        self._assert_total(root, 'Subtotal ventas', 50000.0)
        self._assert_total(root, 'Descuento', -5000.0)
        self._assert_total(root, 'Total Sin Impuestos', 45000.0)
        self._assert_total(root, 'Impuestos', 8550.0)
        self._assert_total(root, 'Total', 53550.0)

    def test_enabled_with_zero_discount_uses_sales_amounts(self):
        self.order.sales_discount_percent = 0.0
        root = self._render(True)
        self._assert_total(root, 'Total Sin Impuestos', 50000.0)
        self._assert_total(root, 'Impuestos', 9500.0)
        self._assert_total(root, 'Total', 59500.0)
        self.assertNotIn('Descuento', self._table(root, 'totals').text_content())

    def test_enabled_empty_sales_does_not_fall_back_to_other_tabs(self):
        self.sale_line.unlink()
        root = self._render(True)
        detail = self._table(root, 'lines-table').text_content()
        self.assertNotIn('REPUESTO DE PRUEBA', detail)
        self.assertNotIn('OPERACION DE PRUEBA', detail)
        self._assert_total(root, 'Total', 0.0)

    def test_report_uses_order_company_even_with_another_active_company(self):
        other = self.env['res.company'].create({'name': 'RMA report company B'})
        root = self._render(True, company=other)
        detail = self._table(root, 'lines-table').text_content()
        self.assertIn('SERVICIO VENTAS DE PRUEBA', detail)
        self.assertNotIn('REPUESTO DE PRUEBA', detail)

    def test_no_values_report_uses_sales_without_disclosing_amounts(self):
        root = self._render(
            True, 'base_localizacion_clientes.action_report_repair_order_sin_valores')
        table = self._table(root, 'lines-table')
        self.assertIn('SERVICIO VENTAS DE PRUEBA', table.text_content())
        self.assertNotIn('REPUESTO DE PRUEBA', table.text_content())
        self.assertEqual(len(table.xpath('./thead/tr/th')), 3)
        rows = table.xpath('./tbody/tr[not(contains(@class, "section"))]')
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(rows[0].xpath('./td')), 3)
        self.assertFalse(root.xpath("//table[@class='totals']"))
