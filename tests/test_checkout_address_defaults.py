# -*- coding: utf-8 -*-
import json

from lxml import html

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestCheckoutAddressDefaults(HttpCase):

    def setUp(self):
        super().setUp()
        self.chile = self.env.ref('base.cl')
        websites = self.env['website'].search([])
        websites.write({'account_on_checkout': 'optional'})
        websites.company_id.partner_id.country_id = self.chile
        self.product = self.env['product.product'].create({
            'name': 'Checkout defaults product', 'list_price': 1000,
            'sale_ok': True, 'website_published': True, 'company_id': False,
        })

    def _region(self, code):
        return self.env['res.country.state'].search(
            [('country_id', '=', self.chile.id), ('code', '=', code)])

    def _open_address_form(self, query=''):
        self.url_open(
            '/shop/cart/update_json',
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': {
                'product_id': self.product.id, 'add_qty': 1}}),
            headers={'Content-Type': 'application/json'},
        )
        document = html.fromstring(self.url_open('/shop/address' + query).content)
        return tuple(
            document.xpath(f"//select[@name='{name}']/option[@selected]/@value")
            for name in ('country_id', 'state_id'))

    def test_new_address_defaults_to_chile_metropolitana(self):
        country, state = self._open_address_form()

        self.assertEqual(country, [str(self.chile.id)])
        self.assertEqual(state, [str(self._region('13').id)])

    def test_saved_region_is_kept(self):
        user = self.env['res.users'].create({
            'name': 'Checkout customer', 'login': 'checkout_defaults',
            'password': 'checkout_defaults',
            'groups_id': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        user.partner_id.write({
            'country_id': self.chile.id, 'state_id': self._region('05').id})
        self.authenticate('checkout_defaults', 'checkout_defaults')

        country, state = self._open_address_form(f'?partner_id={user.partner_id.id}')

        self.assertEqual(country, [str(self.chile.id)])
        self.assertEqual(state, [str(self._region('05').id)])
