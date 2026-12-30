# -*- coding: utf-8 -*-
"""Preselect Chile and the Metropolitana region on the checkout address form.

Only websites of a Chilean company are affected, and values the customer
already has are never replaced.
"""
from odoo.http import request

from odoo.addons.website_sale.controllers.main import WebsiteSale

METROPOLITANA_CODE = '13'


class WebsiteSaleChileanDefaults(WebsiteSale):

    def _get_country_related_render_values(self, kw, render_values):
        values = super()._get_country_related_render_values(kw, render_values)
        chile = request.website.company_id.country_id
        if chile.code != 'CL':
            return values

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
