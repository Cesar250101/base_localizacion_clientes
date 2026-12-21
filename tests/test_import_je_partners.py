# -*- coding: utf-8 -*-
"""Partner resolution by RUT / name (spec 001, FR-026..FR-029a)."""
from odoo.tests.common import tagged

from .import_je_common import ImportJECommon, line


@tagged('post_install', '-at_install', 'import_je')
class TestImportJEPartners(ImportJECommon):

    def _rows(self, vat=None, pname=None, key='A'):
        return [
            line(key, self.day, self.acc1.code, debit=100, vat=vat, pname=pname),
            line(key, self.day, self.acc2.code, credit=100),
        ]

    def _partner_of(self, wiz):
        return wiz.created_move_ids.line_ids.filtered(lambda l: l.debit).partner_id

    def _codes(self, wiz, severity):
        return [l.code for l in wiz.line_ids if l.severity == severity]

    def test_existing_partner_found_by_rut_in_any_format(self):
        Partner = self.env['res.partner'].with_company(self.company)
        partner = Partner.create({'name': 'Cliente Uno', 'vat': 'CL991234578'})
        for fmt in ('99.123.457-8', '99123457-8', 'CL991234578'):
            wiz = self.run_import(self._rows(vat=fmt, key='K' + fmt))
            self.assertEqual(wiz.state, 'done', wiz.line_ids.mapped('message'))
            self.assertEqual(self._partner_of(wiz), partner)

    def test_partner_created_when_missing(self):
        wiz = self.run_import(self._rows(vat='99.123.456-K', pname='Nuevo Cliente SpA'))
        self.assertEqual(wiz.state, 'done', wiz.line_ids.mapped('message'))
        self.assertEqual(wiz.contacts_created, 1)
        partner = self._partner_of(wiz)
        self.assertEqual(partner.name, 'Nuevo Cliente SpA')
        self.assertTrue(partner._is_valid_for_company(self.company))

    def test_same_new_partner_in_two_rows_is_created_once(self):
        rows = self._rows(vat='99.123.456-K', pname='Nuevo', key='A') + \
            self._rows(vat='99.123.456-K', pname='Nuevo', key='B')
        wiz = self.run_import(rows)
        self.assertEqual(wiz.state, 'done', wiz.line_ids.mapped('message'))
        self.assertEqual(wiz.contacts_created, 1)

    def test_partner_of_other_company_is_linked_keeping_company_id(self):
        other = self.env['res.company'].sudo().search([('id', '!=', self.company.id)], limit=1)
        if not other:
            self.skipTest('Only one company in this database')
        partner = self.env['res.partner'].sudo().create({
            'name': 'Cliente Otra Empresa', 'vat': 'CL991234578', 'company_id': other.id})
        partner.sudo().write({'partner_company_ids': [(6, 0, [other.id])]})
        wiz = self.run_import(self._rows(vat='99123457-8'))
        self.assertEqual(wiz.state, 'done', wiz.line_ids.mapped('message'))
        partner.invalidate_recordset()
        self.assertIn(self.company, partner.partner_company_ids)
        self.assertEqual(partner.company_id, other)
        self.assertEqual(wiz.contacts_linked, 1)

    def test_invalid_rut_is_an_error(self):
        wiz = self.run_import(self._rows(vat='12.345.678-9'))
        self.assertEqual(wiz.state, 'error')
        self.assertIn('RUT_INVALID', self._codes(wiz, 'error'))

    def test_rut_not_found_without_name_is_an_error(self):
        wiz = self.run_import(self._rows(vat='99.123.456-K'))
        self.assertEqual(wiz.state, 'error')
        self.assertIn('PARTNER_NOT_FOUND', self._codes(wiz, 'error'))

    def test_duplicate_rut_uses_oldest_with_warning(self):
        Partner = self.env['res.partner'].with_company(self.company)
        first = Partner.create({'name': 'Duplicado A', 'vat': 'CL991234578'})
        second = Partner.create({'name': 'Duplicado B'})
        self.env.flush_all()
        self.env.cr.execute("UPDATE res_partner SET vat = 'CL991234578', company_id = NULL WHERE id = %s", (second.id,))
        self.env.invalidate_all()
        self.env.registry.clear_caches()
        wiz = self.run_import(self._rows(vat='99.123.457-8'))
        self.assertEqual(wiz.state, 'done', wiz.line_ids.mapped('message'))
        self.assertEqual(self._partner_of(wiz), first)
        self.assertIn('PARTNER_DUPLICATE', self._codes(wiz, 'warning'))

    def test_rollback_removes_contacts_when_an_entry_fails(self):
        before = self.env['res.partner'].sudo().search_count([('name', '=', 'Contacto Fantasma')])
        wiz = self.run_import(self._rows(vat='99.123.456-K', pname='Contacto Fantasma') + [
            line('BAD', self.day, 'NO-SUCH', debit=1),
            line('BAD', self.day, self.acc1.code, credit=1)])
        self.assertEqual(wiz.state, 'error')
        after = self.env['res.partner'].sudo().search_count([('name', '=', 'Contacto Fantasma')])
        self.assertEqual(before, after)
