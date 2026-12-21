# -*- coding: utf-8 -*-
"""Happy path, posting and double-click guard (spec 001, T014-T016)."""
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import tagged

from .import_je_common import ImportJECommon, line


@tagged('post_install', '-at_install', 'import_je')
class TestImportJEImport(ImportJECommon):

    def test_valid_file_creates_draft_entries_in_the_selected_journal(self):
        before = self.moves_count()
        rows = self.balanced('A', 1000, ref='REF-A') + [
            line('B', self.day, self.acc1.code, debit=500, ref='REF-B', notes='nota B', label='B1'),
            line('B', self.day, self.acc2.code, credit=200, ref='REF-B', label='B2'),
            line('B', self.day, self.acc3.code, credit=300, ref='REF-B', label='B3'),
        ]
        wiz = self.run_import(rows)
        self.assertEqual(wiz.state, 'done', wiz.line_ids.mapped('message'))
        self.assertEqual((wiz.entries_created, wiz.items_created), (2, 5))
        self.assertEqual(self.moves_count(), before + 2)
        for move in wiz.created_move_ids:
            self.assertEqual(move.move_type, 'entry')
            self.assertEqual(move.state, 'draft')
            self.assertEqual(move.journal_id, self.journal)
            self.assertEqual(move.company_id, self.company)
            self.assertEqual(move.date, self.day)
        first = wiz.created_move_ids.filtered(lambda m: m.ref == 'REF-A')
        second = wiz.created_move_ids.filtered(lambda m: m.ref == 'REF-B')
        self.assertEqual(sorted(first.line_ids.mapped('debit')), [0.0, 1000.0])
        self.assertEqual(sum(second.line_ids.mapped('credit')), 500.0)
        self.assertIn('nota B', second.narration or '')
        self.assertEqual(set(second.line_ids.mapped('name')), {'B1', 'B2', 'B3'})

    def test_origin_note_is_recorded_on_every_entry(self):
        wiz = self.run_import(self.balanced('A') + self.balanced('B'), filename='mi_archivo.xlsx')
        self.assertEqual(wiz.state, 'done', wiz.line_ids.mapped('message'))
        for move in wiz.created_move_ids:
            self.assertTrue(any('mi_archivo.xlsx' in (m.body or '') for m in move.message_ids))

    def test_post_after_import_posts_the_entries(self):
        wiz = self.run_import(self.balanced('A') + self.balanced('B'), post=True)
        self.assertEqual(wiz.state, 'done', wiz.line_ids.mapped('message'))
        self.assertTrue(wiz.posted)
        self.assertEqual(set(wiz.created_move_ids.mapped('state')), {'posted'})

    def test_draft_when_post_is_not_ticked(self):
        wiz = self.run_import(self.balanced('A'))
        self.assertEqual(wiz.created_move_ids.state, 'draft')
        self.assertFalse(wiz.posted)

    def test_second_import_on_a_done_wizard_creates_nothing(self):
        wiz = self.run_import(self.balanced('A'))
        count = self.moves_count()
        with self.assertRaises(UserError):
            wiz.action_import()
        self.assertEqual(self.moves_count(), count)

    def test_result_action_opens_the_created_entries(self):
        wiz = self.run_import(self.balanced('A') + self.balanced('B'))
        action = wiz.action_view_moves()
        self.assertEqual(action['res_model'], 'account.move')
        self.assertIn(str(wiz.created_move_ids.ids[0]), str(action))

    def test_retry_after_error_is_allowed(self):
        wiz = self.make_wizard([line('A', self.day, 'NO-SUCH', debit=10),
                                line('A', self.day, self.acc1.code, credit=10)])
        wiz.action_import()
        self.assertEqual(wiz.state, 'error')
        wiz.file = self.make_wizard(self.balanced('A')).file
        wiz.action_import()
        self.assertEqual(wiz.state, 'done', wiz.line_ids.mapped('message'))
        self.assertFalse(wiz.line_ids.filtered(lambda l: l.severity == 'error'))

    def test_creation_failure_rolls_everything_back(self):
        before = self.moves_count()
        wiz = self.make_wizard(self.balanced('A') + self.balanced('B'), post=True)
        with patch('odoo.addons.account.models.account_move.AccountMove.action_post',
                   side_effect=UserError('boom')):
            wiz.action_import()
        self.assertEqual(wiz.state, 'error')
        self.assertEqual(self.moves_count(), before)
        self.assertIn('CREATE_FAILED', wiz.line_ids.mapped('code'))
