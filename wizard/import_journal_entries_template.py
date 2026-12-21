# -*- coding: utf-8 -*-
"""Excel builders of the journal entries import wizard (spec 001).

Contract: specs/001-.../contracts/template-format.md
"""
import io

try:
    import openpyxl
    from openpyxl.comments import Comment
    from openpyxl.styles import Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
except ImportError:  # the wizard raises a UserError before calling any builder
    openpyxl = None

from .import_journal_entries_parser import HEADERS, TEMPLATE_VERSION

REQUIRED_HEADERS = ('Clave asiento', 'Fecha', 'Código cuenta')

COLUMN_HELP = [
    ('Clave asiento', 'Obligatorio', 'Texto libre. Las filas con la misma clave forman un solo asiento.', 'A1'),
    ('Fecha', 'Obligatorio', 'Fecha del asiento (AAAA-MM-DD). Igual en todas las filas del asiento.', '2026-06-15'),
    ('Referencia', 'Opcional', 'Referencia del asiento. Igual en todas las filas del asiento.', 'Saldo inicial'),
    ('Notas', 'Opcional', 'Notas internas del asiento (se toma la primera fila que la traiga).', ''),
    ('Código cuenta', 'Obligatorio', 'Código exacto de la cuenta (ver hoja Accounts).', '110101'),
    ('Glosa', 'Opcional', 'Descripción de la línea. Si va vacía se usa la referencia o la clave.', 'Caja'),
    ('RUT partner', 'Opcional', 'RUT con o sin puntos y guion (76.086.428-5).', '76.086.428-5'),
    ('Nombre partner', 'Opcional', 'Se usa para buscar sin RUT y para crear el contacto si no existe.', 'Cliente SpA'),
    ('Debe', 'Debe o Haber', 'Monto en moneda de la compañía, número mayor que cero.', 1000),
    ('Haber', 'Debe o Haber', 'Monto en moneda de la compañía, número mayor que cero.', ''),
    ('Moneda', 'Opcional', 'Código ISO (ver hoja Currencies). Vacío = moneda de la compañía.', ''),
    ('Monto en moneda', 'Si hay moneda', 'Con signo: positivo en Debe, negativo en Haber.', ''),
    ('Vencimiento', 'Opcional', 'Fecha de vencimiento (AAAA-MM-DD), no anterior a la fecha del asiento.', ''),
    ('Código analítico', 'Opcional', 'Código de la cuenta analítica (100 %).', ''),
]


def _require_openpyxl():
    if openpyxl is None:
        raise ImportError('openpyxl')


def _to_bytes(workbook):
    buf = io.BytesIO()
    workbook.save(buf)
    return buf.getvalue()


def build_template(accounts, currencies):
    """Return the template as bytes.

    `accounts`: iterable of (code, name); `currencies`: iterable of ISO codes.
    Both are generated per company at download time.
    """
    _require_openpyxl()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Entries'
    ws.append(HEADERS)
    ws.append([h[3] for h in COLUMN_HELP])
    required_fill = PatternFill('solid', fgColor='FCE4D6')
    optional_fill = PatternFill('solid', fgColor='DDEBF7')
    for index, header in enumerate(HEADERS, start=1):
        cell = ws.cell(row=1, column=index)
        cell.font = Font(bold=True)
        required = header in REQUIRED_HEADERS or header in ('Debe', 'Haber')
        cell.fill = required_fill if required else optional_fill
        cell.comment = Comment('%s. %s' % (COLUMN_HELP[index - 1][1], COLUMN_HELP[index - 1][2]), 'Importador')
        ws.column_dimensions[cell.column_letter].width = max(14, len(header) + 4)
    for col in ('B', 'M'):
        for row in range(2, 5002):
            ws['%s%d' % (col, row)].number_format = 'yyyy-mm-dd'
    for col in ('I', 'J', 'L'):
        for row in range(2, 5002):
            ws['%s%d' % (col, row)].number_format = '#,##0.00'
    ws.freeze_panes = 'A2'

    ins = wb.create_sheet('Instructions')
    ins['A1'] = 'Template version'
    ins['B1'] = TEMPLATE_VERSION
    ins.append([])
    ins.append(['Columna', 'Requisito', 'Descripción', 'Ejemplo'])
    for header, requirement, description, example in COLUMN_HELP:
        ins.append([header, requirement, description, example])
    ins.append([])
    ins.append(['Notas', '', 'El diario se elige en el asistente, no en el archivo.', ''])
    ins.append(['', '', 'Cada asiento debe cuadrar (suma de Debe = suma de Haber).', ''])
    ins.append(['', '', 'Borre la fila de ejemplo de la hoja Entries antes de importar.', ''])
    ins.column_dimensions['A'].width = 22
    ins.column_dimensions['C'].width = 80

    acc = wb.create_sheet('Accounts')
    acc.append(['Código', 'Nombre'])
    for code, name in accounts:
        acc.append([code, name])
    acc.column_dimensions['B'].width = 60

    cur = wb.create_sheet('Currencies')
    cur.append(['Código'])
    codes = list(currencies)
    for code in codes:
        cur.append([code])
    if codes:
        validation = DataValidation(type='list', formula1="=Currencies!$A$2:$A$%d" % (len(codes) + 1),
                                    allow_blank=True)
        ws.add_data_validation(validation)
        validation.add('K2:K5001')
    return _to_bytes(wb)


def build_error_report(lines):
    """Return the error/warning list as bytes.

    `lines`: iterable of (severity, sheet_row, column, value, message).
    """
    _require_openpyxl()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Errores'
    ws.append(['Tipo', 'Fila', 'Columna', 'Valor', 'Mensaje'])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for severity, row, column, value, message in lines:
        ws.append(['Error' if severity == 'error' else 'Advertencia', row, column, value, message])
    ws.column_dimensions['E'].width = 100
    return _to_bytes(wb)
