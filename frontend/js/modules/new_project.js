/**
 * Module 2: New Migration Project Controller
 */
const NewProjectModule = {
  init() {
    const btnOpen = document.getElementById("btn-new-project");
    const modal = document.getElementById("modal-new-project");
    const btnClose = document.getElementById("btn-close-new-project");
    const form = document.getElementById("form-new-project");

    if (btnOpen && modal) {
      btnOpen.addEventListener("click", () => {
        modal.classList.add("active");
      });
    }

    if (btnClose && modal) {
      btnClose.addEventListener("click", () => {
        modal.classList.remove("active");
      });
    }

    if (form) {
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const name = document.getElementById("new-project-name").value.trim();
        const sourcePlatform = document.getElementById("new-project-source").value;
        const targetPlatform = document.getElementById("new-project-target").value;
        const targetMode = document.getElementById("new-project-mode").value;
        const owner = document.getElementById("new-project-owner").value.trim() || "Admin";
        const desc = document.getElementById("new-project-desc").value.trim();

        if (!name) {
          Store.showToast("Project Name is required", "danger");
          return;
        }

        try {
          const res = await API.createProject({
            name,
            source_platform: sourcePlatform,
            target_platform: targetPlatform,
            target_mode: targetMode,
            owner,
            description: desc
          });

          Store.showToast(`Migration Project '${name}' created successfully!`, "success");
          modal.classList.remove("active");
          form.reset();

          // Refresh project list and switch to new project
          const projects = await API.getProjects();
          Store.setProjects(projects);
          Store.setActiveProject(res.id);
          if (window.App) {
            window.App.populateProjectSelector(projects);
            window.App.switchModule("source_analyzer");
          }
        } catch (err) {
          Store.showToast(err.message || "Failed to create project", "danger");
        }
      });
    }
  }
};

window.NewProjectModule = NewProjectModule;
