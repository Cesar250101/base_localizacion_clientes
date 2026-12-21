# -*- coding: utf-8 -*-
"""Validation errors/warnings and atomicity (spec 001, FR-011..FR-025)."""
from datetime import date, timedelta

from odoo.tests.common import tagged

from .import_je_common import ImportJECommon, build_xlsx, line


@tagged('post_install', '-at_install', 'import_je')
class TestImportJEValidation(ImportJECommon):

    def _codes(self, wiz, severity='error'):
        return [l.code for l in wiz.line_ids if l.severity == severity]

    def _assert_rejected(self, rows, code, **kw):
        before = self.moves_count()
        wiz = self.run_import(rows, **kw)
        self.assertEqual(wiz.state, 'error')
        self.assertIn(code, self._codes(wiz), wiz.line_ids.mapped('message'))
        self.assertEqual(self.moves_count(), before, 'Nothing may be written when there are errors')
        self.assertTrue(wiz.error_file)
        return wiz

    def test_unknown_account(self):
        self._assert_rejected([
            line('A', self.day, 'NO-SUCH', debit=10),
            line('A', self.day, self.acc1.code, credit=10)], 'ACCOUNT_MISSING')

    def test_unbalanced_entry(self):
        self._assert_rejected([
            line('A', self.day, self.acc1.code, debit=10),
            line('A', self.day, self.acc2.code, credit=9)], 'UNBALANCED')

    def test_single_line_entry(self):
        self._assert_rejected([line('A', self.day, self.acc1.code, debit=10)], 'ENTRY_LINES')

    def test_both_debit_and_credit(self):
        self._assert_rejected([
            line('A', self.day, self.acc1.code, debit=10, credit=10),
            line('A', self.day, self.acc2.code, credit=0)], 'AMOUNT_SIDE')

    def test_negative_amount(self):
        self._assert_rejected([
            line('A', self.day, self.acc1.code, debit=-10),
            line('A', self.day, self.acc2.code, credit=-10)], 'AMOUNT_SIDE')

    def test_required_and_format_errors(self):
        wiz = self._assert_rejected([
            line(None, self.day, self.acc1.code, debit=10),
            line('B', 'no-date', self.acc1.code, debit=10),
            line('B', self.day, self.acc2.code, debit='abc')], 'REQUIRED')
        self.assertIn('DATE', self._codes(wiz))
        self.assertIn('NUMBER', self._codes(wiz))

    def test_rows_of_same_key_must_share_date_and_reference(self):
        self._assert_rejected([
            line('A', self.day, self.acc1.code, debit=10, ref='X'),
            line('A', self.day + timedelta(days=1), self.acc2.code, credit=10, ref='X')],
            'ENTRY_MISMATCH')

    def test_deprecated_account(self):
        self.acc3.deprecated = True
        self._assert_rejected([
            line('A', self.day, self.acc3.code, debit=10),
            line('A', self.day, self.acc1.code, credit=10)], 'ACCOUNT_DEPRECATED')

    def test_lock_date(self):
        self.env.cr.execute('UPDATE res_company SET fiscalyear_lock_date = %s WHERE id = %s', (self.day, self.company.id))
        self.company.invalidate_recordset(['fiscalyear_lock_date'])
        self._assert_rejected(self.balanced('A'), 'LOCK_DATE')

    def test_due_date_before_entry_date(self):
        self._assert_rejected([
            line('A', self.day, self.acc1.code, debit=10, maturity=self.day - timedelta(days=1)),
            line('A', self.day, self.acc2.code, credit=10)], 'DUE_DATE')

    def test_journal_of_another_company(self):
        other = self.env['account.journal'].sudo().search([('company_id', '!=', self.company.id)], limit=1)
        if not other:
            self.skipTest('Only one company with journals in this database')
        wiz = self.make_wizard(self.balanced('A'), journal=other)
        wiz.action_import()
        self.assertEqual(wiz.state, 'error')
        self.assertIn('JOURNAL_COMPANY', self._codes(wiz))

    def test_headers_mismatch(self):
        wiz = self.make_wizard(file_content=build_xlsx([], headers=['x', 'y']))
        wiz.action_import()
        self.assertEqual(wiz.state, 'error')
        self.assertIn('HEADERS', self._codes(wiz))

    def test_old_template_version(self):
        wiz = self.make_wizard(file_content=build_xlsx(self.balanced('A'), version=99))
        wiz.action_import()
        self.assertEqual(wiz.state, 'error')
        self.assertIn('FILE_VERSION', self._codes(wiz))

    def test_not_an_xlsx(self):
        import base64
        wiz = self.make_wizard(file_content=base64.b64encode(b'not an excel'))
        wiz.action_import()
        self.assertEqual(wiz.state, 'error')
        self.assertIn('FILE_TYPE', self._codes(wiz))

    def test_errors_are_capped_but_counted(self):
        rows = []
        for i in range(250):
            rows.append(line('K%d' % i, self.day, 'NO-SUCH-%d' % i, debit=1))
        wiz = self.run_import(rows)
        self.assertEqual(wiz.state, 'error')
        self.assertGreaterEqual(wiz.error_count, 250)
        self.assertLessEqual(len(wiz.line_ids.filtered(lambda l: l.severity == 'error')), 200)

    def test_one_bad_entry_blocks_the_good_ones(self):
        before = self.moves_count()
        wiz = self.run_import(self.balanced('GOOD') + [
            line('BAD', self.day, 'NO-SUCH', debit=5),
            line('BAD', self.day, self.acc1.code, credit=5)])
        self.assertEqual(wiz.state, 'error')
        self.assertEqual(self.moves_count(), before)

    def test_repeated_import_warns_but_does_not_block(self):
        rows = self.balanced('A', ref='SAME-REF')
        self.run_import(rows)
        wiz = self.run_import(rows)
        self.assertEqual(wiz.state, 'done', wiz.line_ids.mapped('message'))
        self.assertIn('ENTRY_REPEATED', self._codes(wiz, 'warning'))

    def test_far_date_is_only_a_warning(self):
        far = date(self.day.year - 12, 1, 1)
        wiz = self.run_import(self.balanced('A', d=far))
        self.assertEqual(wiz.state, 'done', wiz.line_ids.mapped('message'))
        self.assertIn('DATE_FAR', self._codes(wiz, 'warning'))
