/**
 * Module 8 (Tab 3): Power BI Asset Generator Controller
 * Handles PBIP manifest preview and actual PBIP archive generation/download.
 */
const PBIPGeneratorModule = {
  previewData: null,

  async init() {
    Store.on("projectChanged", () => this.render());
    Store.on("dataUpdated", () => this.render());

    const btnDownload = document.getElementById("btn-download-pbip");
    if (btnDownload) {
      btnDownload.addEventListener("click", () => this.handleDownload());
    }

    const btnHeaderExport = document.getElementById("btn-header-export-pbip");
    if (btnHeaderExport) {
      btnHeaderExport.addEventListener("click", () => this.handleHeaderExport());
    }
  },

  async render() {
    if (!Store.activeProjectId) return;
    try {
      this.previewData = await API.getGeneratedAssetsPreview(Store.activeProjectId);
      this.renderSummary(this.previewData.summary);
      this.renderFileTree(this.previewData.files);
    } catch (err) {
      console.error("Asset Generator render error:", err);
    }
  },

  renderSummary(summary) {
    if (!summary) return;
    document.getElementById("gen-summary-tables").innerText = summary.tables;
    document.getElementById("gen-summary-measures").innerText = summary.measures;
    document.getElementById("gen-summary-relationships").innerText = summary.relationships;
    document.getElementById("gen-summary-pages").innerText = summary.visual_pages;
  },

  renderFileTree(files) {
    const listEl = document.getElementById("pbip-file-tree");
    if (!listEl) return;

    if (!files || files.length === 0) {
      listEl.innerHTML = `<div style="color: var(--text-secondary); padding: 18px;">No files prepared.</div>`;
      return;
    }

    listEl.innerHTML = files.map(f => `
      <div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px 16px; padding: 12px 16px; border-bottom: 1px solid var(--border-color); font-size: 13px;">
        <div style="display: flex; align-items: center; gap: 10px; min-width: 0; flex: 1 1 260px;">
          <span style="color: var(--primary); font-family: var(--font-mono); font-weight: 600; word-break: break-all;">${f.path}</span>
        </div>
        <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap; justify-content: flex-end;">
          <span style="color: var(--text-secondary); font-size: 12px;">${f.description}</span>
          <span class="badge badge-purple" style="flex-shrink: 0;">${f.type}</span>
        </div>
      </div>
    `).join("");
  },

  handleHeaderExport() {
    if (!Store.activeProjectId) {
      Store.showToast("Please select or create a migration project first.", "warning");
      return;
    }
    // Switch to Report & Export PBIP tab so user sees manifest, and immediately trigger actual PBIP download
    if (window.App) {
      window.App.switchModule("report_export");
    }
    if (window.MigrationAssessmentModule) {
      window.MigrationAssessmentModule.switchTab("pbip-export");
    }
    this.handleDownload();
  },

  handleDownload() {
    if (!Store.activeProjectId) {
      Store.showToast("Please select a migration project first.", "warning");
      return;
    }
    Store.showToast("Compiling PBIP project archive (.pbip + TMDL + model.bim)...", "info");
    const downloadUrl = API.getDownloadUrl(Store.activeProjectId);
    window.location.href = downloadUrl;
    setTimeout(async () => {
      Store.showToast("PBIP Project ZIP download started! Open the .pbip file in Power BI Desktop.", "success");
      if (window.App) await window.App.loadProjects();
      Store.emit("dataUpdated");
    }, 1500);
  }
};

window.PBIPGeneratorModule = PBIPGeneratorModule;
