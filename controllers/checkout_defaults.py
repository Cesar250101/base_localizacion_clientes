# -*- coding: utf-8 -*-
"""Chilean defaults and a compact layout for the checkout address form.

Only websites of a Chilean company are affected, and values the customer
already has are never replaced.
"""
from odoo.http import request

from odoo.addons.website_sale.controllers.main import WebsiteSale

METROPOLITANA_CODE = '13'


class WebsiteSaleChileanDefaults(WebsiteSale):

    def _is_chilean_website(self):
        return request.website.company_id.country_id.code == 'CL'

    def _get_mandatory_fields_billing(self, country_id=False):
        return self._without_zip(super()._get_mandatory_fields_billing(country_id))

    def _get_mandatory_fields_shipping(self, country_id=False):
        return self._without_zip(super()._get_mandatory_fields_shipping(country_id))

    def _without_zip(self, fields):
        if not self._is_chilean_website():
            return fields
        return [field for field in fields if field != 'zip']

    def _get_country_related_render_values(self, kw, render_values):
        values = super()._get_country_related_render_values(kw, render_values)
        values['compact_address'] = self._is_chilean_website()
        if not values['compact_address']:
            return values
        chile = request.website.company_id.country_id

        # A dict for new or re-submitted forms, a partner record when editing.
        checkout = render_values['checkout']
        if not ('country_id' in checkout and checkout['country_id']) and chile in values['countries']:
            mode = render_values['mode'][1]
            values['country'] = chile
            values['country_states'] = chile.get_website_sale_states(mode=mode)

        if values['country'] == chile:
            values['default_state_id'] = values['country_states'].filtered(
                lambda state: state.code == METROPOLITANA_CODE)[:1].id
        return values
