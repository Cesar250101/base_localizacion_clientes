# -*- coding: utf-8 -*-
{
    'name': "base_localizacion_clientes",

    'summary': """
                    Localizacion de clientes method
                """,

    'description': """
        Aqui van a ir todas las localizaciones de la base de datos 
        Clientes method
        Inventario:
            -agrega company_id a las categorias
    """,

    'author': "Method",
    'website': "https://www.method.cl",
    'icon': 'base_localizacion_clientes/static/description/icon.png',
    # Categories can be used to filter modules in modules listing
    # Check https://github.com/odoo/odoo/blob/16.0/odoo/addons/base/data/ir_module_category_data.xml
    # for the full list
    'category': 'Uncategorized',
    'version': '0.14',

    # any module necessary for this one to work correctly
    'depends': ['base',
    'stock',
    'product',
    'point_of_sale',
    'crm',
    'account',
    'project',
    'hr',
    'hr_timesheet',
    'sale',
    'purchase',
    'repair',
    'fleet',
    'l10n_latam_base',
    # Requeridos por la integración MatchPoint: sii.document_class y la
    # emisión automática del DTE en pos.order.action_pos_order_paid.
    'l10n_cl_fe',
    'l10n_cl_dte_point_of_sale',
    # Requerido por product.public.category (categorías del sitio web):
    # botón inteligente "Productos" en su formulario.
    'website_sale'],

    # always loaded
    'data': [
        'security/ir.model.access.csv',
        'security/res_partner_rule.xml',
        'data/planes_topes.xml',
        'data/matchpoint_cron.xml',
        'views/res_partner.xml',
        'views/templates.xml',
        'views/product_category.xml',
        'views/product_public_category.xml',
        'views/pos_category.xml',
        'views/plates_topes.xml',
        'views/res_company.xml',
        'views/account_move.xml',
        'views/account_config_settings_view.xml',
        'views/account_group_views.xml',
        'views/menu_inherit.xml',
        'views/purchase_pending_report.xml',
        'views/pos_config_view.xml',
        'views/repair_order.xml',
        'views/repair_config_settings_view.xml',
        'views/stock_picking.xml',
        'report/repair_order_report.xml',
        'report/external_layout_boxed.xml',
        # 'views/purchase_order_views.xml',
        'views/import_purchase_lines_wizard_views.xml',
        'views/pos_order.xml',
        'views/matchpoint_sync_wizard_views.xml',
        'report/report_saleorder_document.xml',
        'views/product_template.xml',
        'views/import_journal_entries_wizard_views.xml',
        'views/website_sale_address.xml',

    ],
    # only loaded in demonstration mode
    'demo': [
        'demo/demo.xml',
    ],
    # BASELOCCLI-009: -i puebla partner_company_ids; la desinstalación devuelve la
    # regla base.res_partner_rule del core (ver hooks.py).
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'assets': {
        'web.assets_frontend': [
            'base_localizacion_clientes/static/src/scss/checkout_address.scss',
        ],
        'point_of_sale.assets': [
            'base_localizacion_clientes/static/src/js/pos_category_filter.js',
        ],
        'web.assets_backend': [
            'base_localizacion_clientes/static/src/js/company_deactivate_widget.js',
            'base_localizacion_clientes/static/src/xml/company_deactivate_widget.xml',
            'base_localizacion_clientes/static/src/js/purchase_pending_report.js',
            'base_localizacion_clientes/static/src/xml/purchase_pending_report.xml',
            'base_localizacion_clientes/static/src/css/purchase_pending_report.css',
        ],
        'web.report_assets_common': [
            'base_localizacion_clientes/static/src/css/report_footer.css',
        ],
    },
}
