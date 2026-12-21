/**
 * Module 13: Settings Controller
 */
const SettingsModule = {
  async init() {
    await this.loadSettings();

    const form = document.getElementById("form-settings");
    if (form) {
      form.addEventListener("submit", (e) => this.handleSave(e));
    }

    const btnTest = document.getElementById("btn-test-ai");
    if (btnTest) {
      btnTest.addEventListener("click", () => this.handleTestConnection());
    }

    const providerSelect = document.getElementById("settings-provider");
    if (providerSelect) {
      providerSelect.addEventListener("change", (e) => this.toggleProviderFields(e.target.value));
    }
  },

  async loadSettings() {
    try {
      const cfg = await API.getSettings();
      document.getElementById("settings-provider").value = cfg.provider || "offline";
      document.getElementById("settings-azure-endpoint").value = cfg.azure_endpoint || "";
      document.getElementById("settings-azure-key").value = cfg.azure_api_key || "";
      document.getElementById("settings-azure-deployment").value = cfg.azure_deployment || "gpt-4o";
      document.getElementById("settings-openai-key").value = cfg.openai_api_key || "";
      document.getElementById("settings-openai-model").value = cfg.openai_model || "gpt-4o";
      document.getElementById("settings-pbi-tenant").value = cfg.pbi_tenant_id || "";
      document.getElementById("settings-pbi-client").value = cfg.pbi_client_id || "";
      document.getElementById("settings-pbi-workspace").value = cfg.pbi_workspace_id || "";

      this.toggleProviderFields(cfg.provider || "offline");
    } catch (err) {
      console.error("Settings load error:", err);
    }
  },

  toggleProviderFields(provider) {
    const azureGroup = document.getElementById("group-azure-openai");
    const openaiGroup = document.getElementById("group-openai");

    if (azureGroup) azureGroup.style.display = provider === "azure_openai" ? "block" : "none";
    if (openaiGroup) openaiGroup.style.display = provider === "openai" ? "block" : "none";
  },

  async handleSave(e) {
    e.preventDefault();
    const payload = {
      provider: document.getElementById("settings-provider").value,
      azure_endpoint: document.getElementById("settings-azure-endpoint").value.trim(),
      azure_api_key: document.getElementById("settings-azure-key").value.trim(),
      azure_deployment: document.getElementById("settings-azure-deployment").value.trim(),
      openai_api_key: document.getElementById("settings-openai-key").value.trim(),
      openai_model: document.getElementById("settings-openai-model").value.trim(),
      offline_mode: document.getElementById("settings-provider").value === "offline",
      pbi_tenant_id: document.getElementById("settings-pbi-tenant").value.trim(),
      pbi_client_id: document.getElementById("settings-pbi-client").value.trim(),
      pbi_workspace_id: document.getElementById("settings-pbi-workspace").value.trim()
    };

    try {
      await API.saveSettings(payload);
      Store.showToast("Settings saved successfully!", "success");
    } catch (err) {
      Store.showToast(err.message || "Failed to save settings", "danger");
    }
  },

  async handleTestConnection() {
    const payload = {
      provider: document.getElementById("settings-provider").value,
      azure_endpoint: document.getElementById("settings-azure-endpoint").value.trim(),
      azure_api_key: document.getElementById("settings-azure-key").value.trim(),
      azure_deployment: document.getElementById("settings-azure-deployment").value.trim(),
      openai_api_key: document.getElementById("settings-openai-key").value.trim(),
      openai_model: document.getElementById("settings-openai-model").value.trim()
    };

    try {
      Store.showToast("Testing connectivity...", "info");
      const res = await API.testAiConnection(payload);
      if (res.success) {
        Store.showToast(res.message, "success");
      } else {
        Store.showToast(res.message, "danger");
      }
    } catch (err) {
      Store.showToast(err.message || "Connection test failed", "danger");
    }
  }
};

window.SettingsModule = SettingsModule;
