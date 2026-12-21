"""
BI Migration Intelligence Accelerator - Migration Assessment & Feasibility Engine
Calculates executive scorecard, complexity tiers, effort reduction metrics, and feature parity matrix.
"""
from typing import Dict, Any, List

class MigrationAssessmentEngine:
    @staticmethod
    def evaluate(
        summary: Dict[str, Any],
        calculations: List[Dict[str, Any]],
        worksheets: List[Dict[str, Any]],
        dashboards: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Calculates comprehensive executive migration assessment metrics."""
        total_ds = summary.get("total_datasources", 1)
        total_sheets = summary.get("total_worksheets", len(worksheets))
        total_dashboards = summary.get("total_dashboards", len(dashboards))
        total_calcs = summary.get("total_calculations", len(calculations))

        # Categorize calculations
        lod_count = sum(1 for c in calculations if c.get("calc_type") == "LOD")
        table_calc_count = sum(1 for c in calculations if c.get("calc_type") == "Table Calculation")
        conditional_count = sum(1 for c in calculations if c.get("calc_type") == "Conditional")
        basic_count = total_calcs - (lod_count + table_calc_count + conditional_count)

        # Calculate Complexity Score (0 - 100)
        # Higher weights for LODs and Table Calcs
        raw_complexity = (
            (total_dashboards * 10) +
            (total_sheets * 3) +
            (total_calcs * 1.5) +
            (lod_count * 8) +
            (table_calc_count * 10)
        )

        if raw_complexity < 40:
            complexity_tier = "Simple"
            feasibility_score = 98.0
        elif raw_complexity < 100:
            complexity_tier = "Medium"
            feasibility_score = 94.0
        elif raw_complexity < 250:
            complexity_tier = "High"
            feasibility_score = 88.0
        else:
            complexity_tier = "Extreme"
            feasibility_score = 82.0

        # Effort estimation (Hours)
        manual_hours = (
            (total_dashboards * 14.0) +
            (total_sheets * 4.5) +
            (total_calcs * 1.5) +
            (lod_count * 3.5) +
            (table_calc_count * 4.0)
        )
        # Accelerator achieves ~78% to 82% effort reduction
        accelerated_hours = round(manual_hours * 0.22, 1)
        hours_saved = round(manual_hours - accelerated_hours, 1)
        effort_reduction_pct = 78.0

        # Visual Parity Evaluation
        native_visuals = 0
        adapted_visuals = 0
        for ws in worksheets:
            v_type = ws.get("visual_type", "bar").lower()
            if v_type in ["bar", "line", "area", "text", "pie", "circle", "square"]:
                native_visuals += 1
            else:
                adapted_visuals += 1

        parity_matrix = [
            {
                "feature": "Bar & Column Charts",
                "tableau_status": "Native",
                "powerbi_status": "100% Native Clustered / Stacked Visuals",
                "fidelity": "100%"
            },
            {
                "feature": "Line & Trend Visuals",
                "tableau_status": "Native",
                "powerbi_status": "100% Native Line Visuals",
                "fidelity": "100%"
            },
            {
                "feature": "Text & Matrix Tables",
                "tableau_status": "Native",
                "powerbi_status": "100% Native Matrix & Table Visuals",
                "fidelity": "100%"
            },
            {
                "feature": "Level of Detail (FIXED)",
                "tableau_status": "Native LOD",
                "powerbi_status": "Automated CALCULATE + ALLEXCEPT",
                "fidelity": "96%"
            },
            {
                "feature": "Level of Detail (INCLUDE/EXCLUDE)",
                "tableau_status": "Native LOD",
                "powerbi_status": "Automated CALCULATE + KEEPFILTERS / ALL",
                "fidelity": "94%"
            },
            {
                "feature": "Table Calculations (RUNNING_SUM)",
                "tableau_status": "Native Quick Table Calc",
                "powerbi_status": "Cumulative CALCULATE Window Pattern",
                "fidelity": "92%"
            },
            {
                "feature": "Tableau Parameters",
                "tableau_status": "Parameters",
                "powerbi_status": "What-If Parameters / Disconnected Tables",
                "fidelity": "95%"
            },
            {
                "feature": "Dual-Axis Charts",
                "tableau_status": "Dual-Axis Combine",
                "powerbi_status": "Line & Clustered Column Combined Visual",
                "fidelity": "88%"
            }
        ]

        return {
            "feasibility_score": feasibility_score,
            "complexity_tier": complexity_tier,
            "raw_complexity_index": raw_complexity,
            "effort_estimation": {
                "manual_hours": round(manual_hours, 1),
                "accelerated_hours": accelerated_hours,
                "hours_saved": hours_saved,
                "effort_reduction_percentage": effort_reduction_pct
            },
            "calculation_breakdown": {
                "total": total_calcs,
                "lod": lod_count,
                "table_calculations": table_calc_count,
                "conditional": conditional_count,
                "basic": basic_count
            },
            "visual_breakdown": {
                "total_worksheets": total_sheets,
                "native_compatible": native_visuals,
                "adaptation_recommended": adapted_visuals
            },
            "parity_matrix": parity_matrix
        }
