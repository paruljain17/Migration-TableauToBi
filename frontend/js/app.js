/**
 * BI Migration Intelligence Accelerator - Main Application Controller
 */
const App = {
  currentModule: "dashboard",

  async init() {
    Store.init();

    // Setup Navigation Listeners
    this.setupNavigation();
    this.setupProjectSelector();
    this.setupMobileMenu();

    // Initialize all consolidated modules
    if (window.NewProjectModule) window.NewProjectModule.init();
    if (window.MigrationProjectsModule) window.MigrationProjectsModule.init();
    if (window.ProjectHistoryModule) window.ProjectHistoryModule.init();
    if (window.SourceUploadModule) window.SourceUploadModule.init();
    if (window.ReportAnalyzerModule) window.ReportAnalyzerModule.init();
    if (window.FieldMappingModule) window.FieldMappingModule.init();
    if (window.DAXStudioModule) window.DAXStudioModule.init();
    if (window.SemanticModelModule) window.SemanticModelModule.init();
    if (window.PowerQueryStudioModule) window.PowerQueryStudioModule.init();
    if (window.ValidationCenterModule) window.ValidationCenterModule.init();
    if (window.MigrationAssessmentModule) window.MigrationAssessmentModule.init();
    if (window.PBIPGeneratorModule) window.PBIPGeneratorModule.init();
    if (window.SettingsModule) window.SettingsModule.init();
    if (window.DashboardModule) window.DashboardModule.init();

    // Fetch initial projects
    await this.loadProjects();

    // Initialize Lucide Icons
    if (window.lucide) {
      window.lucide.createIcons();
    }
  },

  async loadProjects() {
    try {
      const projects = await API.getProjects();
      Store.setProjects(projects);
      this.populateProjectSelector(projects);
    } catch (err) {
      console.error("Failed to load projects:", err);
    }
  },

  setupNavigation() {
    document.querySelectorAll(".nav-item[data-module]").forEach(item => {
      item.addEventListener("click", () => {
        const targetModule = item.getAttribute("data-module");
        this.switchModule(targetModule);
        // Close mobile sidebar if open
        const sidebar = document.querySelector(".app-sidebar");
        if (sidebar) sidebar.classList.remove("open");
      });
    });
  },

  setupMobileMenu() {
    const btn = document.getElementById("btn-mobile-menu");
    const sidebar = document.querySelector(".app-sidebar");
    if (btn && sidebar) {
      btn.addEventListener("click", () => sidebar.classList.toggle("open"));
    }
  },

  setupProjectSelector() {
    const select = document.getElementById("top-project-select");
    if (!select) return;

    select.addEventListener("change", (e) => {
      const selectedId = e.target.value;
      if (selectedId) {
        Store.setActiveProject(selectedId);
      }
    });

    Store.on("projectChanged", (projId) => {
      if (select.value !== projId) {
        select.value = projId;
      }
    });
  },

  populateProjectSelector(projects) {
    const select = document.getElementById("top-project-select");
    if (!select) return;

    if (!projects || projects.length === 0) {
      select.innerHTML = `<option value="">No Active Migration Project</option>`;
      return;
    }

    select.innerHTML = projects.map(p => `
      <option value="${p.id}" ${p.id === Store.activeProjectId ? 'selected' : ''}>
        ${p.name} (${p.status})
      </option>
    `).join("");
  },

  switchModule(moduleName) {
    // Support legacy aliases cleanly
    const aliasMap = {
      source_upload: { mod: "source_analyzer", tab: "upload-extract" },
      analyzer: { mod: "source_analyzer", tab: "report-analyzer" },
      semantic_model: { mod: "semantic_pq", tab: "semantic-model" },
      pq_studio: { mod: "semantic_pq", tab: "power-query" },
      assessment: { mod: "report_export", tab: "readiness-report" },
      pbip_generator: { mod: "report_export", tab: "pbip-export" },
      project_history: { mod: "migration_projects", tab: "project-history" }
    };

    let resolvedModule = moduleName;
    let resolvedTab = null;
    if (aliasMap[moduleName]) {
      resolvedModule = aliasMap[moduleName].mod;
      resolvedTab = aliasMap[moduleName].tab;
    }

    this.currentModule = resolvedModule;

    // Update Sidebar Active Class
    document.querySelectorAll(".nav-item[data-module]").forEach(item => {
      item.classList.toggle("active", item.getAttribute("data-module") === resolvedModule);
    });

    // Update Workspace Viewport
    document.querySelectorAll(".module-view").forEach(view => {
      view.classList.toggle("active", view.id === `view-${resolvedModule}`);
    });

    // Re-render target module
    if (resolvedModule === "dashboard" && window.DashboardModule) {
      window.DashboardModule.render();
    } else if (resolvedModule === "migration_projects" && window.MigrationProjectsModule) {
      window.MigrationProjectsModule.render();
      if (resolvedTab) window.MigrationProjectsModule.switchTab(resolvedTab);
    } else if (resolvedModule === "source_analyzer") {
      if (window.SourceUploadModule) {
        window.SourceUploadModule.refreshSummary();
        if (resolvedTab) window.SourceUploadModule.switchTab(resolvedTab);
      }
      if (window.ReportAnalyzerModule) window.ReportAnalyzerModule.render();
    } else if (resolvedModule === "field_mapping" && window.FieldMappingModule) {
      window.FieldMappingModule.render();
    } else if (resolvedModule === "dax_studio" && window.DAXStudioModule) {
      window.DAXStudioModule.render();
    } else if (resolvedModule === "semantic_pq") {
      if (window.SemanticModelModule) {
        window.SemanticModelModule.render();
        if (resolvedTab) window.SemanticModelModule.switchTab(resolvedTab);
      }
      if (window.PowerQueryStudioModule) window.PowerQueryStudioModule.render();
    } else if (resolvedModule === "validation" && window.ValidationCenterModule) {
      window.ValidationCenterModule.render();
    } else if (resolvedModule === "report_export") {
      if (window.MigrationAssessmentModule) {
        window.MigrationAssessmentModule.render();
        if (resolvedTab) window.MigrationAssessmentModule.switchTab(resolvedTab);
      }
      if (window.PBIPGeneratorModule) window.PBIPGeneratorModule.render();
    } else if (resolvedModule === "settings" && window.SettingsModule) {
      window.SettingsModule.loadSettings();
    }

    // Re-create icons if needed
    if (window.lucide) {
      window.lucide.createIcons();
    }
  }
};

window.App = App;

document.addEventListener("DOMContentLoaded", () => {
  App.init();
});
