# -*- coding: utf-8 -*-
"""Journal entries import wizard (spec 001-base_localizacion_clientes-import-journal-entries).

Flow of `action_import`:
  1. read and parse the uploaded `.xlsx` (pure helpers in the parser module);
  2. validate EVERYTHING in memory, collecting errors and warnings;
  3. if there is any error nothing is written (state `error` + report);
  4. otherwise create contacts and entries inside ONE savepoint (all or nothing).
"""
import base64
import io
import logging
from collections import OrderedDict, namedtuple
from datetime import timedelta

import psycopg2

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from . import import_journal_entries_parser as parser
from . import import_journal_entries_template as template

try:
    import openpyxl
except ImportError:  # pragma: no cover
    openpyxl = None

_logger = logging.getLogger(__name__)

MAX_SHOWN = 200

# Message catalogue (contracts/wizard-ui.md). `{}` are positional values.
MESSAGES = {
    'FILE_TYPE': 'El archivo debe ser un Excel .xlsx',
    'FILE_SIZE': 'El archivo supera el máximo de 10 MB',
    'FILE_ROWS': 'El archivo supera el máximo de 5.000 filas de datos',
    'FILE_VERSION': 'Plantilla desactualizada, descargue una nueva',
    'HEADERS': 'Las columnas no coinciden con la plantilla ({})',
    'REQUIRED': 'Campo obligatorio vacío',
    'DATE': 'Fecha inválida: use AAAA-MM-DD',
    'NUMBER': 'Número inválido',
    'AMOUNT_SIDE': 'Debe y Haber no pueden ser ambos mayores que cero, ni ambos cero, ni negativos',
    'ENTRY_MISMATCH': 'Las filas de la clave {} tienen fecha o referencia distinta (filas {})',
    'ENTRY_LINES': 'El asiento {} tiene menos de dos líneas',
    'UNBALANCED': 'El asiento {} no cuadra: debe {} haber {}',
    'ACCOUNT_MISSING': 'La cuenta {} no existe en esta compañía',
    'ACCOUNT_AMBIGUOUS': 'El código de cuenta {} está repetido',
    'ACCOUNT_DEPRECATED': 'La cuenta {} está obsoleta',
    'ACCOUNT_JOURNAL': 'La cuenta {} no está permitida en el diario {}',
    'ACCOUNT_CURRENCY': 'La cuenta {} exige la moneda {}',
    'OFF_BALANCE': 'Las cuentas fuera de balance no se pueden mezclar con otras en el asiento {}',
    'CURRENCY_MISSING': 'La moneda {} no existe o no está activa',
    'CURRENCY_AMOUNT': 'Falta el monto en moneda, o su signo no coincide con debe/haber',
    'LOCK_DATE': 'La fecha {} está en un período cerrado (cierre hasta {})',
    'DUE_DATE': 'El vencimiento no puede ser anterior a la fecha del asiento',
    'RUT_INVALID': 'RUT inválido: {}',
    'PARTNER_NAME_AMBIGUOUS': 'El nombre {} coincide con varios contactos',
    'PARTNER_NOT_FOUND': 'No existe un contacto con RUT {} y no se indicó nombre para crearlo',
    'ANALYTIC_MISSING': 'La cuenta analítica {} no existe o está repetida',
    'JOURNAL_COMPANY': 'El diario no pertenece a la compañía activa',
    'CREATE_FAILED': 'Odoo rechazó el asiento {}: {} (no se creó ningún registro)',
    'PARTNER_MISSING': 'La cuenta por cobrar/pagar {} no tiene partner',
    'PARTNER_NAME_DIFF': 'El RUT {} ya existe como "{}"; se usará ese contacto',
    'PARTNER_DUPLICATE': 'El RUT {} coincide con varios contactos; se usó el más antiguo ({}) y no se usaron: {}',
    'ENTRY_REPEATED': 'Ya existe un asiento en este diario con la misma fecha y referencia ({}): {}; '
                      '¿es una importación repetida?',
    'DATE_FAR': 'Fecha {} muy lejana a hoy (más de 10 años)',
}

Issue = namedtuple('Issue', 'severity code sheet_row column value message entry_key')


class _Issues(object):
    def __init__(self):
        self.items = []

    def error(self, code, row=0, column='', value='', *args, entry_key=''):
        self.items.append(Issue('error', code, row, column, value, MESSAGES[code].format(*args), entry_key))

    def warning(self, code, row=0, column='', value='', *args, entry_key=''):
        self.items.append(Issue('warning', code, row, column, value, MESSAGES[code].format(*args), entry_key))

    @property
    def errors(self):
        return [i for i in self.items if i.severity == 'error']

    @property
    def warnings(self):
        return [i for i in self.items if i.severity == 'warning']


class ImportJournalEntriesWizard(models.TransientModel):
    _name = 'import.journal.entries.wizard'
    _description = 'Importar asientos contables desde Excel'

    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, readonly=True,
        default=lambda self: self.env.company)
    journal_id = fields.Many2one(
        'account.journal', string='Diario', required=True,
        domain="[('company_id', '=', company_id)]")
    post_after_import = fields.Boolean(string='Publicar asientos al importar', default=False)
    file = fields.Binary(string='Archivo Excel', attachment=False)
    filename = fields.Char(string='Nombre del archivo')
    template_file = fields.Binary(string='Plantilla', attachment=False)
    template_filename = fields.Char()
    state = fields.Selection(
        [('draft', 'Borrador'), ('done', 'Importado'), ('error', 'Con errores')],
        default='draft', required=True)
    line_ids = fields.One2many('import.journal.entries.wizard.line', 'wizard_id', string='Observaciones')
    error_count = fields.Integer(readonly=True)
    warning_count = fields.Integer(readonly=True)
    error_file = fields.Binary(string='Errores', attachment=False)
    error_filename = fields.Char()
    entries_created = fields.Integer(readonly=True)
    items_created = fields.Integer(readonly=True)
    contacts_created = fields.Integer(readonly=True)
    contacts_linked = fields.Integer(readonly=True)
    created_move_ids = fields.Many2many(
        'account.move', 'import_je_wizard_move_rel', 'wizard_id', 'move_id', string='Asientos creados')
    posted = fields.Boolean(readonly=True)

    # ------------------------------------------------------------------ UI --
    @api.onchange('file')
    def _onchange_file(self):
        """A new file starts a new import: clear the previous report."""
        self.line_ids = [(5, 0, 0)]
        self.state = 'draft'
        self.error_count = self.warning_count = 0
        self.error_file = False

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def _require_openpyxl(self):
        if openpyxl is None:
            raise UserError(_('Instale la librería openpyxl: pip install openpyxl'))

    def action_download_template(self):
        self.ensure_one()
        self._require_openpyxl()
        company = self.env.company
        accounts = self.env['account.account'].search(
            [('company_id', '=', company.id), ('deprecated', '=', False)], order='code')
        currencies = self.env['res.currency'].search([('active', '=', True)], order='name')
        content = template.build_template(
            [(a.code, a.name) for a in accounts], [c.name for c in currencies])
        self.write({
            'template_file': base64.b64encode(content),
            'template_filename': 'plantilla_importar_asientos.xlsx',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/?model=%s&id=%s&field=template_file&filename_field=template_filename&download=true'
                   % (self._name, self.id),
            'target': 'self',
        }

    def action_download_errors(self):
        self.ensure_one()
        if not self.error_file:
            raise UserError(_('No hay errores para descargar.'))
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/?model=%s&id=%s&field=error_file&filename_field=error_filename&download=true'
                   % (self._name, self.id),
            'target': 'self',
        }

    def action_view_moves(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Asientos importados'),
            'res_model': 'account.move',
            'domain': [('id', 'in', self.created_move_ids.ids)],
            'views': [(False, 'tree'), (False, 'form')],
            'context': {'default_move_type': 'entry'},
        }

    # ---------------------------------------------------------------- run ---
    def action_import(self):
        self.ensure_one()
        self._require_openpyxl()
        self._lock_row()
        if self.state == 'done':
            raise UserError(_('Esta importación ya fue procesada. Cierre el asistente y abra uno nuevo.'))
        if not self.file:
            raise UserError(_('Seleccione un archivo Excel.'))
        company = self.env.company
        if self.company_id != company:
            self.company_id = company
        self.line_ids.unlink()

        issues = _Issues()
        plan = self._build_plan(company, issues)
        if issues.errors:
            self._store_issues(issues, state='error')
            return self._reopen()

        try:
            with self.env.cr.savepoint():
                result = self._create_records(company, plan)
        except (UserError, ValidationError, AccessError, psycopg2.Error) as exc:
            key = getattr(exc, '_import_je_key', '')
            text = exc.args[0] if exc.args and isinstance(exc.args[0], str) else str(exc)
            issues.error('CREATE_FAILED', 0, '', '', key or '-', text, entry_key=key)
            self._store_issues(issues, state='error')
            return self._reopen()
        self._store_issues(issues, state='done', result=result)
        return self._reopen()

    def _lock_row(self):
        """Serialise concurrent clicks on the same wizard (double-click guard)."""
        self.flush_recordset()
        try:
            with self.env.cr.savepoint():
                self.env.cr.execute(
                    'SELECT id FROM import_journal_entries_wizard WHERE id = %s FOR UPDATE NOWAIT', [self.id])
        except psycopg2.OperationalError:
            raise UserError(_('La importación ya está en curso.'))
        self.invalidate_recordset(['state'])

    def _store_issues(self, issues, state, result=None):
        errors, warnings = issues.errors, issues.warnings
        shown = errors[:MAX_SHOWN] + warnings[:MAX_SHOWN]
        vals = {
            'state': state,
            'error_count': len(errors),
            'warning_count': len(warnings),
            'line_ids': [(0, 0, {
                'severity': i.severity, 'code': i.code, 'sheet_row': i.sheet_row, 'column': i.column,
                'value': '' if i.value is None else str(i.value), 'message': i.message, 'entry_key': i.entry_key,
            }) for i in shown],
        }
        if errors:
            content = template.build_error_report(
                [(i.severity, i.sheet_row, i.column, i.value, i.message) for i in errors + warnings])
            vals.update(error_file=base64.b64encode(content), error_filename='errores_importacion.xlsx')
        else:
            vals.update(error_file=False)
        if result:
            vals.update(result)
        self.write(vals)

    # ------------------------------------------------------------- reading --
    def _read_rows(self, issues):
        """Return (parsed_rows) or None when the file cannot be processed."""
        raw = base64.b64decode(self.file or b'')
        code = parser.check_limits(size_bytes=len(raw))
        if code:
            issues.error(code)
            return None
        if not raw.startswith(b'PK'):
            issues.error('FILE_TYPE')
            return None
        try:
            workbook = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        except Exception:  # corrupt / protected / not a workbook
            issues.error('FILE_TYPE')
            return None
        if 'Entries' not in workbook.sheetnames:
            issues.error('HEADERS', 0, '', '', 'falta la hoja Entries')
            return None
        version = None
        if 'Instructions' in workbook.sheetnames:
            try:
                version = int(workbook['Instructions']['B1'].value)
            except (TypeError, ValueError):
                version = None
        if version not in parser.SUPPORTED_VERSIONS:
            issues.error('FILE_VERSION')
            return None
        sheet_rows = list(workbook['Entries'].iter_rows(values_only=True))
        if not sheet_rows:
            issues.error('HEADERS', 0, '', '', 'hoja vacía')
            return None
        ok, missing, extra = parser.check_headers(sheet_rows[0])
        if not ok:
            detail = []
            if missing:
                detail.append('falta: %s' % ', '.join(missing))
            if extra:
                detail.append('sobra: %s' % ', '.join(extra))
            issues.error('HEADERS', 1, '', '', '; '.join(detail) or 'orden de columnas distinto')
            return None
        rows = parser.parse_rows(sheet_rows[1:], first_row=2)
        code = parser.check_limits(row_count=len(rows))
        if code:
            issues.error(code)
            return None
        return rows

    # ---------------------------------------------------------- validation --
    def _build_plan(self, company, issues):
        """Validate the file. Returns the creation plan (no database writes)."""
        rows = self._read_rows(issues)
        if rows is None:
            return None
        if not rows:
            issues.error('HEADERS', 0, '', '', 'el archivo no tiene filas de datos')
            return None
        for row in rows:
            for column, raw, code in row.errors:
                issues.error(code, row.sheet_row, column, raw)
        entries = parser.group_entries([r for r in rows if r.entry_key])

        journal = self.journal_id
        if journal.company_id != company:
            issues.error('JOURNAL_COMPANY')
        ctx = self._load_masters(company, rows)
        today = fields.Date.context_today(self)
        lock_date = company._get_user_fiscal_lock_date()

        for entry in entries.values():
            self._validate_entry(company, journal, entry, ctx, issues, today, lock_date)
        self._warn_repeated(company, journal, entries, issues)
        partners = self._resolve_partners(company, rows, issues)
        for entry in entries.values():
            for row in entry.rows:
                self._warn_missing_partner(row, ctx, partners, issues)
        if issues.errors:
            return None
        return {'entries': entries, 'ctx': ctx, 'partners': partners}

    def _load_masters(self, company, rows):
        Account = self.env['account.account']
        codes = {r.account_code for r in rows if r.account_code}
        accounts = OrderedDict()
        if codes:
            for account in Account.search([('company_id', '=', company.id), ('code', 'in', list(codes))]):
                accounts.setdefault(account.code, self.env['account.account'])
                accounts[account.code] |= account
        currency_codes = {r.currency_code for r in rows if r.currency_code}
        currencies = {}
        if currency_codes:
            for cur in self.env['res.currency'].search([('name', 'in', list(currency_codes)), ('active', '=', True)]):
                currencies[cur.name] = cur
        analytic_codes = {r.analytic_code for r in rows if r.analytic_code}
        analytics = {}
        if analytic_codes:
            found = self.env['account.analytic.account'].search(
                [('code', 'in', list(analytic_codes)), ('company_id', 'in', [False, company.id])])
            for acc in found:
                analytics.setdefault(acc.code, self.env['account.analytic.account'])
                analytics[acc.code] |= acc
        return {'accounts': accounts, 'currencies': currencies, 'analytics': analytics}

    def _validate_entry(self, company, journal, entry, ctx, issues, today, lock_date):
        first_row = entry.rows[0].sheet_row
        key = entry.entry_key
        if entry.mismatch_rows:
            issues.error('ENTRY_MISMATCH', first_row, 'Fecha / Referencia', key, key,
                         ', '.join(str(r) for r in entry.mismatch_rows), entry_key=key)
        if len(entry.rows) < 2:
            issues.error('ENTRY_LINES', first_row, 'Clave asiento', key, key, entry_key=key)
        if entry.date:
            if entry.date <= lock_date:
                issues.error('LOCK_DATE', first_row, 'Fecha', entry.date, entry.date, lock_date, entry_key=key)
            if abs((entry.date - today).days) > 3650:
                issues.warning('DATE_FAR', first_row, 'Fecha', entry.date, entry.date, entry_key=key)

        company_currency = company.currency_id
        total_debit = total_credit = 0.0
        internal_groups = set()
        exempt = journal.default_account_id | journal.suspense_account_id
        for row in entry.rows:
            if any(code == 'NUMBER' for _col, _raw, code in row.errors):
                continue
            debit = float(row.debit or 0)
            credit = float(row.credit or 0)
            if debit < 0 or credit < 0 or (debit > 0 and credit > 0) or (debit == 0 and credit == 0):
                issues.error('AMOUNT_SIDE', row.sheet_row, 'Debe / Haber', '%s / %s' % (row.debit, row.credit),
                             entry_key=key)
            total_debit += debit
            total_credit += credit
            self._validate_account(company, journal, row, ctx, exempt, internal_groups, issues, key)
            self._validate_currency(company, row, ctx, issues, key)
            if row.date_maturity and entry.date and row.date_maturity < entry.date:
                issues.error('DUE_DATE', row.sheet_row, 'Vencimiento', row.date_maturity, entry_key=key)
            if row.analytic_code and len(ctx['analytics'].get(row.analytic_code, [])) != 1:
                issues.error('ANALYTIC_MISSING', row.sheet_row, 'Código analítico', row.analytic_code,
                             row.analytic_code, entry_key=key)
        if 'off_balance' in internal_groups and len(internal_groups) > 1:
            issues.error('OFF_BALANCE', first_row, 'Código cuenta', key, key, entry_key=key)
        if company_currency.round(total_debit) != company_currency.round(total_credit):
            issues.error('UNBALANCED', first_row, 'Debe / Haber', key, key,
                         company_currency.round(total_debit), company_currency.round(total_credit),
                         entry_key=key)

    def _validate_account(self, company, journal, row, ctx, exempt, internal_groups, issues, key):
        if not row.account_code:
            return
        found = ctx['accounts'].get(row.account_code)
        if not found:
            issues.error('ACCOUNT_MISSING', row.sheet_row, 'Código cuenta', row.account_code,
                         row.account_code, entry_key=key)
            return
        if len(found) > 1:
            issues.error('ACCOUNT_AMBIGUOUS', row.sheet_row, 'Código cuenta', row.account_code,
                         row.account_code, entry_key=key)
            return
        account = found
        internal_groups.add(account.internal_group)
        if account.deprecated:
            issues.error('ACCOUNT_DEPRECATED', row.sheet_row, 'Código cuenta', row.account_code,
                         row.account_code, entry_key=key)
        if account.allowed_journal_ids and journal not in account.allowed_journal_ids:
            issues.error('ACCOUNT_JOURNAL', row.sheet_row, 'Código cuenta', row.account_code,
                         row.account_code, journal.display_name, entry_key=key)
        elif (journal.account_control_ids and account not in journal.account_control_ids
              and account not in exempt):
            issues.error('ACCOUNT_JOURNAL', row.sheet_row, 'Código cuenta', row.account_code,
                         row.account_code, journal.display_name, entry_key=key)
        company_currency = company.currency_id
        line_currency = ctx['currencies'].get(row.currency_code) or company_currency
        if account.currency_id and account.currency_id not in (company_currency, line_currency):
            issues.error('ACCOUNT_CURRENCY', row.sheet_row, 'Moneda', row.currency_code,
                         row.account_code, account.currency_id.name, entry_key=key)

    def _validate_currency(self, company, row, ctx, issues, key):
        company_currency = company.currency_id
        if row.currency_code and row.currency_code not in ctx['currencies']:
            issues.error('CURRENCY_MISSING', row.sheet_row, 'Moneda', row.currency_code, row.currency_code,
                         entry_key=key)
            return
        currency = ctx['currencies'].get(row.currency_code) or company_currency
        if any(code == 'NUMBER' for _col, _raw, code in row.errors):
            return
        balance = float(row.debit or 0) - float(row.credit or 0)
        if currency != company_currency:
            amount = row.amount_currency
            if amount is None or float(amount) == 0 or (float(amount) > 0) != (balance > 0):
                issues.error('CURRENCY_AMOUNT', row.sheet_row, 'Monto en moneda',
                             '' if amount is None else amount, entry_key=key)
        elif row.amount_currency is not None and company_currency.compare_amounts(
                float(row.amount_currency), balance) != 0:
            issues.error('CURRENCY_AMOUNT', row.sheet_row, 'Monto en moneda', row.amount_currency, entry_key=key)

    def _warn_repeated(self, company, journal, entries, issues):
        refs = {e.ref for e in entries.values() if e.ref and e.date}
        if not refs or journal.company_id != company:
            return
        dates = {e.date for e in entries.values() if e.ref and e.date}
        existing = self.env['account.move'].search([
            ('company_id', '=', company.id), ('journal_id', '=', journal.id),
            ('ref', 'in', list(refs)), ('date', 'in', list(dates))])
        index = {}
        for move in existing:
            index.setdefault((move.date, move.ref), []).append(move.display_name)
        for entry in entries.values():
            names = index.get((entry.date, entry.ref)) if entry.ref else None
            if names:
                issues.warning('ENTRY_REPEATED', entry.rows[0].sheet_row, 'Referencia', entry.ref,
                               entry.entry_key, ', '.join(names[:3]), entry_key=entry.entry_key)

    def _warn_missing_partner(self, row, ctx, partners, issues):
        account = ctx['accounts'].get(row.account_code)
        if not account or len(account) != 1:
            return
        if account.account_type in ('asset_receivable', 'liability_payable') and row.sheet_row not in partners['by_row']:
            issues.warning('PARTNER_MISSING', row.sheet_row, 'RUT partner', row.partner_vat,
                           row.account_code, entry_key=row.entry_key)

    # ------------------------------------------------------------- partners --
    def _resolve_partners(self, company, rows, issues):
        """Decide, per distinct partner key, to use / link / create a contact.

        Rules: spec FR-015a. No database writes here.
        Returns {'plans': OrderedDict(key -> plan), 'by_row': {sheet_row: key}}.
        """
        Partner = self.env['res.partner'].sudo()
        plans = OrderedDict()
        by_row = {}
        for row in rows:
            vat_raw, name = row.partner_vat, row.partner_name
            if vat_raw and parser.is_generic_rut(vat_raw):
                vat_raw = ''
            if vat_raw:
                if not parser.is_valid_rut(vat_raw):
                    issues.error('RUT_INVALID', row.sheet_row, 'RUT partner', row.partner_vat, row.partner_vat,
                                 entry_key=row.entry_key)
                    continue
                key = ('vat', parser.normalize_rut(vat_raw))
            elif name:
                key = ('name', parser.normalize_text(name))
            else:
                continue
            by_row[row.sheet_row] = key
            plan = plans.get(key)
            if plan is None:
                plan = plans[key] = {'key': key, 'name': name, 'rows': [], 'action': None, 'partner': None,
                                     'others': Partner}
            plan['rows'].append(row)
            if not plan['name'] and name:
                plan['name'] = name

        for key, plan in plans.items():
            kind, value = key
            first = plan['rows'][0]
            if kind == 'vat':
                self._resolve_by_vat(company, Partner, plan, value, issues)
            else:
                self._resolve_by_name(company, Partner, plan, value, issues)
        # rows whose partner could not be resolved must not count as "has partner"
        for key, plan in plans.items():
            if plan['action'] is None:
                for row in plan['rows']:
                    by_row.pop(row.sheet_row, None)
        return {'plans': plans, 'by_row': by_row}

    def _resolve_by_vat(self, company, Partner, plan, rut, issues):
        variants = list(parser.rut_variants(rut))
        found = Partner.search(['|', ('vat', 'in', variants), ('document_number', 'in', variants)], order='id')
        candidates = found.filtered(
            lambda p: parser.normalize_rut(p.vat) == rut or parser.normalize_rut(p.document_number) == rut)
        first = plan['rows'][0]
        if candidates:
            visible = candidates.filtered(lambda p: p._is_valid_for_company(company))
            chosen = (visible or candidates)[0]
            others = candidates - chosen
            if others:
                issues.warning('PARTNER_DUPLICATE', first.sheet_row, 'RUT partner', first.partner_vat,
                               first.partner_vat, chosen.id, ', '.join(str(i) for i in others.ids[:10]),
                               entry_key=first.entry_key)
            if plan['name'] and parser.normalize_text(plan['name']) != parser.normalize_text(chosen.name):
                issues.warning('PARTNER_NAME_DIFF', first.sheet_row, 'Nombre partner', plan['name'],
                               first.partner_vat, chosen.name, entry_key=first.entry_key)
            plan['partner'] = chosen
            plan['action'] = 'use' if chosen._is_valid_for_company(company) else 'link'
        elif plan['name']:
            plan['action'] = 'create'
        else:
            for row in plan['rows']:
                issues.error('PARTNER_NOT_FOUND', row.sheet_row, 'RUT partner', row.partner_vat,
                             row.partner_vat, entry_key=row.entry_key)

    def _resolve_by_name(self, company, Partner, plan, normalized, issues):
        name = plan['name']
        found = Partner.search([('name', '=ilike', name)], order='id')
        if not found:
            found = Partner.search([('name', 'ilike', name)], order='id')
        matches = found.filtered(
            lambda p: parser.normalize_text(p.name) == normalized and p._is_valid_for_company(company))
        if len(matches) == 1:
            plan['partner'], plan['action'] = matches, 'use'
        elif len(matches) > 1:
            for row in plan['rows']:
                issues.error('PARTNER_NAME_AMBIGUOUS', row.sheet_row, 'Nombre partner', name, name,
                             entry_key=row.entry_key)
        else:
            plan['action'] = 'create'

    # ------------------------------------------------------------- creation --
    def _create_records(self, company, plan):
        """Runs inside a savepoint: contacts first, then every entry in one create()."""
        partners = plan['partners']
        partner_by_key = {}
        created = linked = 0
        Partner = self.env['res.partner'].with_company(company)
        for key, pplan in partners['plans'].items():
            if pplan['action'] == 'create':
                vals = {
                    'name': pplan['name'],
                    'company_id': company.id,
                    'partner_company_ids': [(6, 0, [company.id])],
                }
                if key[0] == 'vat':
                    vals.update({
                        'vat': 'CL' + key[1],
                        'document_number': parser.format_document_number(key[1]),
                        'document_type_id': self.env.ref('l10n_cl_fe.dt_RUT').id,
                    })
                partner = Partner.create(vals)
                created += 1
            elif pplan['action'] == 'link':
                partner = pplan['partner'].sudo()
                partner.write({'partner_company_ids': [(4, company.id)]})
                linked += 1
            else:
                partner = pplan['partner']
            partner_by_key[key] = partner.id

        ctx = plan['ctx']
        company_currency = company.currency_id
        vals_list, keys = [], []
        for entry in plan['entries'].values():
            lines = []
            for row in entry.rows:
                currency = ctx['currencies'].get(row.currency_code) or company_currency
                line = {
                    'account_id': ctx['accounts'][row.account_code].id,
                    'name': row.label or entry.ref or entry.entry_key,
                    'debit': float(row.debit or 0),
                    'credit': float(row.credit or 0),
                    'currency_id': currency.id,
                    'partner_id': partner_by_key.get(partners['by_row'].get(row.sheet_row)) or False,
                    'date_maturity': row.date_maturity or False,
                }
                if currency != company_currency:
                    line['amount_currency'] = float(row.amount_currency)
                if row.analytic_code:
                    line['analytic_distribution'] = {str(ctx['analytics'][row.analytic_code].id): 100}
                lines.append((0, 0, line))
            vals_list.append({
                'move_type': 'entry',
                'company_id': company.id,
                'journal_id': self.journal_id.id,
                'date': entry.date,
                'ref': entry.ref or False,
                'narration': entry.narration or False,
                'line_ids': lines,
            })
            keys.append(entry.entry_key)
        try:
            moves = self.env['account.move'].with_company(company).create(vals_list)
            if self.post_after_import:
                moves.action_post()
        except (UserError, ValidationError, AccessError, psycopg2.Error) as exc:
            exc._import_je_key = self._guess_key(exc, keys)
            raise
        body = _('Importado desde el asistente de importación de asientos: %s', self.filename or '')
        moves._message_log_batch(bodies={move.id: body for move in moves})
        return {
            'created_move_ids': [(6, 0, moves.ids)],
            'entries_created': len(moves),
            'items_created': len(moves.line_ids),
            'contacts_created': created,
            'contacts_linked': linked,
            'posted': bool(self.post_after_import),
        }

    @staticmethod
    def _guess_key(exc, keys):
        """Odoo errors name the move rarely; report the first key when there is a single entry."""
        return keys[0] if len(keys) == 1 else ''


class ImportJournalEntriesWizardLine(models.TransientModel):
    _name = 'import.journal.entries.wizard.line'
    _description = 'Observación de la importación de asientos'
    _order = 'severity, sheet_row, id'

    wizard_id = fields.Many2one('import.journal.entries.wizard', required=True, ondelete='cascade')
    severity = fields.Selection([('error', 'Error'), ('warning', 'Advertencia')], required=True)
    code = fields.Char()
    sheet_row = fields.Integer(string='Fila')
    column = fields.Char(string='Columna')
    value = fields.Char(string='Valor')
    message = fields.Char(string='Mensaje')
    entry_key = fields.Char(string='Clave asiento')
