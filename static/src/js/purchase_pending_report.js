/** @odoo-module **/
import { registry } from '@web/core/registry';
import { useService } from '@web/core/utils/hooks';
import { Component, onWillStart, useState } from '@odoo/owl';

class PurchasePendingReport extends Component {
    setup() {
        this.orm = useService('orm');
        this.rpc = useService('rpc');
        this.notification = useService('notification');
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
        const filters = this.getServerFilters();
        if (!filters) return;
        this.state.rows = await this.rpc('/base_localizacion_clientes/purchase_pending/data', filters);
    }
    getServerFilters() {
        const filters = { ...this.state.filters };
        for (const field of ['date_from', 'date_to']) {
            const value = filters[field];
            if (!value) continue;
            const match = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(value);
            if (!match) {
                this.notification.add('Ingresa las fechas con formato dd/mm/aaaa.', { type: 'warning' });
                return null;
            }
            const [, day, month, year] = match;
            const parsed = new Date(Date.UTC(Number(year), Number(month) - 1, Number(day)));
            if (parsed.getUTCFullYear() !== Number(year) || parsed.getUTCMonth() !== Number(month) - 1 || parsed.getUTCDate() !== Number(day)) {
                this.notification.add('La fecha ingresada no es válida.', { type: 'warning' });
                return null;
            }
            filters[field] = `${year}-${month}-${day}`;
        }
        return filters;
    }
    setFilter(field, ev) {
        this.state.filters[field] = ev.target.type === 'checkbox' ? ev.target.checked : ev.target.value;
    }
    async applyFilters() { await this.loadRows(); }
    exportExcel() {
        const filters = this.getServerFilters();
        if (!filters) return;
        const params = new URLSearchParams(Object.entries(filters)
            .filter(([key, value]) => key !== 'confirmed_only' && value !== ''));
        params.set('confirmed_only', String(this.state.filters.confirmed_only));
        window.location = `/base_localizacion_clientes/purchase_pending/export?${params}`;
    }
}
PurchasePendingReport.template = 'base_localizacion_clientes.PurchasePendingReport';
registry.category('actions').add('base_localizacion_clientes.purchase_pending_report', PurchasePendingReport);
