/**
 * Module 4: Report Analyzer Controller
 * Renders Workbook Extraction, Dashboards, Worksheets, Data Sources, Calculated Fields,
 * Filters & Parameters, Relationships, Dependency Analysis, and Unsupported Feature Detection.
 */
const ReportAnalyzerModule = {
  analysisData: null,

  async init() {
    Store.on("projectChanged", () => this.render());
    Store.on("dataUpdated", () => this.render());
  },

  switchSubTab(subTabId) {
    const parent = document.getElementById("tab-report-analyzer");
    if (!parent) return;

    parent.querySelectorAll(".subtab-btn").forEach(btn => {
      btn.classList.toggle("active", btn.getAttribute("data-subtab") === subTabId);
    });
    parent.querySelectorAll(".analyzer-subpane").forEach(pane => {
      pane.style.display = pane.id === `subpane-${subTabId}` ? "block" : "none";
    });
  },

  async render() {
    if (!Store.activeProjectId) return;
    try {
      const data = await API.getReportAnalysis(Store.activeProjectId);
      this.analysisData = data;
      this.renderDataSources(data.datasources, data.tables);
      this.renderWorksheets(data.worksheets);
      this.renderDashboards(data.dashboards);
      this.renderCalculations(data.calculations || []);
      this.renderFiltersAndParams(data.filters || [], data.parameters || []);
      this.renderRelationshipsAndDependencies(data.relationships || [], data.dependencies || []);
      this.renderUnsupportedFeatures(data.unsupported_features || []);
    } catch (err) {
      console.error("Report Analyzer render error:", err);
    }
  },

  renderDataSources(datasources, tables) {
    const listEl = document.getElementById("analyzer-datasource-list");
    if (!listEl) return;

    if (!datasources || datasources.length === 0) {
      listEl.innerHTML = `<div style="color: var(--text-secondary); padding: 16px;">No datasources extracted yet. Upload a workbook in the Source Upload tab.</div>`;
      return;
    }

    listEl.innerHTML = datasources.map(ds => {
      const dsTables = tables.filter(t => t.datasource_id === ds.id);
      return `
        <div style="background: var(--bg-canvas); border: 1px solid var(--border-color); border-radius: var(--radius-sm); padding: 14px; margin-bottom: 12px;">
          <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px;">
            <div style="font-weight: 700; color: var(--primary); font-size: 14px;">${ds.name}</div>
            <span class="badge badge-purple">${ds.connection_type}</span>
          </div>
          <div style="font-size: 12.5px; color: var(--text-secondary); margin-bottom: 8px;">
            ${dsTables.length} Tables • Connection: ${ds.connection_type}
          </div>
          <div style="display: flex; flex-wrap: wrap; gap: 6px;">
            ${dsTables.map(t => `<span class="badge badge-neutral">${t.name}</span>`).join("")}
          </div>
        </div>
      `;
    }).join("");
  },

  renderWorksheets(worksheets) {
    const gridEl = document.getElementById("analyzer-worksheets-grid");
    if (!gridEl) return;

    if (!worksheets || worksheets.length === 0) {
      gridEl.innerHTML = `<div style="grid-column: 1 / -1; color: var(--text-secondary); padding: 24px; text-align: center;">No worksheets extracted.</div>`;
      return;
    }

    gridEl.innerHTML = worksheets.map(ws => {
      const rowsStr = (ws.shelves && ws.shelves.rows && ws.shelves.rows.length) ? ws.shelves.rows.join(", ") : "-";
      const colsStr = (ws.shelves && ws.shelves.cols && ws.shelves.cols.length) ? ws.shelves.cols.join(", ") : "-";
      const encs = (ws.shelves && ws.shelves.encodings) ? ws.shelves.encodings : [];
      const filters = ws.filters || [];

      return `
        <div class="card" style="margin-bottom: 0;">
          <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px;">
            <div style="font-weight: 700; color: var(--text-main); font-size: 14.5px;">${ws.name}</div>
            <span class="badge badge-purple">${ws.visual_type}</span>
          </div>

          <div style="font-size: 12px; margin-bottom: 14px; background: #FAF5FA; border: 1px solid var(--border-color); border-radius: var(--radius-sm); padding: 8px 12px;">
            <div style="color: var(--primary); font-weight: 600;">Recommended Power BI Visual:</div>
            <div style="font-weight: 700;">${ws.recommended_pbi_visual}</div>
          </div>

          <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px; font-size: 12.5px; margin-bottom: 12px;">
            <div>
              <span style="color: var(--text-secondary); font-weight: 600;">Rows Shelf:</span>
              <div style="color: var(--text-main);">${rowsStr}</div>
            </div>
            <div>
              <span style="color: var(--text-secondary); font-weight: 600;">Cols Shelf:</span>
              <div style="color: var(--text-main);">${colsStr}</div>
            </div>
          </div>

          ${encs.length > 0 ? `
            <div style="margin-bottom: 10px;">
              <span style="font-size: 11px; font-weight: 600; text-transform: uppercase; color: var(--text-secondary);">Marks & Encodings:</span>
              <div style="display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px;">
                ${encs.map(e => `<span class="badge badge-neutral">${e.attribute}: ${e.field}</span>`).join("")}
              </div>
            </div>
          ` : ""}

          ${filters.length > 0 ? `
            <div>
              <span style="font-size: 11px; font-weight: 600; text-transform: uppercase; color: var(--text-secondary);">Filters:</span>
              <div style="display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px;">
                ${filters.map(f => `<span class="badge badge-warning">Filter: ${f.column}</span>`).join("")}
              </div>
            </div>
          ` : ""}
        </div>
      `;
    }).join("");
  },

  renderDashboards(dashboards) {
    const listEl = document.getElementById("analyzer-dashboards-list");
    if (!listEl) return;

    if (!dashboards || dashboards.length === 0) {
      listEl.innerHTML = `<div style="color: var(--text-secondary); padding: 16px;">No dashboards extracted.</div>`;
      return;
    }

    listEl.innerHTML = dashboards.map(db => `
      <div style="background: var(--surface); border: 1px solid var(--border-color); border-radius: var(--radius-sm); padding: 18px; margin-bottom: 16px;">
        <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px;">
          <div style="font-size: 15px; font-weight: 700; color: var(--primary);">${db.name}</div>
          <span class="badge badge-success">${(db.worksheets || []).length} Embedded Sheets</span>
        </div>
        <div style="display: flex; flex-wrap: wrap; gap: 8px;">
          ${(db.worksheets || []).map(ws => `<span class="badge badge-neutral">${ws}</span>`).join("")}
        </div>
      </div>
    `).join("");
  },

  renderCalculations(calculations) {
    const tbody = document.getElementById("analyzer-calcs-body");
    if (!tbody) return;

    if (!calculations.length) {
      tbody.innerHTML = `<tr><td colspan="4" style="text-align: center; color: var(--text-secondary); padding: 20px;">No calculated fields extracted.</td></tr>`;
      return;
    }

    tbody.innerHTML = calculations.map(c => `
      <tr>
        <td><strong>${c.caption}</strong></td>
        <td><span class="badge ${c.calc_type === 'LOD' ? 'badge-purple' : 'badge-neutral'}">${c.calc_type}</span></td>
        <td><code style="font-size: 12px;">${c.formula}</code></td>
        <td><span class="badge badge-success">${c.status}</span></td>
      </tr>
    `).join("");
  },

  renderFiltersAndParams(filters, parameters) {
    const fltBody = document.getElementById("analyzer-filters-body");
    if (fltBody) {
      fltBody.innerHTML = filters.length
        ? filters.map(f => `
            <tr>
              <td><strong>${f.worksheet}</strong></td>
              <td><code>[${f.column}]</code></td>
              <td><span class="badge badge-warning">${f.scope}</span></td>
            </tr>
          `).join("")
        : `<tr><td colspan="3" style="text-align: center; color: var(--text-secondary); padding: 16px;">No worksheet filters detected.</td></tr>`;
    }

    const prmBody = document.getElementById("analyzer-params-body");
    if (prmBody) {
      prmBody.innerHTML = parameters.length
        ? parameters.map(p => `
            <tr>
              <td><strong>${p.name}</strong></td>
              <td><span class="badge badge-purple">${p.datatype}</span></td>
              <td><code>${p.current_value || "-"}</code></td>
            </tr>
          `).join("")
        : `<tr><td colspan="3" style="text-align: center; color: var(--text-secondary); padding: 16px;">No workbook parameters detected.</td></tr>`;
    }
  },

  renderRelationshipsAndDependencies(relationships, dependencies) {
    const relBody = document.getElementById("analyzer-rels-body");
    if (relBody) {
      relBody.innerHTML = relationships.length
        ? relationships.map(r => `
            <tr>
              <td><strong>${r.from_table}</strong> [${r.from_column}]</td>
              <td>➜</td>
              <td><strong>${r.to_table}</strong> [${r.to_column}]</td>
              <td><span class="badge badge-purple">${r.cardinality}</span></td>
            </tr>
          `).join("")
        : `<tr><td colspan="4" style="text-align: center; color: var(--text-secondary); padding: 16px;">No explicit relationships defined yet. You can infer or add them in Semantic Model & Power Query M.</td></tr>`;
    }

    const depBody = document.getElementById("analyzer-deps-body");
    if (depBody) {
      depBody.innerHTML = dependencies.length
        ? dependencies.map(d => `
            <tr>
              <td><strong>${d.source}</strong> <span class="badge badge-neutral">${d.source_type}</span></td>
              <td style="color: var(--primary); font-weight: 600;">${d.relationship}</td>
              <td><strong>${d.target}</strong> <span class="badge badge-purple">${d.target_type}</span></td>
            </tr>
          `).join("")
        : `<tr><td colspan="3" style="text-align: center; color: var(--text-secondary); padding: 16px;">No field or calculation dependencies mapped yet.</td></tr>`;
    }
  },

  renderUnsupportedFeatures(features) {
    const tbody = document.getElementById("analyzer-unsupported-body");
    if (!tbody) return;

    if (!features.length) {
      tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--success); padding: 20px; font-weight: 600;">✓ 100% Native Compatibility: No unsupported Tableau features detected.</td></tr>`;
      return;
    }

    tbody.innerHTML = features.map(f => {
      let sevClass = "badge-purple";
      if (f.severity === "High") sevClass = "badge-danger";
      else if (f.severity === "Warning") sevClass = "badge-warning";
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
  }
};

window.ReportAnalyzerModule = ReportAnalyzerModule;
