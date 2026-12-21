# -*- coding: utf-8 -*-
"""Foreign currency, due date and analytic account (spec 001, FR-020..FR-024)."""
from datetime import timedelta

from odoo.tests.common import tagged

from .import_je_common import ImportJECommon, line


@tagged('post_install', '-at_install', 'import_je')
class TestImportJECurrencyAnalytic(ImportJECommon):

    def _codes(self, wiz):
        return [l.code for l in wiz.line_ids if l.severity == 'error']

    def _foreign(self):
        cur = self.env['res.currency'].with_context(active_test=False).search(
            [('name', '=', 'USD'), ('id', '!=', self.company.currency_id.id)], limit=1)
        if not cur:
            self.skipTest('USD not available')
        cur.active = True
        return cur

    def test_foreign_currency_line_keeps_supplied_amounts(self):
        cur = self._foreign()
        wiz = self.run_import([
            line('A', self.day, self.acc1.code, debit=900000, currency=cur.name, amount_currency=1000),
            line('A', self.day, self.acc2.code, credit=900000)])
        self.assertEqual(wiz.state, 'done', wiz.line_ids.mapped('message'))
        l1 = wiz.created_move_ids.line_ids.filtered(lambda l: l.debit)
        self.assertEqual(l1.currency_id, cur)
        self.assertEqual(l1.amount_currency, 1000)
        self.assertEqual(l1.balance, 900000)

    def test_unknown_currency(self):
        wiz = self.run_import([
            line('A', self.day, self.acc1.code, debit=10, currency='ZZZ', amount_currency=1),
            line('A', self.day, self.acc2.code, credit=10)])
        self.assertEqual(wiz.state, 'error')
        self.assertIn('CURRENCY_MISSING', self._codes(wiz))

    def test_currency_without_amount_or_wrong_sign(self):
        cur = self._foreign()
        wiz = self.run_import([
            line('A', self.day, self.acc1.code, debit=10, currency=cur.name),
            line('A', self.day, self.acc2.code, credit=10, currency=cur.name, amount_currency=5)])
        self.assertEqual(wiz.state, 'error')
        self.assertIn('CURRENCY_AMOUNT', self._codes(wiz))

    def test_due_date_is_stored(self):
        due = self.day + timedelta(days=30)
        wiz = self.run_import([
            line('A', self.day, self.acc1.code, debit=10, maturity=due),
            line('A', self.day, self.acc2.code, credit=10)])
        self.assertEqual(wiz.state, 'done', wiz.line_ids.mapped('message'))
        self.assertEqual(wiz.created_move_ids.line_ids.filtered(lambda l: l.debit).date_maturity, due)

    def test_analytic_account_gets_full_distribution(self):
        plan = self.env['account.analytic.plan'].create({'name': 'Plan test import'})
        analytic = self.env['account.analytic.account'].create({
            'name': 'Analitica test import', 'code': 'TIMP1', 'plan_id': plan.id,
            'company_id': self.company.id})
        wiz = self.run_import([
            line('A', self.day, self.acc1.code, debit=10, analytic='TIMP1'),
            line('A', self.day, self.acc2.code, credit=10)])
        self.assertEqual(wiz.state, 'done', wiz.line_ids.mapped('message'))
        dist = wiz.created_move_ids.line_ids.filtered(lambda l: l.debit).analytic_distribution
        self.assertEqual(dist, {str(analytic.id): 100.0})

    def test_unknown_analytic_code(self):
        wiz = self.run_import([
            line('A', self.day, self.acc1.code, debit=10, analytic='NOPE'),
            line('A', self.day, self.acc2.code, credit=10)])
        self.assertEqual(wiz.state, 'error')
        self.assertIn('ANALYTIC_MISSING', self._codes(wiz))

    def test_analytic_of_another_company_is_rejected(self):
        other = self.env['res.company'].sudo().search([('id', '!=', self.company.id)], limit=1)
        if not other:
            self.skipTest('Only one company in this database')
        plan = self.env['account.analytic.plan'].sudo().create({'name': 'Plan otra', 'company_id': other.id})
        self.env['account.analytic.account'].sudo().create({
            'name': 'Otra', 'code': 'TIMP2', 'plan_id': plan.id, 'company_id': other.id})
        wiz = self.run_import([
            line('A', self.day, self.acc1.code, debit=10, analytic='TIMP2'),
            line('A', self.day, self.acc2.code, credit=10)])
        self.assertEqual(wiz.state, 'error')
        self.assertIn('ANALYTIC_MISSING', self._codes(wiz))
