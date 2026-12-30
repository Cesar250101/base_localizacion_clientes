# -*- coding: utf-8 -*-
import json
from unittest.mock import patch

import requests

from odoo.tests import HttpCase, tagged

MODULE = 'odoo.addons.base_localizacion_clientes.controllers.address_autocomplete'


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload


def _component(kind, long_text, short_text=None):
    return {'types': [kind], 'longText': long_text, 'shortText': short_text or long_text}


@tagged('post_install', '-at_install')
class TestAddressAutocomplete(HttpCase):

    def setUp(self):
        super().setUp()
        module = self.env['ir.module.module']._get('website_sale_autocomplete')
        if module.state != 'installed':
            self.skipTest('website_sale_autocomplete is not installed')
        self.env['website'].search([]).write({'google_places_api_key': 'test-key'})

    def _call(self, route, params):
        response = self.url_open(
            route,
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': params}),
            headers={'Content-Type': 'application/json'},
        )
        return response.json()['result']

    def test_suggestions_come_from_places_api_new(self):
        payload = {'suggestions': [{'placePrediction': {
            'placeId': 'abc', 'text': {'text': 'General Mackenna 1555, Santiago, Chile'},
        }}]}
        with patch(MODULE + '.requests.post', return_value=FakeResponse(payload)) as post:
            result = self._call('/autocomplete/address', {
                'partial_address': 'general mackenna 1555', 'session_id': 'session-1'})

        self.assertEqual(result['results'], [{
            'formatted_address': 'General Mackenna 1555, Santiago, Chile',
            'google_place_id': 'abc',
        }])
        self.assertEqual(result['session_id'], 'session-1')
        self.assertEqual(post.call_args.args[0], 'https://places.googleapis.com/v1/places:autocomplete')
        self.assertEqual(post.call_args.kwargs['headers']['X-Goog-Api-Key'], 'test-key')
        self.assertEqual(post.call_args.kwargs['json']['input'], 'general mackenna 1555')
        self.assertEqual(post.call_args.kwargs['json']['sessionToken'], 'session-1')

    def test_short_input_does_not_call_google(self):
        with patch(MODULE + '.requests.post') as post:
            result = self._call('/autocomplete/address', {'partial_address': 'gener'})

        self.assertEqual(result['results'], [])
        post.assert_not_called()

    def test_google_error_returns_no_suggestions_and_is_logged(self):
        payload = {'error': {'code': 403, 'status': 'PERMISSION_DENIED', 'message': 'API disabled'}}
        with patch(MODULE + '.requests.post', return_value=FakeResponse(payload)), \
                self.assertLogs(MODULE, level='ERROR') as logs:
            result = self._call('/autocomplete/address', {'partial_address': 'general mackenna'})

        self.assertEqual(result['results'], [])
        self.assertIn('API disabled', logs.output[0])

    def test_network_failure_returns_no_suggestions(self):
        with patch(MODULE + '.requests.post', side_effect=requests.ConnectTimeout('timeout')), \
                self.assertLogs(MODULE, level='ERROR'):
            result = self._call('/autocomplete/address', {'partial_address': 'general mackenna'})

        self.assertEqual(result['results'], [])

    def test_selected_address_fills_chilean_fields(self):
        payload = {
            'adrFormatAddress': '<span class="street-address">General Mackenna 1555</span>, Santiago',
            'addressComponents': [
                _component('street_number', '1555'),
                _component('route', 'General Mackenna'),
                _component('locality', 'Santiago'),
                _component('administrative_area_level_1', 'Región Metropolitana', 'RM'),
                _component('country', 'Chile', 'CL'),
                _component('postal_code', '8340000'),
            ],
        }
        with patch(MODULE + '.requests.get', return_value=FakeResponse(payload)) as get:
            result = self._call('/autocomplete/address_full', {
                'address': 'General Mackenna 1555', 'google_place_id': 'abc',
                'session_id': 'session-1'})

        chile = self.env.ref('base.cl')
        region = self.env['res.country.state'].search(
            [('country_id', '=', chile.id), ('code', '=', '13')])
        self.assertEqual(result['formatted_street_number'], 'General Mackenna 1555')
        self.assertEqual(result['city'], 'Santiago')
        self.assertEqual(result['zip'], '8340000')
        self.assertEqual(result['country'], chile.id)
        self.assertEqual(result['state'], region.id)
        self.assertEqual(get.call_args.args[0], 'https://places.googleapis.com/v1/places/abc')
        self.assertIn('addressComponents', get.call_args.kwargs['headers']['X-Goog-FieldMask'])

    def test_chilean_street_goes_before_the_number(self):
        payload = {
            'adrFormatAddress': '<span class="street-address">General Mackenna</span>, Santiago',
            'addressComponents': [
                _component('route', 'General Mackenna'),
                _component('locality', 'Santiago'),
                _component('country', 'Chile', 'CL'),
            ],
        }
        with patch(MODULE + '.requests.get', return_value=FakeResponse(payload)):
            result = self._call('/autocomplete/address_full', {
                'address': '1555 General Mackenna, Santiago', 'google_place_id': 'abc'})

        self.assertEqual(result['formatted_street_number'], 'General Mackenna 1555')
