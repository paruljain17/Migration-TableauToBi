/**
 * Module 8: Power Query M Studio Controller
 */
const PowerQueryStudioModule = {
  tables: [],
  selectedTable: null,

  async init() {
    Store.on("projectChanged", () => this.render());
    Store.on("dataUpdated", () => this.render());

    const btnCopy = document.getElementById("btn-pq-copy");
    if (btnCopy) {
      btnCopy.addEventListener("click", () => this.handleCopy());
    }

    const btnRegen = document.getElementById("btn-pq-regenerate");
    if (btnRegen) {
      btnRegen.addEventListener("click", () => this.handleRegenerate());
    }

    const btnSave = document.getElementById("btn-pq-save");
    if (btnSave) {
      btnSave.addEventListener("click", () => this.handleSave());
    }

    const btnDownload = document.getElementById("btn-pq-download");
    if (btnDownload) {
      btnDownload.addEventListener("click", () => this.handleDownload());
    }
  },

  async render() {
    if (!Store.activeProjectId) return;
    try {
      this.tables = await API.getPowerQueryScripts(Store.activeProjectId);
      this.renderTableTabs(this.tables);
      if (this.tables.length > 0) {
        this.selectTable(this.tables[0].id);
      } else {
        this.selectedTable = null;
        const curEl = document.getElementById("pq-current-table");
        const edEl = document.getElementById("pq-editor-area");
        if (curEl) curEl.innerText = "No tables available";
        if (edEl) edEl.value = "";
      }
    } catch (err) {
      console.error("Power Query Studio render error:", err);
    }
  },

  renderTableTabs(tables) {
    const tabsContainer = document.getElementById("pq-table-tabs");
    if (!tabsContainer) return;

    if (!tables || tables.length === 0) {
      tabsContainer.innerHTML = `<div style="color: var(--text-secondary); padding: 8px;">No tables available.</div>`;
      return;
    }

    tabsContainer.innerHTML = tables.map(t => `
      <button class="btn btn-outline btn-sm ${this.selectedTable && this.selectedTable.id === t.id ? 'btn-primary' : ''}"
              onclick="PowerQueryStudioModule.selectTable('${t.id}')">
        ${t.name}
      </button>
    `).join("");
  },

  selectTable(tableId) {
    this.selectedTable = this.tables.find(t => t.id === tableId) || null;
    this.renderTableTabs(this.tables);

    if (!this.selectedTable) return;
    document.getElementById("pq-current-table").innerText = this.selectedTable.name;
    document.getElementById("pq-editor-area").value = this.selectedTable.powerquery_m || "";
  },

  handleCopy() {
    const code = document.getElementById("pq-editor-area").value;
    navigator.clipboard.writeText(code);
    Store.showToast("Power Query M code copied to clipboard!", "success");
  },

  handleDownload() {
    if (!this.selectedTable) return;
    const code = document.getElementById("pq-editor-area").value;
    const blob = new Blob([code], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${this.selectedTable.name}.m`;
    a.click();
    URL.revokeObjectURL(url);
    Store.showToast(`Downloaded ${this.selectedTable.name}.m`, "success");
  },

  async handleRegenerate() {
    if (!Store.activeProjectId) return;
    try {
      Store.showToast("Regenerating Power Query M scripts...", "info");
      await API.regeneratePowerQuery(Store.activeProjectId);
      Store.showToast("Power Query M regenerated with latest mappings!", "success");
      await this.render();
    } catch (err) {
      Store.showToast(err.message || "Regeneration failed", "danger");
    }
  },

  async handleSave() {
    if (!this.selectedTable || !Store.activeProjectId) return;
    const mCode = document.getElementById("pq-editor-area").value;

    try {
      await API.updateTableM(Store.activeProjectId, this.selectedTable.id, mCode);
      Store.showToast("Power Query script saved!", "success");
      this.selectedTable.powerquery_m = mCode;
    } catch (err) {
      Store.showToast(err.message || "Failed to save script", "danger");
    }
  }
};

window.PowerQueryStudioModule = PowerQueryStudioModule;
