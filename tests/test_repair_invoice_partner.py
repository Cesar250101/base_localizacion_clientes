# -*- coding: utf-8 -*-
import json

from lxml import etree

from odoo.tests.common import tagged

from .common import RepairSalesCommon


@tagged('post_install', '-at_install', 'base_localizacion_clientes')
class TestRepairInvoicePartner(RepairSalesCommon):
    """The RMA invoicing address is hidden and always equals the client."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.invoice_child = cls.env['res.partner'].create({
            'name': 'Facturacion hijo',
            'type': 'invoice',
            'parent_id': cls.partner.id,
        })
        cls.other_partner = cls.env['res.partner'].create({'name': 'Otro cliente RMA'})

    def test_core_would_choose_the_child_contact(self):
        """Sanity check of the fixture: this is what the core onchange picks."""
        addresses = self.partner.address_get(['invoice'])
        self.assertEqual(addresses['invoice'], self.invoice_child.id)

    def test_create_without_value_takes_the_client(self):
        repair = self._create_repair()
        self.assertEqual(repair.partner_invoice_id, self.partner)

    def test_changing_the_client_updates_it(self):
        repair = self._create_repair()
        repair.partner_id = self.other_partner
        self.assertEqual(repair.partner_invoice_id, self.other_partner)

    def test_onchange_path_gives_the_client_not_the_child_contact(self):
        record = self.env['repair.order'].new({
            'company_id': self.company.id,
            'product_id': self.consumable.id,
        })
        record.partner_id = self.partner
        record.onchange_partner_id()
        self.assertEqual(record.partner_invoice_id, self.partner)
        self.assertNotEqual(record.partner_invoice_id, self.invoice_child)

    def test_explicit_value_is_respected_on_create(self):
        repair = self._create_repair(partner_invoice_id=self.invoice_child.id)
        self.assertEqual(repair.partner_invoice_id, self.invoice_child)

    def test_explicit_value_is_respected_on_write(self):
        repair = self._create_repair()
        repair.write({'partner_invoice_id': self.invoice_child.id})
        self.assertEqual(repair.partner_invoice_id, self.invoice_child)

    def test_no_client_gives_no_invoicing_address(self):
        repair = self._create_repair(partner_id=False)
        self.assertFalse(repair.partner_invoice_id)

    def test_clearing_the_client_clears_it(self):
        repair = self._create_repair()
        repair.partner_id = False
        self.assertFalse(repair.partner_invoice_id)

    def test_form_arch_hides_the_field_without_required(self):
        arch = self.env['repair.order'].get_view(view_type='form')['arch']
        node = etree.fromstring(arch).xpath("//field[@name='partner_invoice_id']")
        self.assertTrue(node, 'the field must stay in the arch to be loaded and saved')
        modifiers = json.loads(node[0].get('modifiers') or '{}')
        self.assertIs(modifiers.get('invisible'), True)
        self.assertFalse(modifiers.get('required'))

    def test_invoice_is_addressed_to_the_client(self):
        repair = self._create_invoiceable_repair()
        self.assertEqual(repair.partner_invoice_id, self.partner)
        repair._create_invoices()
        self.assertEqual(repair.invoice_id.partner_id, self.partner)
