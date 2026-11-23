# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class RepairSaleLine(models.Model):
    """Service line of the "Ventas" tab of an RMA (repair.order).

    It is a separate model on purpose: the core "Operations" lines
    (repair.fee) feed the header totals and the core invoice, and reusing
    them would change both for every existing RMA. These lines never create
    stock moves.
    """
    _name = 'repair.sale.line'
    _description = 'Linea de ventas (servicios) de la RMA'
    _order = 'repair_id, sequence, id'

    repair_id = fields.Many2one(
        'repair.order',
        string='RMA',
        required=True,
        index=True,
        ondelete='cascade',
    )
    company_id = fields.Many2one(
        'res.company',
        related='repair_id.company_id',
        store=True,
        index=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        compute='_compute_currency_id',
    )
    sequence = fields.Integer(string='Secuencia', default=10)
    product_id = fields.Many2one(
        'product.product',
        string='Servicio',
        required=True,
        check_company=True,
        domain="[('type', '=', 'service'), ('sale_ok', '=', True),"
               " '|', ('company_id', '=', company_id), ('company_id', '=', False)]",
    )
    name = fields.Text(
        string='Descripción',
        compute='_compute_name',
        store=True,
        readonly=False,
        precompute=True,
        required=True,
    )
    product_uom_qty = fields.Float(
        string='Cantidad',
        digits='Product Unit of Measure',
        default=1.0,
        required=True,
    )
    product_uom_category_id = fields.Many2one(related='product_id.uom_id.category_id')
    product_uom = fields.Many2one(
        'uom.uom',
        string='UdM',
        compute='_compute_product_uom',
        store=True,
        readonly=False,
        precompute=True,
        required=True,
        domain="[('category_id', '=', product_uom_category_id)]",
    )
    price_unit = fields.Float(
        string='Precio neto',
        digits='Product Price',
        compute='_compute_price_unit',
        store=True,
        readonly=False,
        precompute=True,
        required=True,
    )
    tax_id = fields.Many2many(
        'account.tax',
        'repair_sale_line_tax_rel',
        'repair_sale_line_id',
        'tax_id',
        string='Impuestos',
        compute='_compute_tax_id',
        store=True,
        readonly=False,
        domain="[('type_tax_use', '=', 'sale'), ('company_id', '=', company_id)]",
        check_company=True,
    )
    price_subtotal = fields.Monetary(
        string='Subtotal',
        compute='_compute_price_subtotal',
        currency_field='currency_id',
    )
    invoiced = fields.Boolean(string='Facturada', copy=False, readonly=True)

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends('repair_id.pricelist_id.currency_id', 'repair_id.company_id.currency_id')
    def _compute_currency_id(self):
        for line in self:
            line.currency_id = line.repair_id._get_sales_currency()

    @api.depends('product_id', 'repair_id.partner_id')
    def _compute_name(self):
        for line in self:
            product = line.product_id
            if not product:
                continue
            partner = line.repair_id.partner_id
            product = product.with_context(lang=partner.lang) if partner.lang else product
            name = product.display_name
            if product.description_sale:
                name += '\n' + product.description_sale
            line.name = name

    @api.depends('product_id')
    def _compute_product_uom(self):
        for line in self:
            if line.product_id:
                line.product_uom = line.product_id.uom_id

    @api.depends('product_id', 'product_uom', 'repair_id.pricelist_id')
    def _compute_price_unit(self):
        for line in self:
            product = line.product_id
            if not product:
                continue
            pricelist = line.repair_id.pricelist_id
            price = False
            if pricelist:
                price = pricelist._get_product_price(
                    product, line.product_uom_qty or 1.0, uom=line.product_uom)
            line.price_unit = product.lst_price if price is False else price

    @api.depends('product_id', 'repair_id.partner_id', 'repair_id.partner_invoice_id',
                 'repair_id.company_id')
    def _compute_tax_id(self):
        for line in self:
            repair = line.repair_id
            if not line.product_id or not repair:
                line.tax_id = False
                continue
            taxes = line.product_id.taxes_id.filtered(lambda tax: tax.company_id == repair.company_id)
            partner = repair.partner_invoice_id or repair.partner_id
            if partner:
                fpos = self.env['account.fiscal.position'].with_company(
                    repair.company_id)._get_fiscal_position(partner, delivery=repair.address_id)
                taxes = fpos.map_tax(taxes)
            line.tax_id = taxes

    @api.depends('product_uom_qty', 'price_unit', 'currency_id')
    def _compute_price_subtotal(self):
        for line in self:
            line.price_subtotal = line.currency_id.round(line.product_uom_qty * line.price_unit)

    # ------------------------------------------------------------------
    # Constraints (they also hold through RPC and import)
    # ------------------------------------------------------------------
    @api.constrains('product_id')
    def _check_product_is_service(self):
        for line in self:
            if line.product_id.type != 'service':
                raise ValidationError(_(
                    'Solo se pueden agregar servicios en la pestaña Ventas. '
                    '"%s" no es un servicio.', line.product_id.display_name))

    @api.constrains('product_uom_qty')
    def _check_quantity_positive(self):
        for line in self:
            if line.product_uom_qty <= 0:
                raise ValidationError(_('La cantidad de una línea de ventas debe ser mayor que cero.'))

    @api.constrains('price_unit')
    def _check_price_not_negative(self):
        for line in self:
            if line.price_unit < 0:
                raise ValidationError(_('El precio neto de una línea de ventas no puede ser negativo.'))
