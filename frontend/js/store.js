/**
 * BI Migration Intelligence Accelerator - State Store & Event Bus
 */
const Store = {
  activeProjectId: null,
  activeProject: null,
  projects: [],
  listeners: {},

  init() {
    this.loadSavedProjectId();
  },

  loadSavedProjectId() {
    this.activeProjectId = localStorage.getItem("bi_accelerator_active_project") || null;
  },

  setActiveProject(projectId) {
    this.activeProjectId = projectId || null;
    if (this.activeProjectId) {
      localStorage.setItem("bi_accelerator_active_project", this.activeProjectId);
    } else {
      localStorage.removeItem("bi_accelerator_active_project");
    }
    this.activeProject = this.projects.find(p => p.id === this.activeProjectId) || null;
    this.emit("projectChanged", this.activeProjectId);
  },

  setProjects(projects) {
    this.projects = projects || [];
    const matched = this.activeProjectId
      ? this.projects.find(p => p.id === this.activeProjectId)
      : null;

    if (matched) {
      this.activeProject = matched;
    } else if (this.projects.length > 0) {
      this.setActiveProject(this.projects[0].id);
    } else {
      this.activeProjectId = null;
      this.activeProject = null;
      localStorage.removeItem("bi_accelerator_active_project");
      this.emit("projectChanged", null);
    }
    this.emit("projectsLoaded", this.projects);
  },

  on(event, callback) {
    if (!this.listeners[event]) this.listeners[event] = [];
    this.listeners[event].push(callback);
  },

  emit(event, data) {
    if (this.listeners[event]) {
      this.listeners[event].forEach(cb => cb(data));
    }
  },

  showToast(message, type = "success") {
    let container = document.getElementById("toast-container");
    if (!container) {
      container = document.createElement("div");
      container.id = "toast-container";
      container.className = "toast-container";
      document.body.appendChild(container);
    }

    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    toast.innerHTML = `
      <div style="font-weight: 600; font-size: 13.5px;">${message}</div>
    `;

    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateX(20px)";
      toast.style.transition = "all 0.3s ease";
      setTimeout(() => toast.remove(), 300);
    }, 3500);
  }
};

window.Store = Store;
