/**
 * Module 12: Project History Controller
 */
const ProjectHistoryModule = {
  async init() {
    Store.on("projectChanged", () => this.render());
    Store.on("dataUpdated", () => this.render());
  },

  async render() {
    if (!Store.activeProjectId) return;
    try {
      const history = await API.getHistory(Store.activeProjectId);
      this.renderTimeline(history);
    } catch (err) {
      console.error("Project History render error:", err);
    }
  },

  renderTimeline(history) {
    const tbody = document.getElementById("history-table-body");
    if (!tbody) return;

    if (!history || history.length === 0) {
      tbody.innerHTML = `<tr><td colspan="4" style="text-align: center; color: var(--text-secondary); padding: 24px;">No audit trail events recorded.</td></tr>`;
      return;
    }

    tbody.innerHTML = history.map(h => {
      const dt = new Date(h.timestamp).toLocaleString();
      return `
        <tr>
          <td><span class="badge badge-purple">${h.action}</span></td>
          <td>${h.details || "-"}</td>
          <td><strong>${h.user || "Admin"}</strong></td>
          <td style="color: var(--text-secondary); font-size: 12px;">${dt}</td>
        </tr>
      `;
    }).join("");
  }
};

window.ProjectHistoryModule = ProjectHistoryModule;
