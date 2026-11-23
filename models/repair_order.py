# -*- coding: utf-8 -*-

from lxml import etree, html

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


def _as_bullet_list(value):
    """Convierte el HTML de quotation_notes a una lista con vinetas.

    El editor de Odoo genera un <p> por linea al escribir texto plano,
    cada uno con su propio margen; eso infla el interlineado del bloque
    de notas en el reporte de la RMA y hace que se corte a una segunda
    hoja. Se normaliza aqui (no solo en el reporte) para que el dato
    guardado ya quede como lista, evitando repetir la transformacion en
    cada lugar donde se muestre el campo.
    """
    if not value or not value.strip():
        return value

    fragment = html.fragment_fromstring(value, create_parent='div')

    # Ya es una lista (o el usuario ya escribio <ul>/<ol>): no se toca.
    if fragment.findall('.//ul') or fragment.findall('.//ol'):
        return value

    items = []
    for child in fragment:
        text = child.text_content().strip() if hasattr(child, 'text_content') else ''
        if text:
            items.append(text)

    if not items:
        # No hay parrafos (texto suelto sin tags): usar el texto plano completo.
        text = fragment.text_content().strip()
        if not text:
            return value
        items = [text]

    ul = etree.Element('ul')
    for item in items:
        li = etree.SubElement(ul, 'li')
        li.text = item
    return html.tostring(ul, encoding='unicode')


class RepairOrder(models.Model):
    _inherit = 'repair.order'

    def _get_default_company_id(self):
        return self.env.company.id

    patente = fields.Char(string='Patente')
    es_taller = fields.Boolean(string='Es Taller', related='company_id.es_taller')
    company_id = fields.Many2one(
        'res.company',
        string='Compañía',
        default=_get_default_company_id,
    )
    employee_id = fields.Many2one(
        'hr.employee',
        string='Empleado',
        required=True,
        domain="[('company_id', 'in', [False, company_id])]",
    )
    fecha_rma = fields.Date(
        string='Fecha RMA',
        default=fields.Date.context_today,
    )
    usage_hours = fields.Char(string='Horas de uso')
    fleet_vehicle_id = fields.Many2one(
        'fleet.vehicle',
        string='Vehículo',
        check_company=True,
    )
    hide_repair_description = fields.Boolean(
        compute='_compute_repair_configuration',
    )
    show_repair_usage_hours = fields.Boolean(
        compute='_compute_repair_configuration',
    )
    show_repair_fleet_vehicle = fields.Boolean(
        compute='_compute_repair_configuration',
    )
    show_patente = fields.Boolean(
        compute='_compute_repair_configuration',
    )
    show_repair_equipo = fields.Boolean(
        compute='_compute_repair_configuration',
    )
    show_repair_sales = fields.Boolean(
        compute='_compute_repair_configuration',
    )
    repair_terms_conditions = fields.Html(
        compute='_compute_repair_configuration',
    )
    equipo_id = fields.Many2one(
        'emsin.equipos',
        string='Equipo',
        domain="[('partner_id', '=', partner_id)]",
    )
    stock_picking_count = fields.Integer(
        string='Stock Pickings',
        compute='_compute_stock_picking_count',
    )
    invoice_close_date = fields.Date(
        string='Fecha Cierre',
        compute='_compute_invoice_close_date',
        store=True,
    )

    # The invoicing address is hidden in the form and always equals the client,
    # so nobody selects the client twice. Stored compute with readonly=False:
    # an explicit value (RPC, import) is respected. The column already exists in
    # the core, so existing RMAs are not recomputed on update.
    partner_invoice_id = fields.Many2one(
        compute='_compute_partner_invoice_id',
        store=True,
        readonly=False,
        precompute=True,
    )
    sales_line_ids = fields.One2many(
        'repair.sale.line',
        'repair_id',
        string='Ventas',
        copy=True,
    )
    sales_discount_percent = fields.Float(
        string='Descuento (%)',
        digits=(5, 2),
        default=0.0,
    )
    # Historical snapshot of the policy used for the invoice. Pending RMAs
    # use their company's current configuration, never this per-order value.
    invoice_sales_detail = fields.Boolean(
        string='Facturar detalle de ventas (servicios)',
        default=False,
        readonly=True,
        copy=False,
        help='Opción aplicada al facturar. Se configura por compañía en '
             'Configuración de reparaciones.',
    )
    sales_currency_id = fields.Many2one(
        'res.currency',
        compute='_compute_sales_currency_id',
    )
    # Non-stored on purpose: nothing groups, sorts or searches by these
    # values, so there is no need to pay for a stored recompute.
    sales_amount_untaxed = fields.Monetary(
        string='Neto ventas',
        compute='_compute_sales_amounts',
        currency_field='sales_currency_id',
    )
    sales_discount_amount = fields.Monetary(
        string='Descuento',
        compute='_compute_sales_amounts',
        currency_field='sales_currency_id',
    )
    sales_amount_tax = fields.Monetary(
        string='Impuestos ventas',
        compute='_compute_sales_amounts',
        currency_field='sales_currency_id',
    )
    sales_amount_total = fields.Monetary(
        string='Total ventas',
        compute='_compute_sales_amounts',
        currency_field='sales_currency_id',
    )

    @api.depends('partner_id')
    def _compute_partner_invoice_id(self):
        for repair in self:
            repair.partner_invoice_id = repair.partner_id

    @api.onchange('partner_id')
    def onchange_partner_id(self):
        # The core picks partner.address_get(['invoice']), which can be a child
        # contact; here the invoicing address is the client itself.
        res = super().onchange_partner_id()
        self.partner_invoice_id = self.partner_id
        return res

    def _get_sales_currency(self):
        self.ensure_one()
        return self.pricelist_id.currency_id or self.company_id.currency_id

    @api.depends('pricelist_id.currency_id', 'company_id.currency_id')
    def _compute_sales_currency_id(self):
        for repair in self:
            repair.sales_currency_id = repair._get_sales_currency()

    @api.depends(
        'sales_line_ids.product_uom_qty',
        'sales_line_ids.price_unit',
        'sales_line_ids.tax_id',
        'sales_line_ids.product_id',
        'sales_discount_percent',
        'pricelist_id.currency_id',
        'company_id.currency_id',
        'partner_id',
    )
    def _compute_sales_amounts(self):
        for repair in self:
            currency = repair._get_sales_currency()
            percent = repair.sales_discount_percent or 0.0
            factor = 1.0 - percent / 100.0
            untaxed = 0.0
            tax = 0.0
            for line in repair.sales_line_ids:
                untaxed += currency.round(line.product_uom_qty * line.price_unit)
                if line.tax_id:
                    taxes = line.tax_id.compute_all(
                        line.price_unit * factor, currency, line.product_uom_qty,
                        line.product_id, repair.partner_id)
                    tax += sum(item['amount'] for item in taxes['taxes'])
            untaxed = currency.round(untaxed)
            discount = currency.round(untaxed * percent / 100.0)
            tax = currency.round(tax)
            repair.sales_amount_untaxed = untaxed
            repair.sales_discount_amount = discount
            repair.sales_amount_tax = tax
            repair.sales_amount_total = currency.round(untaxed - discount + tax)

    @api.constrains('sales_discount_percent')
    def _check_sales_discount_percent(self):
        for repair in self:
            if not 0.0 <= repair.sales_discount_percent <= 100.0:
                raise ValidationError(_('El descuento de ventas debe estar entre 0 y 100.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('quotation_notes'):
                vals['quotation_notes'] = _as_bullet_list(vals['quotation_notes'])
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('quotation_notes'):
            vals['quotation_notes'] = _as_bullet_list(vals['quotation_notes'])
        if 'invoice_sales_detail' in vals:
            new_value = bool(vals['invoice_sales_detail'])
            if any(repair.invoice_id and repair.invoice_sales_detail != new_value
                   for repair in self):
                raise UserError(_(
                    'No se puede cambiar la opción "Facturar detalle de ventas" '
                    'porque la RMA ya tiene una factura.'))
        return super().write(vals)

    def _get_sales_detail_repairs(self):
        """Read the current policy once per batch, using each RMA's company."""
        configs = self.env['repair.config'].sudo().search([
            ('company_id', 'in', self.company_id.ids),
            ('invoice_sales_detail', '=', True),
        ])
        company_ids = set(configs.company_id.ids)
        return self.filtered(lambda repair: repair.company_id.id in company_ids)

    def _create_invoices(self, group=False):
        # Same eligibility as the core, so the check only concerns RMAs that
        # would really be invoiced.
        eligible = self.filtered(
            lambda repair: repair.state not in ('draft', 'cancel')
            and not repair.invoice_id
            and repair.invoice_method != 'none')
        flagged = eligible._get_sales_detail_repairs()
        # The pre-check covers the whole recordset (not one RMA at a time):
        # either every invoice of the batch can be created or none is, so a
        # failure never leaves a half-invoiced batch behind.
        empty = flagged.filtered(lambda repair: not repair.sales_line_ids)
        if empty:
            raise UserError(_(
                'No se puede facturar el detalle de ventas: la pestaña Ventas '
                'está vacía en %s.', ', '.join(empty.mapped('name'))))

        # Save the policy used, preserving already-invoiced RMAs. Do this
        # after the pre-check and before super() assigns invoice_id.
        flagged.filtered(lambda repair: not repair.invoice_sales_detail).write({
            'invoice_sales_detail': True,
        })
        (eligible - flagged).filtered('invoice_sales_detail').write({
            'invoice_sales_detail': False,
        })
        result = super()._create_invoices(group=group)

        for repair in flagged:
            repair._replace_invoice_lines_with_sales_lines(group=group)
        return result

    def _replace_invoice_lines_with_sales_lines(self, group=False):
        """Swap the core lines of this RMA in its DRAFT invoice for its Ventas lines.

        Post-processing the draft keeps the core logic for the invoice header
        (partner, currency, payment term, narration) instead of copying it.
        Lines of other RMAs on a grouped invoice are left untouched.
        """
        self.ensure_one()
        repair = self.with_company(self.company_id)
        invoice = repair.invoice_id
        if not invoice or invoice.state != 'draft':
            return
        partner_invoice = repair.partner_invoice_id or repair.partner_id
        fpos = self.env['account.fiscal.position']._get_fiscal_position(
            partner_invoice, delivery=repair.address_id)

        core_lines = invoice.invoice_line_ids.filtered(
            lambda line: (line.repair_line_ids & repair.operations)
            or (line.repair_fee_ids & repair.fees_lines))
        commands = [(2, line.id) for line in core_lines]
        for sale_line in repair.sales_line_ids:
            account = sale_line.product_id.product_tmpl_id.get_product_accounts(
                fiscal_pos=fpos)['income']
            if not account:
                raise UserError(_(
                    'No hay cuenta de ingresos definida para el producto "%s".',
                    sale_line.product_id.name))
            name = repair.name + '-' + sale_line.name if group else sale_line.name
            commands.append((0, 0, {
                'name': name,
                'account_id': account.id,
                'quantity': sale_line.product_uom_qty,
                'price_unit': sale_line.price_unit,
                'discount': repair.sales_discount_percent,
                'tax_ids': [(6, 0, sale_line.tax_id.ids)],
                'product_uom_id': sale_line.product_uom.id,
                'product_id': sale_line.product_id.id,
            }))
        invoice.write({'invoice_line_ids': commands})

        repair.sales_line_ids.write({'invoiced': True})
        # The core flags parts and fees as invoiced; they were not billed.
        repair.operations.write({'invoiced': False})
        repair.fees_lines.write({'invoiced': False})

    @api.depends('company_id')
    def _compute_repair_configuration(self):
        configs = {}
        RepairConfig = self.env['repair.config'].sudo()
        for repair in self:
            company_id = repair.company_id.id
            if company_id not in configs:
                configs[company_id] = RepairConfig.search(
                    [('company_id', '=', company_id)],
                    limit=1,
                )
            config = configs[company_id]
            repair.hide_repair_description = config.hide_repair_description
            repair.show_repair_usage_hours = config.show_repair_usage_hours
            repair.show_repair_fleet_vehicle = config.integrate_fleet
            repair.show_patente = config.require_patente
            repair.show_repair_equipo = config.integrate_emsin_equipos
            repair.show_repair_sales = config.invoice_sales_detail
            repair.repair_terms_conditions = config.terms_conditions

    @api.depends('invoice_id', 'invoice_id.invoice_date')
    def _compute_invoice_close_date(self):
        for repair in self:
            if repair.invoice_id:
                repair.invoice_close_date = repair.invoice_id.invoice_date

    def _compute_stock_picking_count(self):
        for repair in self:
            moves = self.env['stock.move'].search([('repair_id', '=', repair.id)])
            repair.stock_picking_count = len(moves.picking_id)

    def action_view_stock_pickings(self):
        moves = self.env['stock.move'].search([('repair_id', '=', self.id)])
        return {
            'name': _('Stock Pickings'),
            'type': 'ir.actions.act_window',
            'view_mode': 'tree,form',
            'res_model': 'stock.picking',
            'domain': [('id', 'in', moves.picking_id.ids)],
        }

    def state_draft(self):
        self.state = 'under_repair'
        return True

    def action_repair_done(self):
        # El override heredado de emsin era una copia incompleta del metodo
        # core (nunca creaba el stock move). No se detecto logica propia
        # distinta a la del core, asi que se delega directamente.
        return super().action_repair_done()

    def action_repair_end(self):
        return super().action_repair_end()
