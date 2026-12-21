/**
 * Module 6: Semantic Model & Power Query M Controller (Tab 1: Semantic Model)
 */
const SemanticModelModule = {
  modelData: null,

  async init() {
    Store.on("projectChanged", () => this.render());
    Store.on("dataUpdated", () => this.render());

    const btnNewRel = document.getElementById("btn-new-relationship");
    const modalRel = document.getElementById("modal-new-relationship");
    const btnCloseRel = document.getElementById("btn-close-new-rel");
    const formRel = document.getElementById("form-new-relationship");

    if (btnNewRel && modalRel) {
      btnNewRel.addEventListener("click", () => {
        this.populateRelationshipDropdowns();
        modalRel.classList.add("active");
      });
    }

    if (btnCloseRel && modalRel) {
      btnCloseRel.addEventListener("click", () => modalRel.classList.remove("active"));
    }

    const btnInfer = document.getElementById("btn-infer-relationships");
    if (btnInfer) {
      btnInfer.addEventListener("click", () => this.handleInferRelationships());
    }

    const btnApproveModel = document.getElementById("btn-approve-model");
    if (btnApproveModel) {
      btnApproveModel.addEventListener("click", () => this.handleApproveModel());
    }

    if (formRel) {
      formRel.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fromTable = document.getElementById("rel-from-table").value;
        const fromCol = document.getElementById("rel-from-col").value;
        const toTable = document.getElementById("rel-to-table").value;
        const toCol = document.getElementById("rel-to-col").value;
        const card = document.getElementById("rel-cardinality").value;
        const cross = document.getElementById("rel-cross-filter").value;

        try {
          await API.addRelationship(Store.activeProjectId, {
            from_table: fromTable,
            from_column: fromCol,
            to_table: toTable,
            to_column: toCol,
            cardinality: card,
            cross_filter_direction: cross,
            is_active: true
          });
          Store.showToast("Relationship established!", "success");
          modalRel.classList.remove("active");
          await this.render();
          Store.emit("dataUpdated");
        } catch (err) {
          Store.showToast(err.message || "Failed to create relationship", "danger");
        }
      });
    }
  },

  switchTab(tabId) {
    const container = document.getElementById("view-semantic_pq");
    if (!container) return;

    container.querySelectorAll(":scope > .module-tabs .tab-btn").forEach(btn => {
      btn.classList.toggle("active", btn.getAttribute("data-tab") === tabId);
    });
    container.querySelectorAll(":scope > .tab-pane").forEach(pane => {
      pane.classList.toggle("active", pane.id === `tab-${tabId}`);
    });

    if (tabId === "power-query" && window.PowerQueryStudioModule) {
      window.PowerQueryStudioModule.render();
    } else if (tabId === "semantic-model") {
      this.render();
    }
  },

  async render() {
    if (!Store.activeProjectId) return;
    try {
      this.modelData = await API.getSemanticModel(Store.activeProjectId);
      this.renderApprovalStatus(this.modelData);
      this.renderCanvas(this.modelData);
      this.renderRelationshipsTable(this.modelData.relationships);
    } catch (err) {
      console.error("Semantic Model render error:", err);
    }
  },

  renderApprovalStatus(data) {
    const badge = document.getElementById("model-approval-badge");
    const btn = document.getElementById("btn-approve-model");
    if (badge) {
      if (data.model_approved) {
        badge.innerText = "✓ Model Approved";
        badge.className = "badge badge-success";
      } else {
        badge.innerText = "Pending Model Approval";
        badge.className = "badge badge-warning";
      }
    }
    if (btn) {
      btn.innerHTML = data.model_approved
        ? `<i data-lucide="rotate-ccw" style="width: 14px; height: 14px;"></i> Reopen Model`
        : `<i data-lucide="check-circle" style="width: 14px; height: 14px;"></i> Approve Semantic Model`;
      if (window.lucide) window.lucide.createIcons();
    }
  },

  renderCanvas(data) {
    const canvas = document.getElementById("erd-canvas");
    if (!canvas) return;

    if (!data.tables || data.tables.length === 0) {
      canvas.innerHTML = `<div style="color: var(--text-secondary); padding: 40px; text-align: center;">No tables found in this project. Upload a Tableau workbook first.</div>`;
      return;
    }

    const facts = data.tables.filter(t => t.is_fact);
    const dims = data.tables.filter(t => !t.is_fact);
    const rels = data.relationships || [];

    const renderTableCard = (tbl) => `
      <div class="card" style="margin-bottom: 0; border: 2px solid ${tbl.is_fact ? 'var(--primary)' : 'var(--border-color)'}; background: var(--surface);">
        <div style="display: flex; align-items: flex-start; justify-content: space-between; border-bottom: 1px solid var(--border-color); padding-bottom: 10px; margin-bottom: 10px;">
          <div>
            <div style="font-weight: 700; color: var(--primary); font-size: 15px;">${tbl.name}</div>
            <div style="font-size: 11px; color: var(--text-secondary);">Rec: <strong>${tbl.recommended_role || (tbl.is_fact ? "Fact" : "Dimension")}</strong></div>
          </div>
          <button class="badge ${tbl.is_fact ? 'badge-purple' : 'badge-neutral'}"
                  style="cursor: pointer; border: none;"
                  title="Click to toggle Fact / Dimension role"
                  onclick="SemanticModelModule.toggleTableRole('${tbl.id}', ${!tbl.is_fact})">
            ${tbl.is_fact ? '★ FACT' : 'DIMENSION'}
          </button>
        </div>

        <div style="font-size: 11px; color: var(--text-secondary); background: #FAF5FA; padding: 6px 8px; border-radius: 6px; margin-bottom: 10px;">
          ${tbl.recommendation_reason || "Schema topology heuristic"}
        </div>

        <div style="max-height: 180px; overflow-y: auto;">
          ${(tbl.columns && tbl.columns.length > 0)
            ? tbl.columns.map(c => `
                <div style="display: flex; align-items: center; justify-content: space-between; padding: 4px 0; font-size: 12px; border-bottom: 1px dashed #F5EFF5;">
                  <span>${c.target_column_name || c.name}</span>
                  <span style="color: var(--text-secondary); font-size: 11px;">${c.target_data_type || c.data_type}</span>
                </div>
              `).join("")
            : `<div style="font-size: 12px; color: var(--text-secondary); font-style: italic;">Physical table reference (no inline columns)</div>`
          }
        </div>
      </div>
    `;

    // Star Schema structured layout: Fact tables highlighted + Relationship summary strip + Dimension tables
    canvas.innerHTML = `
      <div style="padding: 20px;">
        ${facts.length > 0 ? `
          <div style="font-size: 11.5px; font-weight: 700; text-transform: uppercase; color: var(--primary); margin-bottom: 10px; letter-spacing: 0.6px;">
            ★ Fact Tables (Star Schema Center)
          </div>
          <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 20px; margin-bottom: 20px;">
            ${facts.map(renderTableCard).join("")}
          </div>
        ` : ""}

        ${rels.length > 0 ? `
          <div style="display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: center; padding: 12px; margin-bottom: 20px; background: #F4E8F4; border-radius: var(--radius-sm); border: 1px dashed var(--primary);">
            ${rels.map(r => `
              <span class="badge badge-purple" style="background: var(--surface); border: 1px solid var(--primary);">
                ${r.from_table}[${r.from_column}] <strong>(${r.cardinality === 'OneToMany' ? '*:1' : r.cardinality})</strong> ➜ ${r.to_table}[${r.to_column}]
              </span>
            `).join("")}
          </div>
        ` : ""}

        ${dims.length > 0 ? `
          <div style="font-size: 11.5px; font-weight: 700; text-transform: uppercase; color: var(--text-secondary); margin-bottom: 10px; letter-spacing: 0.6px;">
            Dimension / Lookup Tables
          </div>
          <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 20px;">
            ${dims.map(renderTableCard).join("")}
          </div>
        ` : ""}
      </div>
    `;
  },

  renderRelationshipsTable(relationships) {
    const tbody = document.getElementById("relationships-table-body");
    if (!tbody) return;

    if (!relationships || relationships.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-secondary); padding: 18px;">No semantic relationships defined yet. Click <strong>Auto-Infer Relationships</strong> or <strong>Add Relationship</strong>.</td></tr>`;
      return;
    }

    tbody.innerHTML = relationships.map(r => {
      const cardLabel = r.cardinality === "OneToMany" ? "One-to-Many (1:*)"
        : (r.cardinality === "OneToOne" ? "One-to-One (1:1)" : "Many-to-Many (*:*)");
      return `
        <tr>
          <td><strong>${r.from_table}</strong> [${r.from_column}]</td>
          <td style="text-align: center; color: var(--primary); font-weight: 700;">➜</td>
          <td><strong>${r.to_table}</strong> [${r.to_column}]</td>
          <td><span class="badge badge-purple">${cardLabel}</span></td>
          <td><span class="badge badge-neutral">${r.cross_filter_direction}</span></td>
          <td>
            <button class="btn btn-outline btn-sm" onclick="SemanticModelModule.deleteRel('${r.id}')" style="color: var(--danger);">Delete</button>
          </td>
        </tr>
      `;
    }).join("");
  },

  populateRelationshipDropdowns() {
    if (!this.modelData || !this.modelData.tables) return;

    const fromTblSelect = document.getElementById("rel-from-table");
    const toTblSelect = document.getElementById("rel-to-table");

    const options = this.modelData.tables.map(t => `<option value="${t.name}">${t.name}</option>`).join("");
    if (fromTblSelect) fromTblSelect.innerHTML = options;
    if (toTblSelect) toTblSelect.innerHTML = options;

    this.updateColumnDropdowns();
    if (fromTblSelect) fromTblSelect.onchange = () => this.updateColumnDropdowns();
    if (toTblSelect) toTblSelect.onchange = () => this.updateColumnDropdowns();
  },

  updateColumnDropdowns() {
    const fromTblName = document.getElementById("rel-from-table").value;
    const toTblName = document.getElementById("rel-to-table").value;

    const fromTbl = this.modelData.tables.find(t => t.name === fromTblName);
    const toTbl = this.modelData.tables.find(t => t.name === toTblName);

    const fromColSelect = document.getElementById("rel-from-col");
    const toColSelect = document.getElementById("rel-to-col");

    // Fallback to all columns if dimension table has no inline columns
    const allCols = this.modelData.tables.flatMap(t => t.columns || []);

    if (fromColSelect && fromTbl) {
      const cols = (fromTbl.columns && fromTbl.columns.length) ? fromTbl.columns : allCols;
      fromColSelect.innerHTML = cols.map(c => `<option value="${c.name}">${c.name}</option>`).join("");
    }
    if (toColSelect && toTbl) {
      const cols = (toTbl.columns && toTbl.columns.length) ? toTbl.columns : allCols;
      toColSelect.innerHTML = cols.map(c => `<option value="${c.name}">${c.name}</option>`).join("");
    }
  },

  async handleInferRelationships() {
    if (!Store.activeProjectId) return;
    try {
      const res = await API.inferRelationships(Store.activeProjectId);
      Store.showToast(res.added_count > 0 ? `Inferred ${res.added_count} new relationships!` : "No additional key matches found automatically; use Add Relationship for custom keys.", res.added_count > 0 ? "success" : "info");
      await this.render();
    } catch (err) {
      Store.showToast(err.message || "Failed to infer relationships", "danger");
    }
  },

  async handleApproveModel() {
    if (!Store.activeProjectId || !this.modelData) return;
    const nextState = !this.modelData.model_approved;
    try {
      await API.approveSemanticModel(Store.activeProjectId, nextState);
      Store.showToast(nextState ? "Semantic model approved!" : "Semantic model reopened for editing.", "success");
      await this.render();
      Store.emit("dataUpdated");
    } catch (err) {
      Store.showToast(err.message || "Approval update failed", "danger");
    }
  },

  async toggleTableRole(tableId, isFact) {
    try {
      await API.updateTableRole(Store.activeProjectId, tableId, isFact);
      Store.showToast("Table role updated!", "success");
      await this.render();
    } catch (err) {
      Store.showToast(err.message || "Failed to update role", "danger");
    }
  },

  async deleteRel(relId) {
    if (!confirm("Are you sure you want to remove this relationship?")) return;
    try {
      await API.deleteRelationship(Store.activeProjectId, relId);
      Store.showToast("Relationship deleted.", "success");
      await this.render();
    } catch (err) {
      Store.showToast(err.message || "Failed to delete relationship", "danger");
    }
  }
};

window.SemanticModelModule = SemanticModelModule;
