# -*- coding: utf-8 -*-
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install', 'base_localizacion_clientes')
class TestCompanyDeactivateSql(TransactionCase):
    """action_desactivar_compania_sql: UPDATE directo, solo base.group_system."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env.ref('base.user_admin')
        cls.company = cls.env['res.company'].create({'name': 'Compañía a desactivar'})
        cls.plain_user = cls.env['res.users'].create({
            'name': 'Usuario sin ajustes',
            'login': 'sin_ajustes_deactivate_sql',
            'groups_id': [(6, 0, [cls.env.ref('base.group_user').id])],
        })

    def _sql_active(self, company):
        self.env.cr.execute("SELECT active FROM res_company WHERE id = %s", (company.id,))
        return self.env.cr.fetchone()[0]

    def test_admin_deactivates_company(self):
        company = self.company.with_user(self.admin)
        self.assertTrue(self._sql_active(company))
        company.action_desactivar_compania_sql()
        self.assertFalse(self._sql_active(company))
        self.assertFalse(self.env['res.company'].browse(company.id).active)

    def test_admin_reactivates_company(self):
        company = self.company.with_user(self.admin)
        company.action_desactivar_compania_sql()
        self.assertFalse(self._sql_active(company))
        company.action_activar_compania_sql()
        self.assertTrue(self._sql_active(company))
        self.assertTrue(self.env['res.company'].browse(company.id).active)

    def test_active_company_of_session_is_rejected(self):
        company = self.env.company.with_user(self.admin)
        with self.assertRaises(UserError):
            company.action_desactivar_compania_sql()
        self.assertTrue(self._sql_active(company))

    def test_non_admin_is_rejected(self):
        company = self.company.with_user(self.plain_user)
        with self.assertRaises(AccessError):
            company.action_desactivar_compania_sql()
        self.assertTrue(self._sql_active(self.company))
        with self.assertRaises(AccessError):
            company.action_activar_compania_sql()
