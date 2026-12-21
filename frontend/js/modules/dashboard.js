/**
 * Module 1: Dashboard Controller
 */
const DashboardModule = {
  calcChart: null,
  visualChart: null,

  async init() {
    await this.render();
    Store.on("projectChanged", () => this.render());
    Store.on("dataUpdated", () => this.render());
    Store.on("projectsLoaded", () => this.render());
  },

  async render() {
    try {
      const stats = await API.getDashboardStats();
      this.renderKPIs(stats.kpis);
      this.renderCharts(stats.charts);
      this.renderRecentActivity(stats.recent_activities);
    } catch (err) {
      console.error("Dashboard render error:", err);
    }
  },

  renderKPIs(kpis) {
    const setText = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.innerText = val;
    };

    setText("kpi-total-projects", kpis.total_projects ?? 0);
    setText("kpi-completed-projects", kpis.completed_migrations ?? 0);
    setText("kpi-inprogress-projects", kpis.in_progress_migrations ?? 0);
    setText("kpi-total-files", kpis.total_workbooks_analyzed ?? kpis.uploaded_files ?? 0);
    setText("kpi-extracted-calcs", kpis.extracted_calculations ?? 0);
    setText("kpi-converted-calcs", kpis.converted_calculations ?? 0);
    setText("kpi-conversion-rate", `${kpis.conversion_success_rate ?? 0}%`);
    setText("kpi-pending-validations", kpis.pending_validations ?? 0);
    setText("kpi-manual-review", kpis.calculations_requiring_manual_review ?? 0);
  },

  renderCharts(charts) {
    // 1. Calculation Breakdown Chart
    const calcCtx = document.getElementById("chart-calc-types");
    const calcEmpty = document.getElementById("chart-calc-empty");
    if (calcCtx) {
      if (this.calcChart) {
        this.calcChart.destroy();
        this.calcChart = null;
      }
      const labels = Object.keys(charts.calc_types || {});
      const data = Object.values(charts.calc_types || {});

      if (labels.length === 0) {
        calcCtx.style.display = "none";
        if (calcEmpty) calcEmpty.classList.add("visible");
      } else {
        calcCtx.style.display = "block";
        if (calcEmpty) calcEmpty.classList.remove("visible");

        this.calcChart = new Chart(calcCtx, {
          type: "doughnut",
          data: {
            labels: labels,
            datasets: [{
              data: data,
              backgroundColor: [
                "#711B70", "#A12B91", "#159B78", "#E69A32", "#3B82F6", "#8B5CF6", "#D94B5B"
              ],
              borderWidth: 2,
              borderColor: "#FFFFFF"
            }]
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
              legend: { position: "right", labels: { boxWidth: 12, font: { size: 12 } } }
            },
            cutout: "65%"
          }
        });
      }
    }

    // 2. Visual Mark Types Chart
    const visualCtx = document.getElementById("chart-visual-types");
    const visualEmpty = document.getElementById("chart-visual-empty");
    if (visualCtx) {
      if (this.visualChart) {
        this.visualChart.destroy();
        this.visualChart = null;
      }
      const labels = Object.keys(charts.visual_types || {});
      const data = Object.values(charts.visual_types || {});

      if (labels.length === 0) {
        visualCtx.style.display = "none";
        if (visualEmpty) visualEmpty.classList.add("visible");
      } else {
        visualCtx.style.display = "block";
        if (visualEmpty) visualEmpty.classList.remove("visible");

        this.visualChart = new Chart(visualCtx, {
          type: "bar",
          data: {
            labels: labels,
            datasets: [{
              label: "Worksheets",
              data: data,
              backgroundColor: "#711B70",
              borderRadius: 6
            }]
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
              y: { beginAtZero: true, grid: { color: "#EDE4ED" }, ticks: { stepSize: 1 } },
              x: { grid: { display: false } }
            },
            plugins: {
              legend: { display: false }
            }
          }
        });
      }
    }
  },

  renderRecentActivity(activities) {
    const tbody = document.getElementById("dashboard-recent-activity");
    if (!tbody) return;

    if (!activities || activities.length === 0) {
      tbody.innerHTML = `<tr><td colspan="4" style="text-align: center; color: var(--text-secondary); padding: 24px;">No recent migration activity recorded yet.</td></tr>`;
      return;
    }

    tbody.innerHTML = activities.map(a => {
      const dt = new Date(a.timestamp).toLocaleString();
      return `
        <tr>
          <td><span class="badge badge-purple">${a.action}</span></td>
          <td><strong>${a.project_name || "Project"}</strong></td>
          <td>${a.details || "-"}</td>
          <td style="color: var(--text-secondary); font-size: 12px;">${dt}</td>
        </tr>
      `;
    }).join("");
  }
};

window.DashboardModule = DashboardModule;
