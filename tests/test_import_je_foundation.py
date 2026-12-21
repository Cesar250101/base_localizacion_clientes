# -*- coding: utf-8 -*-
"""Models, menu, access rights and view of the import wizard (spec 001, T006/T049)."""
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import tagged

from .import_je_common import ImportJECommon


@tagged('post_install', '-at_install', 'import_je')
class TestImportJEFoundation(ImportJECommon):

    def _user(self, login, groups, companies=None):
        companies = companies or self.company
        return self.env['res.users'].with_context(no_reset_password=True).create({
            'name': login, 'login': login, 'email': login + '@example.com',
            'company_id': companies[0].id, 'company_ids': [(6, 0, companies.ids)],
            'groups_id': [(6, 0, [self.env.ref(g).id for g in groups])],
        })

    def test_models_exist_with_company_default_readonly(self):
        wizard = self.env['import.journal.entries.wizard'].with_company(self.company).create(
            {'journal_id': self.journal.id})
        self.assertEqual(wizard.company_id, self.company)
        self.assertEqual(wizard.state, 'draft')
        self.assertFalse(wizard.post_after_import)
        field = self.env['import.journal.entries.wizard']._fields['company_id']
        self.assertTrue(field.readonly)
        self.assertIn('import.journal.entries.wizard.line', self.env)

    def test_menu_under_journals_section_for_accountants(self):
        menu = self.env.ref('base_localizacion_clientes.menu_import_journal_entries')
        self.assertEqual(menu.parent_id, self.env.ref('account.menu_finance_entries_accounting_miscellaneous'))
        self.assertIn(self.env.ref('account.group_account_user'), menu.groups_id)
        self.assertEqual(menu.action.res_model, 'import.journal.entries.wizard')

    def test_plain_user_has_no_access(self):
        user = self._user('je_plain', ['base.group_user'])
        model = self.env['import.journal.entries.wizard'].with_user(user)
        self.assertFalse(model.check_access_rights('read', raise_exception=False))
        self.assertFalse(model.check_access_rights('create', raise_exception=False))

    def test_accountant_has_access(self):
        user = self._user('je_acc', ['base.group_user', 'account.group_account_user'])
        model = self.env['import.journal.entries.wizard'].with_user(user)
        self.assertTrue(model.check_access_rights('create', raise_exception=False))
        self.assertTrue(model.check_access_rights('read', raise_exception=False))

    def test_accountant_without_company_access_cannot_import(self):
        """FR-032: rights of the user apply (no sudo on entries)."""
        other = self.env['res.company'].search([('id', '!=', self.company.id)], limit=1)
        if not other:
            self.skipTest('needs a second company')
        user = self._user('je_other', ['base.group_user', 'account.group_account_user'], companies=other)
        wizard = self.env['import.journal.entries.wizard'].with_user(user).with_company(other)
        with self.assertRaises(UserError):  # AccessError is a UserError
            wizard.create({'journal_id': self.journal.id, 'filename': 'x.xlsx'}).action_import()

    def test_form_view_loads_in_each_state(self):
        wizard = self.env['import.journal.entries.wizard'].with_company(self.company).create(
            {'journal_id': self.journal.id})
        view = wizard.get_view(self.env.ref('base_localizacion_clientes.view_import_journal_entries_wizard_form').id)
        for label in ('Descargar plantilla', 'Importar', 'Ver asientos', 'Descargar errores', 'Cerrar'):
            self.assertIn(label, view['arch'])
        for state in ('draft', 'error', 'done'):
            wizard.state = state
            self.assertEqual(wizard.state, state)
