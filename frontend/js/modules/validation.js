/**
 * Module 7: Validation Center Controller
 * Syntax validation, Semantic validation, Source vs Target result comparison,
 * Difference detection, Validation status, and Detailed error reporting.
 */
const ValidationCenterModule = {
  validations: [],
  comparisons: [],

  async init() {
    Store.on("projectChanged", () => this.render());
    Store.on("dataUpdated", () => this.render());

    const btnRun = document.getElementById("btn-run-validations");
    if (btnRun) {
      btnRun.addEventListener("click", () => this.handleRunValidations());
    }
  },

  async render() {
    if (!Store.activeProjectId) return;
    try {
      const res = await API.getValidations(Store.activeProjectId);
      this.validations = res.validations || [];
      this.comparisons = res.comparisons || [];
      this.renderSummary(res.summary, res.comparison_summary);
      this.renderTable(this.validations);
      this.renderComparisonTable(this.comparisons);
    } catch (err) {
      console.error("Validation render error:", err);
    }
  },

  renderSummary(summary, cmpSummary) {
    if (summary) {
      document.getElementById("val-count-errors").innerText = summary.errors || 0;
      document.getElementById("val-count-warnings").innerText = summary.warnings || 0;
      document.getElementById("val-count-info").innerText = summary.info || 0;
      document.getElementById("val-count-total").innerText = summary.total_flagged || 0;

      const statusBadge = document.getElementById("val-overall-status");
      if (statusBadge) {
        const st = summary.overall_status || "Review Required";
        statusBadge.innerText = st;
        statusBadge.className = `badge ${st === "Passed" ? "badge-success" : (st === "Failed" ? "badge-danger" : "badge-warning")}`;
      }
    }
    if (cmpSummary) {
      const cmpEl = document.getElementById("val-comparison-summary");
      if (cmpEl) {
        cmpEl.innerText = `${cmpSummary.matches} Match • ${cmpSummary.differences} Differences • ${cmpSummary.manual_verification} Manual Verify`;
      }
    }
  },

  renderTable(validations) {
    const tbody = document.getElementById("validation-table-body");
    if (!tbody) return;

    if (!validations || validations.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--success); padding: 28px; font-weight: 600;">✓ All syntax, semantic and visual validation checks passed!</td></tr>`;
      return;
    }

    tbody.innerHTML = validations.map(v => {
      let badgeClass = "badge-neutral";
      if (v.severity === "Error") badgeClass = "badge-danger";
      else if (v.severity === "Warning") badgeClass = "badge-warning";
      else if (v.severity === "Info") badgeClass = "badge-purple";

      return `
        <tr>
          <td><span class="badge ${badgeClass}">${v.severity}</span></td>
          <td><span class="badge badge-neutral">${v.rule_category}</span></td>
          <td><strong>${v.target_entity}</strong></td>
          <td>${v.message}</td>
          <td style="color: var(--text-secondary); font-size: 12.5px;">${v.remediation || "-"}</td>
          <td>
            ${v.status === 'Resolved' ?
              `<span class="badge badge-success">Resolved</span>` :
              `<button class="btn btn-outline btn-sm" onclick="ValidationCenterModule.resolve('${v.id}')">Resolve</button>`
            }
          </td>
        </tr>
      `;
    }).join("");
  },

  renderComparisonTable(comparisons) {
    const tbody = document.getElementById("validation-comparison-body");
    if (!tbody) return;

    if (!comparisons || comparisons.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-secondary); padding: 24px;">No calculations available for source vs target comparison.</td></tr>`;
      return;
    }

    tbody.innerHTML = comparisons.map(c => {
      let badgeClass = "badge-warning";
      if (c.match_status === "Match") badgeClass = "badge-success";
      else if (c.match_status === "Difference Detected") badgeClass = "badge-danger";

      return `
        <tr>
          <td>
            <strong>${c.calculation}</strong>
            <div style="font-size: 11px; color: var(--text-secondary);">${c.calc_type}</div>
          </td>
          <td><code>${c.source_result}</code></td>
          <td><code>${c.target_result}</code></td>
          <td><strong>${c.difference}</strong></td>
          <td><span class="badge ${badgeClass}">${c.match_status}</span></td>
          <td style="font-size: 12px; color: var(--text-secondary);">${c.details}</td>
        </tr>
      `;
    }).join("");
  },

  async handleRunValidations() {
    if (!Store.activeProjectId) return;
    try {
      Store.showToast("Running syntax, semantic, result comparison & visual validations...", "info");
      const res = await API.runValidations(Store.activeProjectId);
      Store.showToast(`Validation complete: ${res.issues_found} flags identified.`, res.errors > 0 ? "warning" : "success");
      await this.render();
      Store.emit("dataUpdated");
    } catch (err) {
      Store.showToast(err.message || "Validation failed", "danger");
    }
  },

  async resolve(valId) {
    try {
      await API.resolveValidation(Store.activeProjectId, valId);
      Store.showToast("Issue marked as resolved.", "success");
      await this.render();
      Store.emit("dataUpdated");
    } catch (err) {
      Store.showToast(err.message || "Failed to resolve issue", "danger");
    }
  }
};

window.ValidationCenterModule = ValidationCenterModule;
