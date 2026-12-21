# -*- coding: utf-8 -*-
"""Pure-Python tests of the import parser (spec 001, T005). No database needed."""
import datetime
import importlib.util
import pathlib
from decimal import Decimal

from odoo.tests.common import BaseCase, tagged

_PATH = pathlib.Path(__file__).resolve().parent.parent / 'wizard' / 'import_journal_entries_parser.py'
_SPEC = importlib.util.spec_from_file_location('import_je_parser_under_test', _PATH)
parser = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(parser)


@tagged('post_install', '-at_install', 'import_je')
class TestImportJEParser(BaseCase):

    # ----------------------------------------------------------- RUT --------
    def test_rut_normalization_formats_are_equal(self):
        for raw in ('76.086.428-5', '760864285', 'CL760864285', '76086428-5', ' 76.086.428-5 ', 'cl76086428-5'):
            self.assertEqual(parser.normalize_rut(raw), '760864285', raw)

    def test_rut_normalization_pads_and_handles_k(self):
        self.assertEqual(parser.normalize_rut('1-9'), '000000019')
        self.assertEqual(parser.normalize_rut('12.345.678-k'), '12345678K')

    def test_rut_normalization_without_digits(self):
        for raw in (None, '', '   ', 'abc', 'K'):
            self.assertEqual(parser.normalize_rut(raw), '', repr(raw))

    def test_rut_check_digit(self):
        self.assertTrue(parser.is_valid_rut('76.086.428-5'))
        self.assertTrue(parser.is_valid_rut('CL760864285'))
        self.assertFalse(parser.is_valid_rut('76.086.428-6'))
        self.assertFalse(parser.is_valid_rut('abc'))
        self.assertFalse(parser.is_valid_rut(''))

    def test_rut_check_digit_k(self):
        # 6.000.000-K is a classic valid RUT ending in K
        self.assertTrue(parser.is_valid_rut('6.000.000-K'))
        self.assertTrue(parser.is_valid_rut('6000000k'))

    def test_generic_ruts(self):
        for raw in ('55.555.555-5', '66.666.666-6', 'CL000000000', '0', 'CL555555555'):
            self.assertTrue(parser.is_generic_rut(raw), raw)
        self.assertFalse(parser.is_generic_rut('76.086.428-5'))

    def test_rut_variants_cover_stored_formats(self):
        variants = parser.rut_variants('76.086.428-5')
        for stored in ('CL760864285', '760864285', '76086428-5', '76.086.428-5'):
            self.assertIn(stored, variants)
        self.assertEqual(parser.rut_variants(''), set())

    def test_document_number_format(self):
        self.assertEqual(parser.format_document_number('760864285'), '76.086.428-5')
        self.assertEqual(parser.format_document_number('6000000K'), '06.000.000-K')

    # ------------------------------------------------------- headers --------
    def test_headers_match_exactly(self):
        ok, missing, extra = parser.check_headers(parser.HEADERS)
        self.assertTrue(ok)
        self.assertEqual((missing, extra), ([], []))

    def test_headers_match_case_and_accent_insensitive(self):
        headers = [h.upper().replace('Ó', 'O').replace('Í', 'I') for h in parser.HEADERS]
        ok, _missing, _extra = parser.check_headers(headers)
        self.assertTrue(ok)

    def test_headers_missing_extra_and_order(self):
        ok, missing, extra = parser.check_headers(parser.HEADERS[:-1])
        self.assertFalse(ok)
        self.assertEqual(missing, [parser.HEADERS[-1]])
        ok, missing, extra = parser.check_headers(parser.HEADERS + ['Número de asiento'])
        self.assertFalse(ok)
        self.assertEqual(extra, ['numero de asiento'])
        swapped = list(parser.HEADERS)
        swapped[0], swapped[1] = swapped[1], swapped[0]
        ok, missing, extra = parser.check_headers(swapped)
        self.assertFalse(ok)
        self.assertEqual((missing, extra), ([], []))

    # --------------------------------------------------------- cells --------
    def test_decimal_parsing(self):
        self.assertEqual(parser.parse_decimal(1500), Decimal('1500'))
        self.assertEqual(parser.parse_decimal(1500.5), Decimal('1500.5'))
        self.assertEqual(parser.parse_decimal('1500.50'), Decimal('1500.50'))
        self.assertEqual(parser.parse_decimal('-3'), Decimal('-3'))
        self.assertIsNone(parser.parse_decimal(None))
        self.assertIsNone(parser.parse_decimal('  '))

    def test_decimal_rejects_text(self):
        for raw in ('1.500,00', '$ 1500', 'abc', '1,5', '1 500', True):
            with self.assertRaises(parser.CellError, msg=repr(raw)) as ctx:
                parser.parse_decimal(raw)
            self.assertEqual(ctx.exception.code, 'NUMBER')

    def test_date_parsing(self):
        d = datetime.date(2026, 6, 15)
        self.assertEqual(parser.parse_date(d), d)
        self.assertEqual(parser.parse_date(datetime.datetime(2026, 6, 15, 13, 0)), d)
        self.assertEqual(parser.parse_date('2026-06-15'), d)
        self.assertIsNone(parser.parse_date(None))

    def test_date_rejects_other_text(self):
        for raw in ('15/06/2026', '2026-6-15', '2026-13-40', 'hoy'):
            with self.assertRaises(parser.CellError, msg=raw) as ctx:
                parser.parse_date(raw)
            self.assertEqual(ctx.exception.code, 'DATE')

    # ---------------------------------------------------------- rows --------
    def _row(self, key='A', d='2026-06-15', account='110101', debit=100, credit=None, ref=None, notes=None):
        return [key, d, ref, notes, account, None, None, None, debit, credit]

    def test_blank_rows_are_skipped_and_rows_numbered(self):
        rows = [self._row(), [None] * 14, ['  '] * 14, self._row(key='B')]
        parsed = parser.parse_rows(rows, first_row=2)
        self.assertEqual([r.sheet_row for r in parsed], [2, 5])
        self.assertEqual(parsed[0].debit, Decimal('100'))

    def test_row_cell_errors_are_collected(self):
        row = self._row(d='15/06/2026', debit='1.500,00')
        parsed = parser.parse_rows([row])[0]
        codes = {(col, code) for col, _raw, code in parsed.errors}
        self.assertIn(('Fecha', 'DATE'), codes)
        self.assertIn(('Debe', 'NUMBER'), codes)

    def test_required_cells(self):
        row = [None, None, None, None, None, None, None, None, 100, None]
        parsed = parser.parse_rows([row])[0]
        required = {col for col, _raw, code in parsed.errors if code == 'REQUIRED'}
        self.assertEqual(required, {'Clave asiento', 'Fecha', 'Código cuenta'})

    def test_debit_or_credit_required(self):
        parsed = parser.parse_rows([self._row(debit=None, credit=None)])[0]
        self.assertIn(('Debe', '', 'REQUIRED'), parsed.errors)
        ok = parser.parse_rows([self._row(debit=None, credit=50)])[0]
        self.assertEqual(ok.errors, [])

    def test_text_cells_are_trimmed(self):
        parsed = parser.parse_rows([self._row(key='  K1 ', account=' 110101 ')])[0]
        self.assertEqual((parsed.entry_key, parsed.account_code), ('K1', '110101'))

    def test_integer_valued_float_cells_become_clean_text(self):
        parsed = parser.parse_rows([self._row(account=110101.0)])[0]
        self.assertEqual(parsed.account_code, '110101')

    # ------------------------------------------------------ grouping --------
    def test_grouping_by_key_including_non_contiguous_rows(self):
        rows = parser.parse_rows([
            self._row(key='A'), self._row(key='B'), self._row(key='A', debit=None, credit=100),
        ])
        entries = parser.group_entries(rows)
        self.assertEqual(list(entries), ['A', 'B'])
        self.assertEqual([r.sheet_row for r in entries['A'].rows], [2, 4])

    def test_grouping_detects_date_and_ref_mismatch(self):
        rows = parser.parse_rows([
            self._row(key='A', ref='R1'),
            self._row(key='A', d='2026-06-16', ref='R1'),
            self._row(key='A', ref='R2'),
        ])
        plan = parser.group_entries(rows)['A']
        self.assertEqual(plan.mismatch_rows, [3, 4])
        self.assertEqual(plan.ref, 'R1')

    def test_grouping_takes_first_notes(self):
        rows = parser.parse_rows([self._row(key='A'), self._row(key='A', notes='nota')])
        self.assertEqual(parser.group_entries(rows)['A'].narration, 'nota')

    # ---------------------------------------------------------- limits ------
    def test_limits(self):
        self.assertIsNone(parser.check_limits(1024, 5000))
        self.assertEqual(parser.check_limits(parser.MAX_FILE_BYTES + 1, 10), 'FILE_SIZE')
        self.assertEqual(parser.check_limits(1024, 5001), 'FILE_ROWS')
