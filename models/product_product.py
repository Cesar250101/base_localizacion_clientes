# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from datetime import timedelta, time
from odoo import fields, models, _, api
from odoo.tools.float_utils import float_round

class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.depends('lst_price', 'product_tmpl_id', 'taxes_id')
    @api.depends_context('company')
    def _compute_tax_string(self):
        for record in self:
            if record.product_tmpl_id:
                record.tax_string = record.product_tmpl_id._construct_tax_string(record.lst_price)
            else:
                record.tax_string = ' '

    sales_count_store = fields.Float(compute='_compute_sales_count_store', string='Sold', digits='Product Unit of Measure',store=True)
    # qty_available ya no se redefine con store=True: el compute del core solo depende
    # de los movimientos (no de los quants), por lo que una columna almacenada quedaba
    # desfasada del stock real ("A mano" = 0 con recepciones validadas).
    gestioo_id = fields.Char(string='GestiOO ID', help='ID del producto en GestiOO')
            
    @api.depends('sales_count')
    def _compute_sales_count_store(self):
        r = {}
        self.sales_count_store = 0
        if not self.user_has_groups('sales_team.group_sale_salesman'):
            return r
        date_from = fields.Datetime.to_string(fields.datetime.combine(fields.datetime.now() - timedelta(days=365),
                                                                      time.min))

        done_states = self.env['sale.report']._get_done_states()

        domain = [
            ('state', 'in', done_states),
            ('product_id', 'in', self.ids),
            ('date', '>=', date_from),
        ]
        for group in self.env['sale.report']._read_group(domain, ['product_id', 'product_uom_qty'], ['product_id']):
            r[group['product_id'][0]] = group['product_uom_qty']
        for product in self:
            if not product.id:
                product.sales_count_store = 0.0
                continue
            product.sales_count_store = float_round(r.get(product.id, 0), precision_rounding=product.uom_id.rounding)
        return r
