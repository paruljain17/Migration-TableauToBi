"""
BI Migration Intelligence Accelerator - Validation Center Router
Pre-deployment verification: Syntax validation, Semantic validation,
Source vs Target result comparison, Difference detection, and error reporting.
"""
from fastapi import APIRouter
import uuid
from datetime import datetime
from backend.database import get_db_connection, log_audit
from backend.validators.dax_validator import DAXValidator
from backend.validators.comparison_engine import ResultComparisonEngine

router = APIRouter(prefix="/api/projects/{project_id}/validations", tags=["Validation Center"])

@router.get("")
def get_validations(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM validations
        WHERE project_id = ?
        ORDER BY
            CASE severity
                WHEN 'Error' THEN 1
                WHEN 'Warning' THEN 2
                ELSE 3
            END,
            rule_category
    """, (project_id,))
    rows = [dict(r) for r in cursor.fetchall()]

    # Summary counts (actual DB counts)
    cursor.execute("SELECT severity, COUNT(*) FROM validations WHERE project_id = ? AND status = 'Flagged' GROUP BY severity", (project_id,))
    flagged_counts = dict(cursor.fetchall())

    cursor.execute("SELECT COUNT(*) FROM validations WHERE project_id = ? AND status = 'Resolved'", (project_id,))
    resolved_count = cursor.fetchone()[0]

    # Source vs Target Comparison using actual calculations & schema columns
    cursor.execute("SELECT * FROM columns WHERE project_id = ?", (project_id,))
    columns = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM calculations WHERE project_id = ? ORDER BY calc_type, caption", (project_id,))
    calcs = [dict(r) for r in cursor.fetchall()]

    conn.close()

    test_rows = ResultComparisonEngine.build_test_dataset(columns)
    comparisons = [ResultComparisonEngine.compare_calculation(c, test_rows) for c in calcs]

    matches = sum(1 for cmp in comparisons if cmp["match_status"] == "Match")
    diffs = sum(1 for cmp in comparisons if cmp["match_status"] == "Difference Detected")
    manual = sum(1 for cmp in comparisons if cmp["match_status"] == "Needs Manual Verification")

    total_flagged = sum(flagged_counts.values())
    if flagged_counts.get("Error", 0) > 0:
        overall_status = "Failed"
    elif total_flagged > 0 or diffs > 0:
        overall_status = "Review Required"
    elif len(calcs) == 0 and len(columns) == 0:
        overall_status = "Not Run"
    else:
        overall_status = "Passed"

    return {
        "validations": rows,
        "summary": {
            "errors": flagged_counts.get("Error", 0),
            "warnings": flagged_counts.get("Warning", 0),
            "info": flagged_counts.get("Info", 0),
            "total_flagged": total_flagged,
            "resolved": resolved_count,
            "overall_status": overall_status
        },
        "comparisons": comparisons,
        "comparison_summary": {
            "total": len(comparisons),
            "matches": matches,
            "differences": diffs,
            "manual_verification": manual
        }
    }

@router.post("/run")
def run_validations(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    # Clear old auto-generated validations
    cursor.execute("DELETE FROM validations WHERE project_id = ?", (project_id,))

    # Get tables & columns for schema reference check
    cursor.execute("SELECT name FROM tables WHERE project_id = ?", (project_id,))
    tables = {r[0] for r in cursor.fetchall()}

    cursor.execute("SELECT * FROM columns WHERE project_id = ?", (project_id,))
    col_rows = [dict(r) for r in cursor.fetchall()]
    columns = {c["name"] for c in col_rows}

    # 1. Syntax & Performance Validation on Calculations
    cursor.execute("SELECT * FROM calculations WHERE project_id = ?", (project_id,))
    calcs = [dict(r) for r in cursor.fetchall()]

    issues_found = 0
    error_count = 0
    for c in calcs:
        issues = DAXValidator.validate(c.get("converted_dax", ""), tables, columns)
        for issue in issues:
            val_id = str(uuid.uuid4())
            cursor.execute("""
                INSERT INTO validations (id, project_id, rule_category, severity, target_entity, message, remediation, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'Flagged')
            """, (val_id, project_id, issue["category"], issue["severity"], c["caption"], issue["message"], issue["remediation"]))
            issues_found += 1
            if issue["severity"] == "Error":
                error_count += 1

    # 2. Semantic Model Validation (Relationships & Schema)
    cursor.execute("SELECT * FROM semantic_relationships WHERE project_id = ?", (project_id,))
    rels = [dict(r) for r in cursor.fetchall()]
    if len(tables) > 1 and len(rels) == 0:
        cursor.execute("""
            INSERT INTO validations (id, project_id, rule_category, severity, target_entity, message, remediation, status)
            VALUES (?, ?, 'Semantic', 'Warning', 'Star Schema Model',
                    'Multiple tables exist without defined semantic relationships.',
                    'Define or auto-infer relationships in Semantic Model & Power Query M.', 'Flagged')
        """, (str(uuid.uuid4()), project_id))
        issues_found += 1

    # 3. Result Comparison Difference Detection
    test_rows = ResultComparisonEngine.build_test_dataset(col_rows)
    for c in calcs:
        cmp_res = ResultComparisonEngine.compare_calculation(c, test_rows)
        if cmp_res["match_status"] == "Difference Detected":
            cursor.execute("""
                INSERT INTO validations (id, project_id, rule_category, severity, target_entity, message, remediation, status)
                VALUES (?, ?, 'Comparison', 'Error', ?, ?, ?, 'Flagged')
            """, (
                str(uuid.uuid4()), project_id, c["caption"],
                f"Result comparison mismatch: Source={cmp_res['source_result']} vs Target={cmp_res['target_result']} ({cmp_res['difference']}).",
                cmp_res["details"]
            ))
            issues_found += 1
            error_count += 1

    # 4. Visual Parity Validation
    cursor.execute("SELECT * FROM worksheets WHERE project_id = ?", (project_id,))
    sheets = [dict(r) for r in cursor.fetchall()]
    for s in sheets:
        v_type = s.get("visual_type", "bar").lower()
        if v_type not in ["bar", "line", "area", "text", "pie", "circle", "square", "map"]:
            val_id = str(uuid.uuid4())
            cursor.execute("""
                INSERT INTO validations (id, project_id, rule_category, severity, target_entity, message, remediation, status)
                VALUES (?, ?, 'Visual', 'Warning', ?, ?, ?, 'Flagged')
            """, (
                val_id, project_id, s["name"],
                f"Visual mark '{v_type}' does not have a 100% 1:1 Power BI core visual match.",
                "Review recommended Power BI visual layout or consider AppSource custom visuals."
            ))
            issues_found += 1

    # Keep project status consistent with validation results
    if error_count > 0:
        cursor.execute("UPDATE projects SET status = 'Validating', updated_at = ? WHERE id = ?", (datetime.utcnow().isoformat(), project_id))
    elif len(calcs) > 0:
        cursor.execute("UPDATE projects SET status = 'In Progress', updated_at = ? WHERE id = ? AND status = 'Completed'", (datetime.utcnow().isoformat(), project_id))

    conn.commit()
    conn.close()

    log_audit(project_id, "Validation Suite Executed", f"Validation run completed: {issues_found} potential flags identified across syntax, semantic, comparison & visual checks")
    return {"status": "success", "issues_found": issues_found, "errors": error_count}

@router.put("/{val_id}/resolve")
def resolve_validation(project_id: str, val_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE validations SET status = 'Resolved' WHERE id = ? AND project_id = ?", (val_id, project_id))
    conn.commit()
    conn.close()
    log_audit(project_id, "Validation Resolved", f"Marked validation issue {val_id} as Resolved")
    return {"status": "resolved"}
