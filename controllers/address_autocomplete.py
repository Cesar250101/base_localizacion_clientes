# -*- coding: utf-8 -*-
"""Google Places API (New) support for website_sale_autocomplete.

Odoo 16 calls the legacy Places API, which new Google Cloud projects cannot
enable. Only the two Google calls are replaced; routes and the checkout form
stay native.

No dependency on website_sale_autocomplete is declared on purpose: Odoo only
builds a controller extension when the extended module is installed, so this
is inert on databases without it.
"""
import logging
import unicodedata

import requests

from odoo.http import request
from odoo.tools import html2plaintext

from odoo.addons.website_sale_autocomplete.controllers.main import (
    AutoCompleteController, TIMEOUT)

_logger = logging.getLogger(__name__)

PLACES_ENDPOINT = 'https://places.googleapis.com/v1'
ADDRESS_TYPES = ['street_address', 'premise', 'subpremise', 'route']

# Odoo numbers the Chilean regions 01-16 while Google names them, so they are
# matched on a distinctive part of the name.
CL_REGION_CODES = {
    'tarapaca': '01',
    'antofagasta': '02',
    'atacama': '03',
    'coquimbo': '04',
    'valparaiso': '05',
    'higgins': '06',
    'maule': '07',
    'bio bio': '08',
    'biobio': '08',
    'araucania': '09',
    'los lagos': '10',
    'aysen': '11',
    'aisen': '11',
    'magallanes': '12',
    'metropolitana': '13',
    'santiago metropolitan': '13',
    'los rios': '14',
    'arica': '15',
    'nuble': '16',
}


def _normalize(text):
    decomposed = unicodedata.normalize('NFKD', text or '')
    return ''.join(c for c in decomposed if not unicodedata.combining(c)).lower()


class AutoCompleteControllerPlacesNew(AutoCompleteController):

    def _perform_place_search(self, partial_address, api_key=None, session_id=None,
                              language_code=None, country_code=None):
        empty = {'results': [], 'session_id': session_id}
        if len(partial_address) <= 5:
            return empty

        body = {'input': partial_address, 'includedPrimaryTypes': ADDRESS_TYPES}
        country_code = country_code or request.website.company_id.country_id.code
        if country_code:
            body['includedRegionCodes'] = [country_code.lower()]
        language_code = language_code or self._places_language()
        if language_code:
            body['languageCode'] = language_code
        if session_id:
            body['sessionToken'] = session_id

        data = self._places_request(
            requests.post, f'{PLACES_ENDPOINT}/places:autocomplete',
            headers={'X-Goog-Api-Key': api_key or ''}, json=body)
        if data is None:
            return empty

        predictions = [s['placePrediction'] for s in data.get('suggestions', [])
                       if s.get('placePrediction')]
        return {
            'results': [{
                'formatted_address': prediction['text']['text'],
                'google_place_id': prediction['placeId'],
            } for prediction in predictions],
            'session_id': session_id,
        }

    def _perform_complete_place_search(self, address, api_key=None, google_place_id=None,
                                       language_code=None, session_id=None):
        params = {}
        language_code = language_code or self._places_language()
        if language_code:
            params['languageCode'] = language_code
        if session_id:
            params['sessionToken'] = session_id

        data = self._places_request(
            requests.get,
            f'{PLACES_ENDPOINT}/places/{requests.utils.quote(google_place_id or "", safe="")}',
            headers={
                'X-Goog-Api-Key': api_key or '',
                'X-Goog-FieldMask': 'addressComponents,adrFormatAddress',
            },
            params=params)
        if not data or not data.get('addressComponents'):
            return {'address': None}

        # Same shape the native parser expects from the legacy API.
        components = [{
            'type': component['types'][0],
            'long_name': component.get('longText', ''),
            'short_name': component.get('shortText', ''),
        } for component in data['addressComponents'] if component.get('types')]
        return self._build_standard_address(
            address, components, data.get('adrFormatAddress', ''))

    def _build_standard_address(self, address, components, html_address):
        """Reuse the native post-processing of the address components."""
        priority = ['country', 'street_number', 'neighborhood', 'locality', 'route',
                    'postal_code', 'administrative_area_level_1', 'administrative_area_level_2']
        components.sort(key=lambda c: priority.index(c['type']) if c['type'] in priority else 100)
        result = self._translate_google_to_standard(components)
        self._set_chilean_region(result, components)

        is_chile = result.get('country') == request.env.ref('base.cl').id
        number_missing = 'number' not in result
        if number_missing:
            result['number'] = self._guess_number_from_input(address, result)
        if is_chile:
            # Chilean addresses are written "street number".
            result['formatted_street_number'] = f'{result.get("street", "")} {result["number"]}'.strip()
        elif number_missing:
            result['formatted_street_number'] = f'{result["number"]} {result.get("street", "")}'
        else:
            from_html = html2plaintext(html_address.split(',')[0])
            manual = f'{result["number"]} {result.get("street", "")}'
            # Google may abbreviate the street; keep the longest version.
            result['formatted_street_number'] = from_html if len(from_html) >= len(manual) else manual
        return result

    def _set_chilean_region(self, result, components):
        chile = request.env.ref('base.cl')
        if result.get('state') or result.get('country') != chile.id:
            return
        region = next((c for c in components if c['type'] == 'administrative_area_level_1'), None)
        if not region:
            return
        name = _normalize(region['long_name'])
        code = next((code for key, code in CL_REGION_CODES.items() if key in name), None)
        if not code:
            return
        state = request.env['res.country.state'].search(
            [('country_id', '=', chile.id), ('code', '=', code)], limit=1)
        if state:
            result['state'] = state.id

    def _places_language(self):
        return (request.env.lang or '').replace('_', '-')

    def _places_request(self, method, url, **kwargs):
        """Return the decoded answer, or None after logging why Google failed."""
        try:
            data = method(url, timeout=TIMEOUT, **kwargs).json()
        except (requests.RequestException, ValueError) as error:
            _logger.error('Google Places request failed: %s', error)
            return None
        if data.get('error'):
            _logger.error('Google Places error: %s', data['error'].get('message'))
            return None
        return data
