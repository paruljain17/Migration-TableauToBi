/**
 * BI Migration Intelligence Accelerator - Central API Client
 */
const API = {
  baseUrl: window.location.origin,

  async request(endpoint, options = {}) {
    const url = `${this.baseUrl}${endpoint}`;
    const headers = options.headers || {};
    if (!(options.body instanceof FormData)) {
      headers["Content-Type"] = "application/json";
    }

    const config = {
      ...options,
      headers
    };

    try {
      const response = await fetch(url, config);
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({ detail: response.statusText }));
        throw new Error(errorData.detail || "API request failed");
      }
      const contentType = response.headers.get("content-type");
      if (contentType && contentType.includes("application/json")) {
        return await response.json();
      }
      return await response.text();
    } catch (err) {
      console.error(`API Error on ${endpoint}:`, err);
      throw err;
    }
  },

  // Dashboard
  getDashboardStats() {
    return this.request("/api/dashboard/stats");
  },

  // Projects
  getProjects() {
    return this.request("/api/projects");
  },
  createProject(data) {
    return this.request("/api/projects", { method: "POST", body: JSON.stringify(data) });
  },
  getProject(id) {
    return this.request(`/api/projects/${id}`);
  },
  updateProject(id, data) {
    return this.request(`/api/projects/${id}`, { method: "PUT", body: JSON.stringify(data) });
  },
  deleteProject(id) {
    return this.request(`/api/projects/${id}`, { method: "DELETE" });
  },

  // Source Upload & Files
  uploadFile(projectId, formData) {
    return this.request(`/api/projects/${projectId}/upload`, { method: "POST", body: formData });
  },
  getUploadedFiles(projectId) {
    return this.request(`/api/projects/${projectId}/upload/files`);
  },

  // Report Analyzer
  getReportAnalysis(projectId) {
    return this.request(`/api/projects/${projectId}/analyzer`);
  },

  // Field Mapping
  getMappings(projectId) {
    return this.request(`/api/projects/${projectId}/mappings`);
  },
  updateMapping(projectId, data) {
    return this.request(`/api/projects/${projectId}/mappings`, { method: "PUT", body: JSON.stringify(data) });
  },
  approveMapping(projectId, columnId, approvalStatus = "Approved") {
    return this.request(`/api/projects/${projectId}/mappings/${columnId}/approve`, {
      method: "PUT",
      body: JSON.stringify({ approval_status: approvalStatus })
    });
  },
  approveAllMappings(projectId) {
    return this.request(`/api/projects/${projectId}/mappings/approve-all`, { method: "POST" });
  },
  autoMap(projectId) {
    return this.request(`/api/projects/${projectId}/mappings/auto-map`, { method: "POST" });
  },

  // DAX Conversion Studio
  getCalculations(projectId) {
    return this.request(`/api/projects/${projectId}/calculations`);
  },
  convertCalculation(projectId, calcId, mode = "auto") {
    return this.request(`/api/projects/${projectId}/calculations/${calcId}/convert`, {
      method: "POST",
      body: JSON.stringify({ mode })
    });
  },
  batchConvert(projectId, mode = "auto") {
    return this.request(`/api/projects/${projectId}/calculations/batch-convert`, {
      method: "POST",
      body: JSON.stringify({ mode })
    });
  },
  updateCalculation(projectId, calcId, data) {
    return this.request(`/api/projects/${projectId}/calculations/${calcId}`, {
      method: "PUT",
      body: JSON.stringify(data)
    });
  },
  approveCalculation(projectId, calcId, approvalStatus = "Approved") {
    return this.request(`/api/projects/${projectId}/calculations/${calcId}/approve`, {
      method: "PUT",
      body: JSON.stringify({ approval_status: approvalStatus })
    });
  },
  approveAllCalculations(projectId) {
    return this.request(`/api/projects/${projectId}/calculations/approve-all`, { method: "POST" });
  },

  // Semantic Model Designer
  getSemanticModel(projectId) {
    return this.request(`/api/projects/${projectId}/model`);
  },
  addRelationship(projectId, data) {
    return this.request(`/api/projects/${projectId}/model/relationships`, {
      method: "POST",
      body: JSON.stringify(data)
    });
  },
  inferRelationships(projectId) {
    return this.request(`/api/projects/${projectId}/model/infer-relationships`, { method: "POST" });
  },
  deleteRelationship(projectId, relId) {
    return this.request(`/api/projects/${projectId}/model/relationships/${relId}`, {
      method: "DELETE"
    });
  },
  updateTableRole(projectId, tableId, isFact) {
    return this.request(`/api/projects/${projectId}/model/tables/${tableId}/role`, {
      method: "PUT",
      body: JSON.stringify({ is_fact: isFact })
    });
  },
  approveSemanticModel(projectId, approved = true) {
    return this.request(`/api/projects/${projectId}/model/approve`, {
      method: "POST",
      body: JSON.stringify({ approved })
    });
  },

  // Power Query M Studio
  getPowerQueryScripts(projectId) {
    return this.request(`/api/projects/${projectId}/powerquery`);
  },
  updateTableM(projectId, tableId, mCode) {
    return this.request(`/api/projects/${projectId}/powerquery/${tableId}`, {
      method: "PUT",
      body: JSON.stringify({ powerquery_m: mCode })
    });
  },
  regeneratePowerQuery(projectId) {
    return this.request(`/api/projects/${projectId}/powerquery/regenerate`, { method: "POST" });
  },

  // Validation Center
  getValidations(projectId) {
    return this.request(`/api/projects/${projectId}/validations`);
  },
  runValidations(projectId) {
    return this.request(`/api/projects/${projectId}/validations/run`, { method: "POST" });
  },
  resolveValidation(projectId, valId) {
    return this.request(`/api/projects/${projectId}/validations/${valId}/resolve`, { method: "PUT" });
  },

  // Migration Assessment & Report Export
  getAssessment(projectId) {
    return this.request(`/api/projects/${projectId}/assessment`);
  },
  getExcelReportUrl(projectId) {
    return `${this.baseUrl}/api/projects/${projectId}/assessment/export-excel`;
  },
  getPdfReportUrl(projectId) {
    return `${this.baseUrl}/api/projects/${projectId}/assessment/export-pdf`;
  },
  getHtmlReportUrl(projectId) {
    return `${this.baseUrl}/api/projects/${projectId}/assessment/export-html`;
  },

  // Power BI Asset Generator
  getGeneratedAssetsPreview(projectId) {
    return this.request(`/api/projects/${projectId}/generator/preview`);
  },
  getDownloadUrl(projectId) {
    return `${this.baseUrl}/api/projects/${projectId}/generator/download-pbip`;
  },

  // History
  getHistory(projectId) {
    return this.request(`/api/projects/${projectId}/history`);
  },

  // Settings
  getSettings() {
    return this.request("/api/settings");
  },
  saveSettings(data) {
    return this.request("/api/settings", { method: "POST", body: JSON.stringify(data) });
  },
  testAiConnection(data) {
    return this.request("/api/settings/test-connection", { method: "POST", body: JSON.stringify(data) });
  }
};
