# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request
import json
import io
from odoo import _
from odoo.http import content_disposition
try:
    import openpyxl
except ImportError:
    openpyxl = None



class BaseLocalizacionClientes(http.Controller):

    @http.route('/base_localizacion_clientes/purchase_pending/data', type='json', auth='user')
    def purchase_pending_data(self, date_from=None, date_to=None, product_id=None,
                              partner_id=None, order_id=None, confirmed_only=True):
        if isinstance(confirmed_only, str):
            confirmed_only = confirmed_only.lower() in ('true', '1', 'yes')
        domain = [
            ('display_type', '=', False),
            ('product_id', '!=', False),
            ('product_id.type', '=', 'product'),
            ('order_id.company_id', 'in', request.env.companies.ids),
        ]
        if confirmed_only:
            domain.append(('state', 'in', ['purchase', 'done']))
        if date_from:
            domain.append(('order_id.date_order', '>=', date_from + ' 00:00:00'))
        if date_to:
            domain.append(('order_id.date_order', '<=', date_to + ' 23:59:59'))
        if product_id:
            domain.append(('product_id', '=', int(product_id)))
        if partner_id:
            domain.append(('order_id.partner_id', '=', int(partner_id)))
        if order_id:
            domain.append(('order_id', '=', int(order_id)))

        lines = request.env['purchase.order.line'].search(domain, order='date_order desc, order_id desc, id')
        result = []
        for line in lines:
            pending = line.product_qty - line.qty_received
            if pending <= 0:
                continue
            result.append({
                'date': line.order_id.date_order.strftime('%Y-%m-%d') if line.order_id.date_order else '',
                'name': line.order_id.partner_ref or '',
                'vendor': line.order_id.partner_id.display_name,
                'order': line.order_id.name,
                'product': line.product_id.default_code or '',
                'product_name': line.product_id.display_name,
                'ordered': line.product_qty,
                'received': line.qty_received,
                'pending': pending,
            })
        return result

    @http.route('/base_localizacion_clientes/purchase_pending/export', type='http', auth='user')
    def purchase_pending_export(self, date_from=None, date_to=None, product_id=None,
                                partner_id=None, order_id=None, confirmed_only='true', **kwargs):
        if not openpyxl:
            return request.make_response(_('Para exportar instale openpyxl.'), status=500)
        data = self.purchase_pending_data(date_from, date_to, product_id, partner_id, order_id,
                                          confirmed_only=confirmed_only)
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.title = 'Pendientes de recepción'
        sheet.append(['Fecha', 'Nombre', 'Proveedor', 'Nro. orden de compra', 'Producto',
                      'Nombre del producto', 'Cantidad pedida', 'Cantidad recibida', 'Saldo por recibir'])
        for row in data:
            sheet.append([row['date'], row['name'], row['vendor'], row['order'], row['product'],
                          row['product_name'], row['ordered'], row['received'], row['pending']])
        output = io.BytesIO()
        workbook.save(output)
        return request.make_response(output.getvalue(), headers=[
            ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
            ('Content-Disposition', content_disposition('pendientes_recepcion.xlsx')),
        ])

    @http.route('/base_localizacion_clientes/gestioo', auth='public', csrf=False)
    def process_order(self, token=None, **kw):
        # Autenticación básica por token desde URL
        if not token:
            return {'error': 'Token requerido'}

        #Obtener la compañía asociada al token
        company = request.env['res.company'].sudo().search([('token_gestioo', '=', token)], limit=1)
        if company.integrar_gestioo == False:
            return {'error': 'La integración con Gestioo no está habilitada para esta compañía'}
        #Ontener el json desde el cuerpo de la solicitud
        try:
            data = json.loads(request.httprequest.data)
        except json.JSONDecodeError:
            return {'error': 'JSON inválido'}

        if data['orden']:
            if data['orden']['area_nombre'] == 'Salida':
                vat=data['orden']['cliente_dni']
                vat = 'CL' + vat.replace('-','').replace('-','')
                # Se busca por compañía principal (company_id) a propósito
                # (BASELOCCLI-009): la factura que sale de esta orden (account.move,
                # con _check_company_auto) rechaza un contacto cuya principal sea
                # otra compañía aunque la tenga en partner_company_ids.
                partner_id =  request.env['res.partner'].sudo().search([('gestioo_id', '=', data['orden']['cliente_id']),
                                                                        ('company_id', '=', company.id)], limit=1)
                if not partner_id and vat:
                    partner_id =  request.env['res.partner'].sudo().search([('vat', '=', vat),
                                                                            ('company_id', '=', company.id)], limit=1)
                    if partner_id:
                        partner_id.sudo().write({
                            'gestioo_id': data['orden']['cliente_id'],
                            'name': data['orden']['cliente_nombre'] +' '+data['orden']['cliente_apellido'],
                        })
                if not partner_id:
                    partner_id = request.env['res.partner'].sudo().create({
                        'name': data['orden']['cliente_nombre'],
                        'vat': vat,
                        'document_number':data['orden']['cliente_dni'],
                        'street': data['orden']['cliente_direccion'],
                        'phone': data['orden']['cliente_telefono'],
                        'email': data['orden']['cliente_correo'],
                        'company_id': company.id,
                        'gestioo_id': data['orden']['cliente_id'],
                        'company_id': company.id,
                    })                  
                #Buscar por gestioo_id la orden de venta
                order_id = request.env['sale.order'].sudo().search([('gestioo_id', '=', data['orden']['id'])], limit=1)
                if order_id:
                    return {'status': 'Orden ya existe'}
                #Obtengo el usuario para agregarlos como vendedor a la nota de venta
                user_id = request.env['res.users'].sudo().search([('gestioo_id', '=', data['orden']['responsable_id'])], limit=1)
                nombre=data['orden']['responsable_nombre']+' '+ data['orden']['responsable_apellido']
                if not user_id:
                    user_id = request.env['res.users'].sudo().search([('name', '=', nombre)], limit=1)                
                    if user_id:
                        user_id.sudo().write({
                            'gestioo_id': data['orden']['responsable_id'],
                        })
                if not user_id:
                    values={
                        'name': nombre,
                        'login': nombre,
                        'gestioo_id': data['orden']['responsable_id'],
                        'company_id': company.id,
                        'company_ids': [(6, 0, [company.id])],
                        'email': nombre,
                        'groups_id': [(6, 0, [request.env.ref('base.group_user').id])],
                    }
                    print(values)
                    user_id = request.env['res.users'].sudo().create(values)
                # Creo la orden de venta
                order_id = request.env['sale.order'].sudo().create({
                    'name': data['orden']['orden_numeracion'],
                    'partner_id': partner_id.id,
                    'company_id': company.id,
                    'date_order': data['orden']['creado'], 
                    'gestioo_id': data['orden']['id'],  
                    'client_order_ref': data['orden']['orden_codigo'],
                    'user_id': user_id.id,

                })
                #Creo las lineas de la orden de venta
                self.process_order_lines(order_id, data['orden']['presupuesto_productos'], company=company)
            return json.dumps({'status': 'ok', 'order_id': order_id.id})

    #Creo las lineas de la nota de venta
    def process_order_lines(self, order_id, order_lines, company=None):
        for line in order_lines:
            product_id = False
            if line['producto_id'] != '0':                
                product_id = request.env['product.product'].sudo().search([('gestioo_id', '=', line['producto_id'])], limit=1)
            #Si no existe el id de gestioo busco por el codigo del producto
            if not  product_id and line['codigo'] != '':
                product_id = request.env['product.product'].sudo().search([('default_code', '=', line['codigo'] if line['codigo']!=None else 'No Definido'),
                                                                           ('company_id', '=', company.id)], limit=1)
            if not product_id:
                product_id = request.env['product.product'].sudo().search([('name', '=', line['descripcion'] ),
                                                                           ('company_id', '=', company.id)], limit=1)
                if product_id:
                    product_id.sudo().write({
                        'gestioo_id': line['producto_id'],
                        'taxes_id': [(6, 0, [request.env['account.tax'].sudo().search([('type_tax_use', '=', 'sale'), ('amount', '=', 19), ('company_id', '=', company.id)], limit=1).id])],                        
                        'available_in_pos': True,
                    })
                else:
                    #Si no existe lo creo
                    product_id = request.env['product.product'].sudo().create({
                        'name': line['descripcion'],
                        'default_code': line['codigo'],
                        'detailed_type': 'product',
                        'gestioo_id': line['producto_id'] if line['producto_id'] != '0' else False,
                        'company_id': company.id,
                        'available_in_pos': True,
                    })
                    product_id_w=product_id
                    product_id_w.sudo().product_tmpl_id.sudo().write({
                        'company_id': company.id,
                        'taxes_id': [(6, 0, [request.env['account.tax'].sudo().search([('type_tax_use', '=', 'sale'), ('amount', '=', 19), ('company_id', '=', company.id)], limit=1).id])],                        
                    })
            #Crear la linea de la orden de venta

            request.env['sale.order.line'].sudo().create({
                'order_id': order_id.id,
                'product_id': product_id.id,
                'product_uom_qty': line['cantidad'],
                'price_unit': line['importe'],
                'company_id': company.id,

            })
        return True
