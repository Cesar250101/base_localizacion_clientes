# Contract: Wizard UI, menu and messages

## Menu

- Path: **Contabilidad > Diarios contables > Importar asientos contables**.
- Parent: `account.menu_finance_entries_accounting_miscellaneous`; group: `account.group_account_user`.
- Action: `ir.actions.act_window` on `import.journal.entries.wizard`, `target="new"`.

## Form layout

1. Header: company (read-only), **Diario** (required).
2. Step 1 block: button **Descargar plantilla** (always enabled).
3. Step 2 block: file field **Archivo Excel**, checkbox **Publicar asientos al importar** (default off).
4. Result block (shown when `state != 'draft'`):
   - `done`: "N asientos / M líneas creados", contacts created and linked counts, button **Ver asientos** (opens the created entries).
   - `error`: counts of errors and warnings, list of lines (severity, row, column, value, message), button **Descargar errores**.
5. Footer: **Importar** (primary; enabled when journal and file set and `state == 'draft'`), **Cerrar**.

## Blocking error messages (Spanish; `{}` are values)

| Code | Message |
|------|---------|
| FILE_TYPE | El archivo debe ser un Excel .xlsx |
| FILE_SIZE | El archivo supera el máximo de 10 MB |
| FILE_ROWS | El archivo supera el máximo de 5.000 filas de datos |
| FILE_VERSION | Plantilla desactualizada, descargue una nueva |
| HEADERS | Las columnas no coinciden con la plantilla (falta o sobra: {}) |
| REQUIRED | Campo obligatorio vacío |
| DATE | Fecha inválida: use AAAA-MM-DD |
| NUMBER | Número inválido |
| AMOUNT_SIDE | Debe y Haber no pueden ser ambos mayores que cero, ni ambos cero, ni negativos |
| ENTRY_MISMATCH | Las filas de la clave {} tienen fecha o referencia distinta (filas {}) |
| ENTRY_LINES | El asiento {} tiene menos de dos líneas |
| UNBALANCED | El asiento {} no cuadra: debe {} haber {} |
| ACCOUNT_MISSING | La cuenta {} no existe en esta compañía |
| ACCOUNT_AMBIGUOUS | El código de cuenta {} está repetido |
| ACCOUNT_DEPRECATED | La cuenta {} está obsoleta |
| ACCOUNT_JOURNAL | La cuenta {} no está permitida en el diario {} |
| ACCOUNT_CURRENCY | La cuenta {} exige la moneda {} |
| OFF_BALANCE | Las cuentas fuera de balance no se pueden mezclar con otras en el asiento {} |
| CURRENCY_MISSING | La moneda {} no existe o no está activa |
| CURRENCY_AMOUNT | Falta el monto en moneda, o su signo no coincide con debe/haber |
| LOCK_DATE | La fecha {} está en un período cerrado (cierre hasta {}) |
| DUE_DATE | El vencimiento no puede ser anterior a la fecha del asiento |
| RUT_INVALID | RUT inválido: {} |
| PARTNER_NAME_AMBIGUOUS | El nombre {} coincide con varios contactos |
| PARTNER_NOT_FOUND | No existe un contacto con RUT {} y no se indicó nombre para crearlo |
| ANALYTIC_MISSING | La cuenta analítica {} no existe o está repetida |
| JOURNAL_COMPANY | El diario no pertenece a la compañía activa |
| CREATE_FAILED | Odoo rechazó el asiento {}: {} (no se creó ningún registro) |
| COLUMN_NOT_SUPPORTED_YET | Columna aún no soportada: {} (mensaje temporal; desaparece cuando se implementan partners, moneda y analítica) |

## Warnings (never block)

| Code | Message |
|------|---------|
| PARTNER_MISSING | La cuenta por cobrar/pagar {} no tiene partner |
| PARTNER_NAME_DIFF | El RUT {} ya existe como "{}"; se usará ese contacto |
| PARTNER_DUPLICATE | El RUT {} coincide con varios contactos; se usó el más antiguo ({}) y no se usaron: {} |
| ENTRY_REPEATED | Ya existe un asiento en este diario con la misma fecha y referencia ({}): {}; ¿es una importación repetida? |
| DATE_FAR | Fecha {} muy lejana a hoy (más de 10 años) |

## Result of a successful import

Reported counts: entries, items, contacts created, contacts made visible in the company, state (draft/posted). Created entries carry the origin note and open from **Ver asientos**.

## Access

Models `import.journal.entries.wizard` and `.line`: read/write/create/unlink for `account.group_account_user` only. Posting additionally requires what Odoo requires to post (the user's own rights apply; no `sudo` on entries, `sudo` only on the partner-company link).
