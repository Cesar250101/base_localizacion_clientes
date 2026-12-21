# -*- coding: utf-8 -*-
"""Shared helpers for the journal entries import wizard tests (spec 001)."""
import base64
import io
from datetime import date

from odoo.tests.common import TransactionCase

try:
    import openpyxl
except ImportError:  # pragma: no cover
    openpyxl = None

HEADERS = [
    'Clave asiento', 'Fecha', 'Referencia', 'Notas', 'Código cuenta', 'Glosa',
    'RUT partner', 'Nombre partner', 'Debe', 'Haber', 'Moneda',
    'Monto en moneda', 'Vencimiento', 'Código analítico',
]


def build_xlsx(rows, headers=None, version=1, sheet_name='Entries'):
    """Return base64 of a workbook shaped like the template.

    `rows` is a list of 14-item lists (columns A-N). Missing trailing cells are
    padded with None.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    ws.append(headers or HEADERS)
    for row in rows:
        row = list(row) + [None] * (len(HEADERS) - len(row))
        ws.append(row)
    ins = wb.create_sheet('Instructions')
    ins['A1'] = 'Template version'
    ins['B1'] = version
    buf = io.BytesIO()
    wb.save(buf)
    return base64.b64encode(buf.getvalue())


def line(key, d, account, debit=None, credit=None, ref=None, notes=None, label=None,
         vat=None, pname=None, currency=None, amount_currency=None, maturity=None,
         analytic=None):
    """Build one row (columns A-N)."""
    return [key, d, ref, notes, account, label, vat, pname, debit, credit,
            currency, amount_currency, maturity, analytic]


class ImportJECommon(TransactionCase):
    """Fixtures on a company that already has a chart of accounts.

    Uses company 3 (the target of the feature) when it exists, otherwise the
    first company with a chart, so the suite also runs on a fresh database.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Company = cls.env['res.company']
        cls.company = Company.browse(3).exists()
        if not cls.company or not cls.company.chart_template_id:
            cls.company = Company.search([('chart_template_id', '!=', False)], limit=1)
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=[cls.company.id]))
        cls.env.user.company_ids |= cls.company
        cls.Account = cls.env['account.account'].with_company(cls.company)
        cls.accounts = cls.Account.search([
            ('company_id', '=', cls.company.id), ('deprecated', '=', False),
            ('internal_group', 'in', ('asset', 'liability', 'income', 'expense')),
            ('account_type', 'not in', ('asset_receivable', 'liability_payable')),
        ], limit=3)
        cls.acc1, cls.acc2, cls.acc3 = cls.accounts[0], cls.accounts[1], cls.accounts[2]
        cls.journal = cls.env['account.journal'].with_company(cls.company).search([
            ('company_id', '=', cls.company.id), ('type', '=', 'general')], limit=1)
        cls.day = date(2026, 6, 15)
        cls.company.write({'fiscalyear_lock_date': False, 'period_lock_date': False, 'tax_lock_date': False})

    def make_wizard(self, rows=None, journal=None, post=False, file_content=None, **kw):
        vals = {
            'company_id': self.company.id,
            'journal_id': (journal or self.journal).id,
            'post_after_import': post,
            'filename': 'import.xlsx',
        }
        if rows is not None or file_content is not None:
            vals['file'] = file_content or build_xlsx(rows)
        vals.update(kw)
        return self.env['import.journal.entries.wizard'].with_company(self.company).create(vals)

    def balanced(self, key, debit=1000, ref=None, d=None):
        """Two lines, balanced, on acc1/acc2."""
        d = d or self.day
        return [
            line(key, d, self.acc1.code, debit=debit, ref=ref, label='L1'),
            line(key, d, self.acc2.code, credit=debit, ref=ref, label='L2'),
        ]

    def run_import(self, rows, **kw):
        wiz = self.make_wizard(rows, **kw)
        wiz.action_import()
        return wiz

    def moves_count(self):
        return self.env['account.move'].with_company(self.company).search_count(
            [('company_id', '=', self.company.id)])
