/**
 * Module 4: Intelligent Field Mapping Controller
 * Source & target matching, semantic matching, data type compatibility,
 * confidence explanation, manual correction, and approval workflow.
 */
const FieldMappingModule = {
  mappings: [],

  async init() {
    Store.on("projectChanged", () => this.render());
    Store.on("dataUpdated", () => this.render());

    const btnAuto = document.getElementById("btn-auto-map");
    if (btnAuto) {
      btnAuto.addEventListener("click", () => this.handleAutoMap());
    }

    const btnApproveAll = document.getElementById("btn-approve-all-mappings");
    if (btnApproveAll) {
      btnApproveAll.addEventListener("click", () => this.handleApproveAll());
    }

    const searchInput = document.getElementById("mapping-search");
    if (searchInput) {
      searchInput.addEventListener("input", (e) => this.filterTable(e.target.value));
    }
  },

  async render() {
    if (!Store.activeProjectId) return;
    try {
      this.mappings = await API.getMappings(Store.activeProjectId);
      this.renderSummary(this.mappings);
      this.renderTable(this.mappings);
    } catch (err) {
      console.error("Field Mapping render error:", err);
    }
  },

  renderSummary(mappings) {
    const total = mappings.length;
    const approved = mappings.filter(m => m.approval_status === "Approved").length;
    const el = document.getElementById("mapping-approval-summary");
    if (el) {
      el.innerText = `${approved} / ${total} Fields Approved`;
    }
  },

  renderTable(mappings) {
    const tbody = document.getElementById("mapping-table-body");
    if (!tbody) return;

    if (!mappings || mappings.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; color: var(--text-secondary); padding: 24px;">No fields to map. Upload a source workbook first.</td></tr>`;
      return;
    }

    tbody.innerHTML = mappings.map(m => {
      const compat = m.data_type_compatibility || "Compatible";
      const compatClass = compat === "Compatible" ? "badge-success" : (compat === "Cast Required" ? "badge-warning" : "badge-danger");
      const approval = m.approval_status || "Pending";
      const approvalClass = approval === "Approved" ? "badge-success" : (approval === "Needs Review" ? "badge-warning" : "badge-neutral");

      return `
        <tr data-col-id="${m.id}">
          <td><strong>${m.table_name}</strong></td>
          <td>
            <code>[${m.name}]</code>
            <div style="margin-top: 4px;"><span class="badge badge-neutral">${m.data_type}</span></div>
          </td>
          <td>
            <input type="text" class="form-input col-target-name" style="padding: 6px 10px; font-size: 13px;" value="${m.target_column_name || m.caption || m.name}">
          </td>
          <td>
            <select class="form-select col-target-type" style="padding: 6px 10px; font-size: 13px;">
              <option value="String" ${m.target_data_type === 'String' ? 'selected' : ''}>String</option>
              <option value="Int64" ${m.target_data_type === 'Int64' ? 'selected' : ''}>Int64</option>
              <option value="Double" ${m.target_data_type === 'Double' ? 'selected' : ''}>Double</option>
              <option value="Date" ${m.target_data_type === 'Date' ? 'selected' : ''}>Date</option>
              <option value="DateTime" ${m.target_data_type === 'DateTime' ? 'selected' : ''}>DateTime</option>
              <option value="Boolean" ${m.target_data_type === 'Boolean' ? 'selected' : ''}>Boolean</option>
            </select>
            <div style="margin-top: 4px;"><span class="badge ${compatClass}" style="font-size: 10.5px;">${compat}</span></div>
          </td>
          <td style="max-width: 240px;">
            <span class="badge ${m.mapping_confidence >= 95 ? 'badge-success' : 'badge-warning'}">${m.mapping_confidence}%</span>
            <div style="font-size: 11.5px; color: var(--text-secondary); margin-top: 4px;">
              ${m.confidence_explanation || "Semantic alignment"}
            </div>
          </td>
          <td>
            <span class="badge ${approvalClass}">${approval}</span>
          </td>
          <td>
            <div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap;">
              <button class="btn btn-outline btn-sm" onclick="FieldMappingModule.saveRow('${m.id}')">Save</button>
              ${approval !== "Approved"
                ? `<button class="btn btn-primary btn-sm" onclick="FieldMappingModule.approveRow('${m.id}', 'Approved')">Approve</button>`
                : `<button class="btn btn-outline btn-sm" onclick="FieldMappingModule.approveRow('${m.id}', 'Needs Review')">Flag</button>`}
            </div>
          </td>
        </tr>
      `;
    }).join("");
  },

  filterTable(term) {
    const lower = term.toLowerCase();
    const filtered = this.mappings.filter(m =>
      m.table_name.toLowerCase().includes(lower) ||
      m.name.toLowerCase().includes(lower) ||
      (m.target_column_name && m.target_column_name.toLowerCase().includes(lower))
    );
    this.renderTable(filtered);
  },

  async saveRow(columnId) {
    const tr = document.querySelector(`tr[data-col-id="${columnId}"]`);
    if (!tr) return;

    const targetName = tr.querySelector(".col-target-name").value.trim();
    const targetType = tr.querySelector(".col-target-type").value;

    try {
      await API.updateMapping(Store.activeProjectId, {
        column_id: columnId,
        target_column_name: targetName,
        target_data_type: targetType
      });
      Store.showToast("Field mapping saved and approved!", "success");
      await this.render();
      Store.emit("dataUpdated");
    } catch (err) {
      Store.showToast(err.message || "Failed to update mapping", "danger");
    }
  },

  async approveRow(columnId, status) {
    try {
      await API.approveMapping(Store.activeProjectId, columnId, status);
      Store.showToast(`Mapping marked as ${status}.`, "success");
      await this.render();
      Store.emit("dataUpdated");
    } catch (err) {
      Store.showToast(err.message || "Approval update failed", "danger");
    }
  },

  async handleApproveAll() {
    if (!Store.activeProjectId) return;
    try {
      const res = await API.approveAllMappings(Store.activeProjectId);
      Store.showToast(`Approved ${res.approved_count} field mappings!`, "success");
      await this.render();
      Store.emit("dataUpdated");
    } catch (err) {
      Store.showToast(err.message || "Bulk approval failed", "danger");
    }
  },

  async handleAutoMap() {
    if (!Store.activeProjectId) return;
    try {
      Store.showToast("Executing intelligent semantic mapping...", "info");
      const res = await API.autoMap(Store.activeProjectId);
      Store.showToast(`Auto-mapped ${res.mapped_count} fields with high semantic confidence!`, "success");
      await this.render();
      Store.emit("dataUpdated");
    } catch (err) {
      Store.showToast(err.message || "Auto-map failed", "danger");
    }
  }
};

window.FieldMappingModule = FieldMappingModule;
