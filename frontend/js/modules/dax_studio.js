/**
 * Module 5: DAX Conversion Studio Controller
 * Original expression, classification, complexity, semantic warnings,
 * Rule Engine & Azure OpenAI translation, manual editing, and approval workflow.
 */
const DAXStudioModule = {
  calculations: [],
  selectedCalc: null,
  currentFilter: "all",

  async init() {
    Store.on("projectChanged", () => this.render());
    Store.on("dataUpdated", () => this.render());

    const filterType = document.getElementById("dax-calc-filter");
    if (filterType) {
      filterType.addEventListener("change", (e) => {
        this.currentFilter = e.target.value;
        this.filterList(this.currentFilter);
      });
    }

    const btnBatch = document.getElementById("btn-dax-batch-convert");
    if (btnBatch) btnBatch.addEventListener("click", () => this.handleBatchConvert());

    const btnApproveAll = document.getElementById("btn-dax-approve-all");
    if (btnApproveAll) btnApproveAll.addEventListener("click", () => this.handleApproveAll());

    const btnAI = document.getElementById("btn-dax-ai-translate");
    if (btnAI) btnAI.addEventListener("click", () => this.handleConvertSingle("ai"));

    const btnRule = document.getElementById("btn-dax-rule-convert");
    if (btnRule) btnRule.addEventListener("click", () => this.handleConvertSingle("rule"));

    const btnSave = document.getElementById("btn-dax-save");
    if (btnSave) btnSave.addEventListener("click", () => this.handleSave());

    const btnApprove = document.getElementById("btn-dax-approve");
    if (btnApprove) btnApprove.addEventListener("click", () => this.handleApproval("Approved"));

    const btnFlagReview = document.getElementById("btn-dax-flag-review");
    if (btnFlagReview) btnFlagReview.addEventListener("click", () => this.handleApproval("Needs Review"));
  },

  async render() {
    if (!Store.activeProjectId) return;
    try {
      const prevSelectedId = this.selectedCalc ? this.selectedCalc.id : null;
      this.calculations = await API.getCalculations(Store.activeProjectId);
      this.filterList(this.currentFilter);
      if (this.calculations.length > 0) {
        const toSelect = (prevSelectedId && this.calculations.find(c => c.id === prevSelectedId))
          ? prevSelectedId
          : this.calculations[0].id;
        this.selectCalculation(toSelect);
      } else {
        this.clearStudio();
      }
    } catch (err) {
      console.error("DAX Studio render error:", err);
    }
  },

  renderList(calcs) {
    const listEl = document.getElementById("dax-calc-list");
    if (!listEl) return;

    if (!calcs || calcs.length === 0) {
      listEl.innerHTML = `<div style="color: var(--text-secondary); padding: 18px; text-align: center;">No calculations found.</div>`;
      return;
    }

    listEl.innerHTML = calcs.map(c => {
      const approval = c.approval_status || "Pending";
      const appColor = approval === "Approved" ? "var(--success)" : (approval === "Needs Review" ? "var(--warning)" : "var(--text-secondary)");
      const warnCount = (c.semantic_warnings || []).length;

      return `
        <div class="calc-list-item ${this.selectedCalc && this.selectedCalc.id === c.id ? 'active' : ''}"
             onclick="DAXStudioModule.selectCalculation('${c.id}')"
             style="padding: 12px 14px; border-bottom: 1px solid var(--border-color); cursor: pointer; transition: background 0.15s ease;">
          <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 4px;">
            <div style="font-weight: 600; font-size: 13.5px; color: var(--text-main);">${c.caption}</div>
            <span class="badge ${c.calc_type === 'LOD' ? 'badge-purple' : 'badge-neutral'}">${c.calc_type}</span>
          </div>
          <div style="display: flex; align-items: center; justify-content: space-between; font-size: 11.5px; color: var(--text-secondary);">
            <span style="color: ${appColor}; font-weight: 600;">${approval}${warnCount ? ` • ${warnCount} warn` : ""}</span>
            <span style="color: var(--success); font-weight: 600;">${c.confidence_score}%</span>
          </div>
        </div>
      `;
    }).join("");
  },

  selectCalculation(calcId) {
    this.selectedCalc = this.calculations.find(c => c.id === calcId) || null;
    this.filterList(this.currentFilter);

    if (!this.selectedCalc) {
      this.clearStudio();
      return;
    }

    const c = this.selectedCalc;
    document.getElementById("dax-current-name").innerText = c.caption;
    document.getElementById("dax-current-type").innerText = c.calc_type;
    document.getElementById("dax-current-complexity").innerText = c.complexity || "Low";
    document.getElementById("dax-current-method").innerText = c.conversion_method || "Rule Engine";
    document.getElementById("dax-current-confidence").innerText = `${c.confidence_score}%`;

    const approvalEl = document.getElementById("dax-current-approval");
    if (approvalEl) {
      const st = c.approval_status || "Pending";
      approvalEl.innerText = st;
      approvalEl.className = `badge ${st === "Approved" ? "badge-success" : (st === "Needs Review" ? "badge-warning" : "badge-neutral")}`;
    }

    document.getElementById("dax-source-formula").value = c.formula;
    document.getElementById("dax-target-code").value = c.converted_dax || "";
    document.getElementById("dax-notes-text").innerText = c.notes || "Standard deterministic formula translation.";

    this.renderSemanticWarnings(c.semantic_warnings || []);
  },

  renderSemanticWarnings(warnings) {
    const el = document.getElementById("dax-warnings-list");
    if (!el) return;

    if (!warnings || warnings.length === 0) {
      el.innerHTML = `<span class="badge badge-success">✓ No DAX syntax or semantic warnings detected</span>`;
      return;
    }

    el.innerHTML = warnings.map(w => `
      <div style="display: flex; align-items: flex-start; gap: 8px; padding: 6px 0; border-bottom: 1px dashed var(--border-color); font-size: 12.5px;">
        <span class="badge ${w.severity === 'Error' ? 'badge-danger' : 'badge-warning'}">${w.severity}</span>
        <div>
          <strong>${w.category}:</strong> ${w.message}
          <div style="color: var(--text-secondary); font-size: 11.5px;">${w.remediation || ""}</div>
        </div>
      </div>
    `).join("");
  },

  clearStudio() {
    document.getElementById("dax-current-name").innerText = "No Calculation Selected";
    document.getElementById("dax-source-formula").value = "";
    document.getElementById("dax-target-code").value = "";
    document.getElementById("dax-notes-text").innerText = "-";
    this.renderSemanticWarnings([]);
  },

  filterList(type) {
    if (type === "all") {
      this.renderList(this.calculations);
    } else if (type === "Needs Review") {
      this.renderList(this.calculations.filter(c => c.approval_status === "Needs Review" || c.status === "Needs Review"));
    } else {
      const filtered = this.calculations.filter(c => c.calc_type.toLowerCase().includes(type.toLowerCase()));
      this.renderList(filtered);
    }
  },

  async handleConvertSingle(mode) {
    if (!this.selectedCalc || !Store.activeProjectId) return;
    try {
      Store.showToast(`Translating '${this.selectedCalc.caption}' via ${mode.toUpperCase()}...`, "info");
      const res = await API.convertCalculation(Store.activeProjectId, this.selectedCalc.id, mode);
      Store.showToast("Calculation translated successfully!", "success");

      this.selectedCalc.converted_dax = res.dax;
      this.selectedCalc.conversion_method = res.method;
      this.selectedCalc.confidence_score = res.confidence_score;
      this.selectedCalc.notes = res.notes;
      this.selectedCalc.complexity = res.complexity || this.selectedCalc.complexity;
      this.selectedCalc.semantic_warnings = res.semantic_warnings || [];

      this.selectCalculation(this.selectedCalc.id);
      Store.emit("dataUpdated");
    } catch (err) {
      Store.showToast(err.message || "Translation failed", "danger");
    }
  },

  async handleBatchConvert() {
    if (!Store.activeProjectId) return;
    try {
      Store.showToast("Batch converting all calculations...", "info");
      const res = await API.batchConvert(Store.activeProjectId, "auto");
      Store.showToast(`Batch converted ${res.converted_count} calculations!`, "success");
      await this.render();
      Store.emit("dataUpdated");
    } catch (err) {
      Store.showToast(err.message || "Batch conversion failed", "danger");
    }
  },

  async handleSave() {
    if (!this.selectedCalc || !Store.activeProjectId) return;
    const newDax = document.getElementById("dax-target-code").value;

    try {
      await API.updateCalculation(Store.activeProjectId, this.selectedCalc.id, {
        converted_dax: newDax,
        notes: "Manually customized & approved in DAX Conversion Studio"
      });
      Store.showToast("DAX Measure saved & approved!", "success");
      await this.render();
      Store.emit("dataUpdated");
    } catch (err) {
      Store.showToast(err.message || "Failed to save calculation", "danger");
    }
  },

  async handleApproval(status) {
    if (!this.selectedCalc || !Store.activeProjectId) return;
    try {
      await API.approveCalculation(Store.activeProjectId, this.selectedCalc.id, status);
      Store.showToast(`Calculation marked as '${status}'.`, "success");
      await this.render();
      Store.emit("dataUpdated");
    } catch (err) {
      Store.showToast(err.message || "Approval update failed", "danger");
    }
  },

  async handleApproveAll() {
    if (!Store.activeProjectId) return;
    try {
      const res = await API.approveAllCalculations(Store.activeProjectId);
      Store.showToast(`Approved ${res.approved_count} DAX calculations!`, "success");
      await this.render();
      Store.emit("dataUpdated");
    } catch (err) {
      Store.showToast(err.message || "Bulk approval failed", "danger");
    }
  }
};

window.DAXStudioModule = DAXStudioModule;
