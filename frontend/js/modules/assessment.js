/**
 * Module 8: Migration Report & Export Controller (Assessment + Generated Code + Reports)
 * Consolidates Readiness Assessment, Coverage, Unsupported Feature Summary,
 * Generated DAX/M/TMDL previews, and PDF/Excel/HTML report exports.
 */
const MigrationAssessmentModule = {
  assessmentData: null,

  async init() {
    Store.on("projectChanged", () => this.render());
    Store.on("dataUpdated", () => this.render());

    const btnExportHtml = document.getElementById("btn-export-dossier");
    if (btnExportHtml) btnExportHtml.addEventListener("click", () => this.exportDossier());

    const btnExportPdf = document.getElementById("btn-export-pdf");
    if (btnExportPdf) btnExportPdf.addEventListener("click", () => this.exportPdf());

    const btnExportExcel = document.getElementById("btn-export-excel");
    if (btnExportExcel) btnExportExcel.addEventListener("click", () => this.exportExcel());
  },

  switchTab(tabId) {
    const container = document.getElementById("view-report_export");
    if (!container) return;

    container.querySelectorAll(":scope > .module-tabs .tab-btn").forEach(btn => {
      btn.classList.toggle("active", btn.getAttribute("data-tab") === tabId);
    });
    container.querySelectorAll(":scope > .tab-pane").forEach(pane => {
      pane.classList.toggle("active", pane.id === `tab-${tabId}`);
    });

    if (tabId === "pbip-export" && window.PBIPGeneratorModule) {
      window.PBIPGeneratorModule.render();
    } else {
      this.render();
    }
  },

  switchCodeTab(codeType) {
    const parent = document.getElementById("tab-generated-code");
    if (!parent) return;

    parent.querySelectorAll(".subtab-btn").forEach(btn => {
      btn.classList.toggle("active", btn.getAttribute("data-codetab") === codeType);
    });
    parent.querySelectorAll(".code-preview-pane").forEach(pane => {
      pane.style.display = pane.id === `code-pane-${codeType}` ? "block" : "none";
    });
  },

  copyCode(textareaId) {
    const el = document.getElementById(textareaId);
    if (!el) return;
    navigator.clipboard.writeText(el.value);
    Store.showToast("Code copied to clipboard!", "success");
  },

  async render() {
    if (!Store.activeProjectId) return;
    try {
      this.assessmentData = await API.getAssessment(Store.activeProjectId);
      this.renderScorecard(this.assessmentData);
      this.renderParityMatrix(this.assessmentData.parity_matrix);
      this.renderUnsupportedSummary(this.assessmentData.unsupported_features || []);
      this.renderCodePreviews(this.assessmentData.generated_artifacts_preview || {});
    } catch (err) {
      console.error("Assessment render error:", err);
    }
  },

  renderScorecard(data) {
    if (!data) return;
    document.getElementById("assess-feasibility-score").innerText = `${data.feasibility_score}%`;
    document.getElementById("assess-complexity-tier").innerText = data.complexity_tier;

    const eff = data.effort_estimation || {};
    document.getElementById("assess-manual-hours").innerText = `${eff.manual_hours || 0} hrs`;
    document.getElementById("assess-accelerated-hours").innerText = `${eff.accelerated_hours || 0} hrs`;
    document.getElementById("assess-hours-saved").innerText = `${eff.hours_saved || 0} hrs`;
    document.getElementById("assess-reduction-pct").innerText = `${eff.effort_reduction_percentage || 0}%`;

    const calcs = data.calculation_breakdown || {};
    document.getElementById("assess-calc-summary").innerText =
      `${calcs.total || 0} Total (${calcs.lod || 0} LODs, ${calcs.table_calculations || 0} Table Calcs, ${calcs.conditional || 0} Conditional)`;

    const cov = data.conversion_coverage || {};
    const convPctEl = document.getElementById("assess-conversion-coverage");
    const convSubEl = document.getElementById("assess-conversion-sub");
    if (convPctEl) convPctEl.innerText = `${cov.conversion_percentage ?? 0}%`;
    if (convSubEl) convSubEl.innerText = `${cov.converted_calculations ?? 0}/${cov.total_calculations ?? 0} Calcs • ${cov.approved_fields ?? 0}/${cov.total_fields ?? 0} Fields Approved`;

    const val = data.validation_coverage || {};
    const valPctEl = document.getElementById("assess-validation-coverage");
    const valSubEl = document.getElementById("assess-validation-sub");
    if (valPctEl) valPctEl.innerText = `${val.validation_pass_percentage ?? 0}%`;
    if (valSubEl) valSubEl.innerText = `${val.resolved_validations ?? 0}/${val.total_validations ?? 0} Resolved • ${val.flagged_errors ?? 0} Errors`;
  },

  renderParityMatrix(matrix) {
    const tbody = document.getElementById("parity-table-body");
    if (!tbody) return;

    if (!matrix || matrix.length === 0) {
      tbody.innerHTML = `<tr><td colspan="4" style="text-align: center; color: var(--text-secondary); padding: 18px;">No parity data available.</td></tr>`;
      return;
    }

    tbody.innerHTML = matrix.map(m => `
      <tr>
        <td><strong>${m.feature}</strong></td>
        <td><span class="badge badge-neutral">${m.tableau_status}</span></td>
        <td>${m.powerbi_status}</td>
        <td><span class="badge badge-success">${m.fidelity}</span></td>
      </tr>
    `).join("");
  },

  renderUnsupportedSummary(features) {
    const tbody = document.getElementById("assess-unsupported-body");
    if (!tbody) return;

    if (!features || features.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--success); padding: 18px; font-weight: 600;">✓ No unsupported Tableau features flagged for this project.</td></tr>`;
      return;
    }

    tbody.innerHTML = features.map(f => {
      const sevClass = f.severity === "High" ? "badge-danger" : (f.severity === "Warning" ? "badge-warning" : "badge-purple");
      return `
        <tr>
          <td><strong>${f.entity}</strong></td>
          <td><span class="badge badge-neutral">${f.category}</span></td>
          <td><span class="badge ${sevClass}">${f.severity}</span></td>
          <td>${f.tableau_feature}</td>
          <td style="font-size: 12.5px; color: var(--text-secondary);">${f.recommendation}</td>
        </tr>
      `;
    }).join("");
  },

  renderCodePreviews(artifacts) {
    const daxEl = document.getElementById("export-preview-dax");
    const mEl = document.getElementById("export-preview-m");
    const tmdlEl = document.getElementById("export-preview-tmdl");

    if (daxEl) daxEl.value = artifacts.dax || "// No DAX measures generated yet.";
    if (mEl) mEl.value = artifacts.power_query_m || "// No Power Query M scripts generated yet.";
    if (tmdlEl) tmdlEl.value = artifacts.tmdl || "// No TMDL definitions generated yet.";
  },

  exportDossier() {
    if (!Store.activeProjectId) return;
    window.open(API.getHtmlReportUrl(Store.activeProjectId), "_blank");
  },

  exportPdf() {
    if (!Store.activeProjectId) {
      Store.showToast("Please select a project first.", "warning");
      return;
    }
    Store.showToast("Generating PDF Migration Report...", "info");
    window.location.href = API.getPdfReportUrl(Store.activeProjectId);
  },

  exportExcel() {
    if (!Store.activeProjectId) {
      Store.showToast("Please select a project first.", "warning");
      return;
    }
    Store.showToast("Generating Excel (.xlsx) Migration Workbook...", "info");
    window.location.href = API.getExcelReportUrl(Store.activeProjectId);
  }
};

window.MigrationAssessmentModule = MigrationAssessmentModule;
