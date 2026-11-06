/** @odoo-module */
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const { Component } = owl;

/**
 * Widget de campo (sobre `id`) del listado de res.company: botón por fila que
 * desactiva la compañía (si está activa) o la activa (si está desactivada),
 * llamando a action_desactivar_compania_sql / action_activar_compania_sql
 * (UPDATE directo sobre la BD conectada). Sin confirmación ni mensaje.
 * Es widget de campo y no <widget> porque el RNG de <tree> en Odoo 16 no
 * admite <widget>. Requiere el campo `active` en el listado y solo se muestra
 * a base.group_system (atributo groups en la vista).
 */
class CompanyDeactivateButton extends Component {
    setup() {
        this.orm = useService("orm");
    }

    get isActive() {
        return this.props.record.data.active !== false;
    }

    get label() {
        return this.isActive ? this.env._t("Desactivar") : this.env._t("Activar");
    }

    get iconClass() {
        return this.isActive ? "fa-archive" : "fa-undo";
    }

    get btnClass() {
        return this.isActive ? "text-danger" : "text-success";
    }

    async onClick() {
        const record = this.props.record;
        const method = this.isActive
            ? "action_desactivar_compania_sql"
            : "action_activar_compania_sql";
        await this.orm.call("res.company", method, [[record.resId]]);
        await record.model.load();
    }
}
CompanyDeactivateButton.template = "base_localizacion_clientes.CompanyDeactivateButton";
CompanyDeactivateButton.props = {
    ...standardFieldProps,
};
CompanyDeactivateButton.displayName = "Activar / desactivar compañía";
CompanyDeactivateButton.supportedTypes = ["integer"];
CompanyDeactivateButton.isEmpty = () => false;

registry.category("fields").add("company_deactivate_button", CompanyDeactivateButton);
