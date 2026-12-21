# -*- coding: utf-8 -*-
"""Template download (spec 001, T013)."""
import base64
import io

import openpyxl

from odoo.tests.common import tagged

from .import_je_common import HEADERS, ImportJECommon


@tagged('post_install', '-at_install', 'import_je')
class TestImportJETemplate(ImportJECommon):

    def _download(self, journal=None):
        wizard = self.make_wizard(journal=journal)
        action = wizard.action_download_template()
        self.assertEqual(action['type'], 'ir.actions.act_url')
        self.assertIn('field=template_file', action['url'])
        return wizard, openpyxl.load_workbook(io.BytesIO(base64.b64decode(wizard.template_file)))

    def test_sheets_headers_and_version(self):
        _wizard, wb = self._download()
        self.assertEqual(wb.sheetnames, ['Entries', 'Instructions', 'Accounts', 'Currencies'])
        headers = [c.value for c in wb['Entries'][1]]
        self.assertEqual(headers, HEADERS)
        self.assertEqual(len(headers), 14)
        self.assertEqual(wb['Instructions']['B1'].value, 1)

    def test_accounts_sheet_lists_active_company_non_deprecated_accounts(self):
        _wizard, wb = self._download()
        sheet_codes = {row[0] for row in wb['Accounts'].iter_rows(min_row=2, values_only=True)}
        expected = set(self.Account.search([
            ('company_id', '=', self.company.id), ('deprecated', '=', False)]).mapped('code'))
        self.assertEqual(sheet_codes, expected)
        self.assertIn(self.acc1.code, sheet_codes)

    def test_currencies_sheet_lists_active_currencies(self):
        _wizard, wb = self._download()
        codes = {row[0] for row in wb['Currencies'].iter_rows(min_row=2, values_only=True)}
        self.assertEqual(codes, set(self.env['res.currency'].search([('active', '=', True)]).mapped('name')))

    def test_template_does_not_depend_on_the_journal_and_is_regenerated(self):
        other = self.env['account.journal'].search(
            [('company_id', '=', self.company.id), ('id', '!=', self.journal.id)], limit=1)
        _w1, wb1 = self._download()
        _w2, wb2 = self._download(journal=other)
        rows1 = [r for r in wb1['Entries'].iter_rows(values_only=True)][:2]
        rows2 = [r for r in wb2['Entries'].iter_rows(values_only=True)][:2]
        self.assertEqual(rows1, rows2)
        wizard = self.make_wizard()
        wizard.action_download_template()
        first = wizard.template_file
        self.acc3.deprecated = True
        wizard.action_download_template()
        self.assertNotEqual(first, wizard.template_file)
