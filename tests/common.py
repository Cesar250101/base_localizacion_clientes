# -*- coding: utf-8 -*-
"""Shared fixtures for the RMA (repair.order) tests of this module."""
from odoo.tests.common import TransactionCase


class RepairSalesCommon(TransactionCase):
    """Builds the minimum data needed to create an RMA with Ventas lines.

    The tests run on the active company of the test environment instead of
    creating a new one: a new company would need its own chart of accounts,
    price list and warehouse before an RMA could be created.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.repair_config = cls.env['repair.config'].sudo().get_company_config(cls.company)
        cls.repair_config.invoice_sales_detail = False
        cls.partner = cls.env['res.partner'].create({'name': 'Cliente RMA Ventas'})
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Tecnico RMA Ventas',
            'company_id': cls.company.id,
        })
        cls.tax_19 = cls.env['account.tax'].create({
            'name': 'IVA 19% (test RMA ventas)',
            'amount': 19.0,
            'amount_type': 'percent',
            'type_tax_use': 'sale',
            'company_id': cls.company.id,
        })
        cls.service = cls.env['product.product'].create({
            'name': 'Servicio de revision (test RMA ventas)',
            'type': 'service',
            'sale_ok': True,
            'list_price': 10000.0,
            'taxes_id': [(6, 0, cls.tax_19.ids)],
            'company_id': False,
        })
        cls.storable = cls.env['product.product'].create({
            'name': 'Repuesto almacenable (test RMA ventas)',
            'type': 'product',
            'sale_ok': True,
            'list_price': 5000.0,
            'company_id': False,
        })
        cls.consumable = cls.env['product.product'].create({
            'name': 'Equipo a reparar (test RMA ventas)',
            'type': 'consu',
            'company_id': False,
        })
        cls.repair = cls._create_repair()

    @classmethod
    def _create_repair(cls, **extra):
        vals = {
            'product_id': cls.consumable.id,
            'partner_id': cls.partner.id,
            'employee_id': cls.employee.id,
            'company_id': cls.company.id,
        }
        vals.update(extra)
        return cls.env['repair.order'].create(vals)

    @classmethod
    def _create_invoiceable_repair(cls, with_core_lines=True, **extra):
        """RMA in a state that allows invoicing, with core part and fee lines.

        The state is written through the ORM (the buttons need stock setup
        that is irrelevant here); invoices stay in draft.
        """
        vals = {'invoice_method': 'b4repair'}
        vals.update(extra)
        repair = cls._create_repair(**vals)
        if with_core_lines:
            cls.env['repair.line'].create({
                'repair_id': repair.id,
                'type': 'add',
                'product_id': cls.storable.id,
                'name': 'Repuesto (test)',
                'product_uom_qty': 2.0,
                'product_uom': cls.storable.uom_id.id,
                'price_unit': 3000.0,
                'tax_id': [(6, 0, cls.tax_19.ids)],
                'location_id': cls.env.ref('stock.stock_location_stock').id,
                'location_dest_id': cls.env.ref('stock.stock_location_customers').id,
            })
            cls.env['repair.fee'].create({
                'repair_id': repair.id,
                'product_id': cls.service.id,
                'name': 'Mano de obra (test)',
                'product_uom_qty': 1.0,
                'product_uom': cls.service.uom_id.id,
                'price_unit': 7000.0,
                'tax_id': [(6, 0, cls.tax_19.ids)],
            })
        repair.write({'state': 'confirmed'})
        return repair

    @classmethod
    def _sale_line_vals(cls, repair=None, **extra):
        vals = {
            'repair_id': (repair or cls.repair).id,
            'product_id': cls.service.id,
            'product_uom_qty': 1.0,
            'price_unit': 25000.0,
            'tax_id': [(6, 0, cls.tax_19.ids)],
        }
        vals.update(extra)
        return vals

    @classmethod
    def _add_sale_line(cls, repair=None, **extra):
        return cls.env['repair.sale.line'].create(cls._sale_line_vals(repair, **extra))
