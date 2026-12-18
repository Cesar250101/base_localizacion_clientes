/** @odoo-module **/
import { registry } from '@web/core/registry';
import { DatePicker } from '@web/core/datepicker/datepicker';
import { useService } from '@web/core/utils/hooks';
import { Component, onWillStart, useState } from '@odoo/owl';

const { DateTime } = luxon;

class PurchasePendingReport extends Component {
    setup() {
        this.orm = useService('orm');
        this.rpc = useService('rpc');
        this.state = useState({ rows: [], products: [], partners: [], orders: [], filters: {
            date_from: '', date_to: '', product_id: '', partner_id: '', order_id: '', confirmed_only: true,
        }});
        onWillStart(async () => {
            const [products, partners, orders] = await Promise.all([
                this.orm.searchRead('product.product', [['type', '=', 'product']], ['display_name'], { limit: 2000, order: 'display_name' }),
                this.orm.searchRead('res.partner', [['supplier_rank', '>', 0]], ['display_name'], { limit: 2000, order: 'display_name' }),
                this.orm.searchRead('purchase.order', [], ['name'], { limit: 2000, order: 'name desc' }),
            ]);
            Object.assign(this.state, { products, partners, orders });
            await this.loadRows();
        });
    }
    async loadRows() {
        this.state.rows = await this.rpc('/base_localizacion_clientes/purchase_pending/data', { ...this.state.filters });
    }
    datePickerValue(field) {
        return this.state.filters[field] ? DateTime.fromISO(this.state.filters[field]) : false;
    }
    setDateFromPicker(field, date) {
        this.state.filters[field] = date ? date.toISODate() : '';
    }
    setFilter(field, ev) {
        this.state.filters[field] = ev.target.type === 'checkbox' ? ev.target.checked : ev.target.value;
    }
    async applyFilters() { await this.loadRows(); }
    exportExcel() {
        const params = new URLSearchParams(Object.entries(this.state.filters)
            .filter(([key, value]) => key !== 'confirmed_only' && value !== ''));
        params.set('confirmed_only', String(this.state.filters.confirmed_only));
        window.location = `/base_localizacion_clientes/purchase_pending/export?${params}`;
    }
}
PurchasePendingReport.components = { DatePicker };
PurchasePendingReport.template = 'base_localizacion_clientes.PurchasePendingReport';
registry.category('actions').add('base_localizacion_clientes.purchase_pending_report', PurchasePendingReport);