/**
 * Module 2: Migration Projects & Project History Controller
 * Consolidates Project Management Portfolio + Project History & Audit Trail.
 */
const MigrationProjectsModule = {
  projects: [],
  activeTab: "projects-list",

  async init() {
    Store.on("projectsLoaded", () => this.render());
    Store.on("projectChanged", () => this.render());
    Store.on("dataUpdated", () => this.render());

    const btnCreate = document.getElementById("btn-projects-create");
    if (btnCreate) {
      btnCreate.addEventListener("click", () => {
        const modal = document.getElementById("modal-new-project");
        if (modal) modal.classList.add("active");
      });
    }
  },

  switchTab(tabId) {
    this.activeTab = tabId;
    const container = document.getElementById("view-migration_projects");
    if (!container) return;

    container.querySelectorAll(".tab-btn[data-tab]").forEach(btn => {
      btn.classList.toggle("active", btn.getAttribute("data-tab") === tabId);
    });
    container.querySelectorAll(".tab-pane").forEach(pane => {
      pane.classList.toggle("active", pane.id === `tab-${tabId}`);
    });

    if (tabId === "project-history" && window.ProjectHistoryModule) {
      window.ProjectHistoryModule.render();
    }
  },

  async render() {
    try {
      this.projects = await API.getProjects();
      this.renderProjectsTable(this.projects);
      if (window.ProjectHistoryModule) {
        await window.ProjectHistoryModule.render();
      }
    } catch (err) {
      console.error("MigrationProjects render error:", err);
    }
  },

  renderProjectsTable(projects) {
    const tbody = document.getElementById("projects-portfolio-body");
    if (!tbody) return;

    if (!projects || projects.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; color: var(--text-secondary); padding: 28px;">No migration projects found. Click <strong>New Project</strong> to create one.</td></tr>`;
      return;
    }

    tbody.innerHTML = projects.map(p => {
      const isCurrent = p.id === Store.activeProjectId;
      const dt = p.created_at ? new Date(p.created_at).toLocaleDateString() : "-";
      let statusBadge = "badge-neutral";
      if (p.status === "Completed") statusBadge = "badge-success";
      else if (p.status === "In Progress" || p.status === "Validating") statusBadge = "badge-warning";
      else if (p.status === "Failed") statusBadge = "badge-danger";

      return `
        <tr style="${isCurrent ? 'background-color: #FAF5FA;' : ''}">
          <td>
            <div style="font-weight: 700; color: var(--primary); font-size: 14px;">
              ${p.name}
              ${isCurrent ? '<span class="badge badge-purple" style="margin-left: 6px; font-size: 10px;">Active</span>' : ''}
            </div>
            <div style="font-size: 12px; color: var(--text-secondary);">${p.description || "Enterprise BI Migration Workspace"}</div>
          </td>
          <td>
            <span class="badge badge-neutral">${p.source_platform} → ${p.target_platform}</span>
            <div style="font-size: 11px; color: var(--text-secondary); margin-top: 3px;">Mode: ${p.target_mode || "Import"}</div>
          </td>
          <td><strong>${p.owner || "Admin"}</strong></td>
          <td><span class="badge ${statusBadge}">${p.status}</span></td>
          <td style="font-size: 12.5px;">
            <div><strong>${p.files_count || 0}</strong> Workbooks • <strong>${p.calculations_count || 0}</strong> Calcs</div>
            <div style="color: var(--text-secondary); font-size: 11.5px;">${p.worksheets_count || 0} Sheets • ${p.pending_validations_count || 0} Pending Flags</div>
          </td>
          <td style="font-size: 12px; color: var(--text-secondary);">${dt}</td>
          <td>
            <div style="display: flex; gap: 6px; flex-wrap: wrap;">
              <button class="btn ${isCurrent ? 'btn-primary' : 'btn-outline'} btn-sm" onclick="MigrationProjectsModule.openWorkspace('${p.id}')">
                ${isCurrent ? 'Active' : 'Open'}
              </button>
              <button class="btn btn-outline btn-sm" onclick="MigrationProjectsModule.viewHistory('${p.id}')">History</button>
              <button class="btn btn-outline btn-sm" style="color: var(--danger);" onclick="MigrationProjectsModule.deleteProject('${p.id}', '${p.name.replace(/'/g, "\\'")}')">Delete</button>
            </div>
          </td>
        </tr>
      `;
    }).join("");
  },

  openWorkspace(projectId) {
    Store.setActiveProject(projectId);
    Store.showToast("Switched active migration project.", "success");
    if (window.App) {
      window.App.switchModule("source_analyzer");
    }
  },

  async viewHistory(projectId) {
    Store.setActiveProject(projectId);
    this.switchTab("project-history");
  },

  async deleteProject(projectId, projectName) {
    if (!confirm(`Delete migration project "${projectName}" and all its extracted artifacts?`)) return;
    try {
      await API.deleteProject(projectId);
      Store.showToast(`Deleted project '${projectName}'.`, "success");
      const projects = await API.getProjects();
      if (Store.activeProjectId === projectId) {
        Store.activeProjectId = projects.length > 0 ? projects[0].id : null;
      }
      Store.setProjects(projects);
      if (window.App) window.App.populateProjectSelector(projects);
      await this.render();
    } catch (err) {
      Store.showToast(err.message || "Failed to delete project", "danger");
    }
  }
};

window.MigrationProjectsModule = MigrationProjectsModule;
