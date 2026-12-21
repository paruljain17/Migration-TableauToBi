/**
 * Module 3: Source File Upload & Extraction Controller
 * Operates inside the consolidated Source Upload & Analyzer module.
 */
const SourceUploadModule = {
  init() {
    this.setupDropzone();
    Store.on("projectChanged", () => this.refreshSummary());
    Store.on("dataUpdated", () => this.refreshSummary());
  },

  switchTab(tabId) {
    const container = document.getElementById("view-source_analyzer");
    if (!container) return;

    container.querySelectorAll(":scope > .module-tabs .tab-btn").forEach(btn => {
      btn.classList.toggle("active", btn.getAttribute("data-tab") === tabId);
    });
    container.querySelectorAll(":scope > .tab-pane").forEach(pane => {
      pane.classList.toggle("active", pane.id === `tab-${tabId}`);
    });

    if (tabId === "report-analyzer" && window.ReportAnalyzerModule) {
      window.ReportAnalyzerModule.render();
    }
  },

  setupDropzone() {
    const dropzone = document.getElementById("upload-dropzone");
    const fileInput = document.getElementById("file-input");

    if (!dropzone || !fileInput) return;

    dropzone.addEventListener("click", (e) => {
      if (e.target.tagName !== "BUTTON") {
        fileInput.click();
      }
    });

    dropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropzone.style.borderColor = "var(--primary)";
      dropzone.style.backgroundColor = "#F9EFF9";
    });

    dropzone.addEventListener("dragleave", () => {
      dropzone.style.borderColor = "var(--border-color)";
      dropzone.style.backgroundColor = "var(--surface)";
    });

    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.style.borderColor = "var(--border-color)";
      dropzone.style.backgroundColor = "var(--surface)";

      if (e.dataTransfer.files.length > 0) {
        this.handleFileUpload(e.dataTransfer.files[0]);
      }
    });

    fileInput.addEventListener("change", (e) => {
      if (e.target.files.length > 0) {
        this.handleFileUpload(e.target.files[0]);
        fileInput.value = "";
      }
    });
  },

  async handleFileUpload(file) {
    const ext = file.name.split(".").pop().toLowerCase();
    if (!["twb", "twbx"].includes(ext)) {
      Store.showToast("File validation failed: Only .twb and .twbx files are supported.", "danger");
      return;
    }

    const statusEl = document.getElementById("upload-status-indicator");
    if (statusEl) statusEl.style.display = "block";

    try {
      const asNewProj = document.getElementById("upload-as-new-project")?.checked;
      let targetProjectId = Store.activeProjectId;

      if (!targetProjectId || asNewProj) {
        const cleanTitle = file.name.replace(/\.(twbx|twb)$/i, "").trim() || "Tableau Migration Project";
        const created = await API.createProject({
          name: cleanTitle,
          source_platform: "Tableau",
          target_platform: "Power BI",
          target_mode: "PBIP",
          owner: "BI Architect",
          description: `Migration project for uploaded workbook: ${file.name}`
        });
        targetProjectId = created.id;
        Store.setActiveProject(targetProjectId);
        if (window.App && typeof App.loadProjects === "function") {
          await App.loadProjects();
        }
      }

      const formData = new FormData();
      formData.append("file", file);
      formData.append("replace_existing", "true");

      Store.showToast(`Decompiling & analyzing ${file.name}...`, "info");
      const res = await API.uploadFile(targetProjectId, formData);
      Store.showToast(`Workbook parsed successfully: ${res.summary.total_calculations} calculations extracted!`, "success");
      this.displaySummary(res.summary, file.name);
      await this.renderUploadedFiles();
      if (window.App && typeof App.loadProjects === "function") {
        await App.loadProjects();
      }
      Store.emit("dataUpdated");
    } catch (err) {
      Store.showToast(err.message || "File upload failed", "danger");
    } finally {
      if (statusEl) statusEl.style.display = "none";
    }
  },

  displaySummary(summary, filename) {
    const card = document.getElementById("upload-summary-card");
    if (!card) return;

    card.style.display = "block";
    document.getElementById("summary-filename").innerText = filename;
    document.getElementById("sum-datasources").innerText = summary.total_datasources ?? 0;
    document.getElementById("sum-tables").innerText = summary.total_tables ?? 0;
    document.getElementById("sum-columns").innerText = summary.total_columns ?? 0;
    document.getElementById("sum-calculations").innerText = summary.total_calculations ?? 0;
    document.getElementById("sum-worksheets").innerText = summary.total_worksheets ?? 0;
    document.getElementById("sum-dashboards").innerText = summary.total_dashboards ?? 0;
  },

  async renderUploadedFiles() {
    const tbody = document.getElementById("uploaded-files-body");
    if (!tbody || !Store.activeProjectId) return;

    try {
      const files = await API.getUploadedFiles(Store.activeProjectId);
      if (!files || files.length === 0) {
        tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-secondary); padding: 20px;">No Tableau workbooks uploaded for this project yet.</td></tr>`;
        return;
      }

      tbody.innerHTML = files.map(f => {
        const sizeKb = (f.file_size / 1024).toFixed(1);
        const dt = new Date(f.uploaded_at).toLocaleString();
        return `
          <tr>
            <td><strong>${f.filename}</strong></td>
            <td><span class="badge badge-purple">${(f.file_type || ".twb").toUpperCase()}</span></td>
            <td>${sizeKb} KB</td>
            <td><span class="badge badge-success">✓ Validated & Parsed</span></td>
            <td style="font-size: 12.5px;">${f.datasources_count} DS • ${f.worksheets_count} Sheets • ${f.calculations_count} Calcs</td>
            <td style="font-size: 12px; color: var(--text-secondary);">${dt}</td>
          </tr>
        `;
      }).join("");
    } catch (e) {
      console.error("Failed to fetch uploaded files:", e);
    }
  },

  async refreshSummary() {
    if (!Store.activeProjectId) return;
    await this.renderUploadedFiles();
    try {
      const data = await API.getReportAnalysis(Store.activeProjectId);
      const newProjCb = document.getElementById("upload-as-new-project");
      if (newProjCb) {
        newProjCb.checked = !!(data && data.uploaded_files && data.uploaded_files.length > 0);
      }
      if (data && data.datasources && data.datasources.length > 0) {
        const latestName = (data.uploaded_files && data.uploaded_files[0])
          ? data.uploaded_files[0].filename
          : "Active Tableau Workbook";
        this.displaySummary({
          total_datasources: data.datasources.length,
          total_tables: data.tables.length,
          total_columns: data.columns_count,
          total_calculations: Object.values(data.calculation_types || {}).reduce((a, b) => a + b, 0),
          total_worksheets: data.worksheets.length,
          total_dashboards: data.dashboards.length
        }, latestName);
      } else {
        const card = document.getElementById("upload-summary-card");
        if (card) card.style.display = "none";
      }
    } catch (e) {
      // Ignore if new project
    }
  }
};

window.SourceUploadModule = SourceUploadModule;
