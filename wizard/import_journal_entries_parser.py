# -*- coding: utf-8 -*-
"""Pure-Python helpers of the journal entries import wizard (spec 001).

No Odoo imports on purpose: everything here is testable without a database.
Contract: specs/001-.../contracts/template-format.md
"""
import datetime
import re
import unicodedata
from collections import OrderedDict
from decimal import Decimal, InvalidOperation

TEMPLATE_VERSION = 1
SUPPORTED_VERSIONS = (1,)
MAX_ROWS = 5000
MAX_FILE_BYTES = 10 * 1024 * 1024

HEADERS = [
    'Clave asiento', 'Fecha', 'Referencia', 'Notas', 'Código cuenta', 'Glosa',
    'RUT partner', 'Nombre partner', 'Debe', 'Haber', 'Moneda',
    'Monto en moneda', 'Vencimiento', 'Código analítico',
]
COLUMN_KEYS = [
    'entry_key', 'date', 'ref', 'narration', 'account_code', 'label',
    'partner_vat', 'partner_name', 'debit', 'credit', 'currency_code',
    'amount_currency', 'date_maturity', 'analytic_code',
]
REQUIRED_KEYS = ('entry_key', 'date', 'account_code')
GENERIC_RUTS = ('555555555', '666666666', '000000000')


def normalize_text(value):
    """Lower-case, accent-free, single-spaced text (used for headers and names)."""
    if value is None:
        return ''
    text = unicodedata.normalize('NFKD', str(value))
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', text).strip().casefold()


# ---------------------------------------------------------------- RUT -------

def normalize_rut(value):
    """`76.086.428-5`, `760864285`, `CL760864285` -> `760864285` (9 chars, upper).

    Returns '' when the value has no digit.
    """
    if value is None:
        return ''
    text = str(value).strip().upper()
    if text.startswith('CL'):
        text = text[2:]
    text = re.sub(r'[^0-9K]', '', text)
    if not re.search(r'\d', text):
        return ''
    return text.zfill(9)


def is_valid_rut(value):
    """Check digit rule used by l10n_cl_fe (`check_vat_cl`)."""
    rut = normalize_rut(value)
    if len(rut) != 9 or not re.fullmatch(r'\d{8}[0-9K]', rut):
        return False
    body, dv = rut[:-1], rut[-1]
    factors = list(range(2, 8)) + [2, 3]
    total = sum(int(d) * f for d, f in zip(body[::-1], factors))
    return '0123456789K0'[11 - (total % 11)] == dv


def is_generic_rut(value):
    """Placeholder RUTs shared by many contacts (treated as 'no tax ID')."""
    return normalize_rut(value) in GENERIC_RUTS


def format_document_number(value):
    """`760864285` -> `76.086.428-5` (the format l10n_cl_fe stores)."""
    rut = normalize_rut(value)
    return '{}.{}.{}-{}'.format(rut[0:2], rut[2:5], rut[5:8], rut[-1])


def rut_variants(value):
    """Spellings under which a RUT is stored in `vat` / `document_number`."""
    rut = normalize_rut(value)
    if not rut:
        return set()
    body, dv = rut[:-1], rut[-1]
    short = body.lstrip('0') or '0'
    dotted = format_document_number(rut)
    variants = {'CL' + rut, rut, '%s-%s' % (body, dv), '%s%s' % (short, dv),
                '%s-%s' % (short, dv), dotted, dotted.lstrip('0')}
    return {v for v in variants if v}


# ------------------------------------------------------------ cell parsing --

class CellError(ValueError):
    """A cell that cannot be read; `code` is a message code of the UI contract."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def is_blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def clean_text(value):
    if is_blank(value):
        return ''
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def parse_decimal(value):
    """Number cell -> Decimal, None when blank. Text only if plain `1500.50`."""
    if is_blank(value):
        return None
    if isinstance(value, bool):
        raise CellError('NUMBER')
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    text = str(value).strip()
    if not re.fullmatch(r'-?\d+(\.\d+)?', text):
        raise CellError('NUMBER')
    try:
        return Decimal(text)
    except InvalidOperation:
        raise CellError('NUMBER')


def parse_date(value):
    """Date cell -> date, None when blank. Text only as YYYY-MM-DD."""
    if is_blank(value):
        return None
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    text = str(value).strip()
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', text):
        raise CellError('DATE')
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise CellError('DATE')


# ------------------------------------------------------------------ file ----

def check_limits(size_bytes=None, row_count=None):
    """Return 'FILE_SIZE' / 'FILE_ROWS' when a limit is exceeded, else None."""
    if size_bytes is not None and size_bytes > MAX_FILE_BYTES:
        return 'FILE_SIZE'
    if row_count is not None and row_count > MAX_ROWS:
        return 'FILE_ROWS'
    return None


def check_headers(headers):
    """Compare the sheet's first row with the contract.

    Returns (ok, missing, extra). Order matters: same names in another order is
    not ok (missing/extra stay empty, the caller reports the order problem).
    """
    found = [normalize_text(h) for h in headers]
    while found and not found[-1]:
        found.pop()
    expected = [normalize_text(h) for h in HEADERS]
    missing = [h for h, n in zip(HEADERS, expected) if n not in found]
    extra = [h for h in found if h and h not in expected]
    return found == expected, missing, extra


class ParsedRow(object):
    """One non-empty data row, typed. `errors` holds (column_header, raw, code)."""

    def __init__(self, sheet_row):
        self.sheet_row = sheet_row
        self.errors = []
        for key in COLUMN_KEYS:
            setattr(self, key, None)

    def values(self):
        return {key: getattr(self, key) for key in COLUMN_KEYS}


def parse_rows(rows, first_row=2):
    """`rows` yields tuples of raw cells (columns A-N). Blank rows are skipped.

    Returns the list of ParsedRow. Cell-level problems go to `row.errors`
    (codes REQUIRED / DATE / NUMBER); structural validation is the caller's.
    """
    parsed = []
    for offset, raw in enumerate(rows):
        raw = list(raw)[:len(COLUMN_KEYS)]
        raw += [None] * (len(COLUMN_KEYS) - len(raw))
        if all(is_blank(c) for c in raw):
            continue
        row = ParsedRow(first_row + offset)
        for index, key in enumerate(COLUMN_KEYS):
            cell, header = raw[index], HEADERS[index]
            try:
                if key in ('date', 'date_maturity'):
                    setattr(row, key, parse_date(cell))
                elif key in ('debit', 'credit', 'amount_currency'):
                    setattr(row, key, parse_decimal(cell))
                else:
                    setattr(row, key, clean_text(cell))
            except CellError as exc:
                row.errors.append((header, '' if cell is None else str(cell), exc.code))
        for key in REQUIRED_KEYS:
            value = getattr(row, key)
            header = HEADERS[COLUMN_KEYS.index(key)]
            already = any(e[0] == header for e in row.errors)
            if not already and (value is None or value == ''):
                row.errors.append((header, '', 'REQUIRED'))
        if row.debit is None and row.credit is None and not any(
                e[0] in ('Debe', 'Haber') for e in row.errors):
            row.errors.append(('Debe', '', 'REQUIRED'))
        parsed.append(row)
    return parsed


class EntryPlan(object):
    """Rows sharing an Entry Key, plus the header values of the entry."""

    def __init__(self, entry_key):
        self.entry_key = entry_key
        self.rows = []
        self.date = None
        self.ref = ''
        self.narration = ''
        self.mismatch_rows = []

    def add(self, row):
        if not self.rows:
            self.date, self.ref = row.date, row.ref or ''
        elif (row.date, row.ref or '') != (self.date, self.ref):
            self.mismatch_rows.append(row.sheet_row)
        if not self.narration and row.narration:
            self.narration = row.narration
        self.rows.append(row)


def group_entries(rows):
    """Group ParsedRows by Entry Key (non-contiguous rows join the same entry)."""
    entries = OrderedDict()
    for row in rows:
        if not row.entry_key:
            continue
        entries.setdefault(row.entry_key, EntryPlan(row.entry_key)).add(row)
    return entries
