"""
BI Migration Intelligence Accelerator - Power BI Asset Generator Router (Module 11)
Emits downloadable PBIP projects, Tabular BIM models, TMDL schemas, and report.json layouts.
"""
from fastapi import APIRouter, Response, HTTPException
from backend.database import get_db_connection, log_audit
from backend.generators.pbip_generator import PBIPGenerator

router = APIRouter(prefix="/api/projects/{project_id}/generator", tags=["Asset Generator"])

@router.get("/preview")
def preview_generated_assets(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
    proj = cursor.fetchone()
    if not proj:
        conn.close()
        raise HTTPException(status_code=404, detail="Project not found")

    p_dict = dict(proj)
    safe_name = "".join(c for c in p_dict["name"] if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_")

    # Counts
    cursor.execute("SELECT COUNT(*) FROM tables WHERE project_id = ?", (project_id,))
    tbl_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM calculations WHERE project_id = ?", (project_id,))
    calc_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM semantic_relationships WHERE project_id = ?", (project_id,))
    rel_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM dashboards WHERE project_id = ?", (project_id,))
    db_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM worksheets WHERE project_id = ?", (project_id,))
    ws_count = cursor.fetchone()[0]

    conn.close()

    files = [
        {"path": f"{safe_name}/{safe_name}.pbip", "type": "Root Manifest", "description": "Power BI Project Entry Point (pbipProperties/1.0.0)"},
        {"path": f"{safe_name}/{safe_name}.Report/definition.pbir", "type": "Report Pointer", "description": "Relative reference to SemanticModel"},
        {"path": f"{safe_name}/{safe_name}.Report/report.json", "type": "Visual Layout", "description": f"{db_count or ws_count} migrated report visual sections"},
        {"path": f"{safe_name}/{safe_name}.SemanticModel/definition.pbism", "type": "Model Pointer", "description": "SemanticModel definition (v4.2 TMDL)"},
        {"path": f"{safe_name}/{safe_name}.SemanticModel/definition/database.tmdl", "type": "TMDL Database", "description": "Database compatibilityLevel (1567)"},
        {"path": f"{safe_name}/{safe_name}.SemanticModel/definition/model.tmdl", "type": "TMDL Model", "description": f"TMDL root model referencing {tbl_count} tables"},
        {"path": f"{safe_name}/{safe_name}.SemanticModel/definition/relationships.tmdl", "type": "TMDL Relationships", "description": f"TMDL specs for {rel_count} relationships"},
        {"path": f"{safe_name}/{safe_name}.SemanticModel/definition/tables/*.tmdl", "type": "TMDL Tables", "description": f"Tables, columns, {calc_count} DAX measures & M partitions"},
        {"path": f"{safe_name}/MIGRATION_README.md", "type": "Documentation", "description": "Extract & opening instructions for Power BI Desktop"}
    ]

    return {
        "project_name": p_dict["name"],
        "safe_name": safe_name,
        "files": files,
        "summary": {
            "tables": tbl_count,
            "measures": calc_count,
            "relationships": rel_count,
            "visual_pages": db_count or ws_count
        }
    }

@router.get("/download-pbip")
def download_pbip(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
    proj = cursor.fetchone()
    if not proj:
        conn.close()
        raise HTTPException(status_code=404, detail="Project not found")

    p_dict = dict(proj)
    project_name = p_dict["name"]

    # Tables & Columns
    cursor.execute("SELECT * FROM tables WHERE project_id = ?", (project_id,))
    tables = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM columns WHERE project_id = ?", (project_id,))
    columns = [dict(r) for r in cursor.fetchall()]

    # Calculations
    cursor.execute("SELECT * FROM calculations WHERE project_id = ?", (project_id,))
    calculations = [dict(r) for r in cursor.fetchall()]

    # Relationships
    cursor.execute("SELECT * FROM semantic_relationships WHERE project_id = ?", (project_id,))
    relationships = [dict(r) for r in cursor.fetchall()]

    # Worksheets & Dashboards
    cursor.execute("SELECT * FROM worksheets WHERE project_id = ?", (project_id,))
    worksheets = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM dashboards WHERE project_id = ?", (project_id,))
    dashboards = [dict(r) for r in cursor.fetchall()]

    # Check workflow consistency before marking Completed
    cursor.execute("SELECT COUNT(*) FROM uploaded_files WHERE project_id = ?", (project_id,))
    files_cnt = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM validations WHERE project_id = ? AND status = 'Flagged'", (project_id,))
    flagged_cnt = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM validations WHERE project_id = ? AND severity = 'Error' AND status = 'Flagged'", (project_id,))
    err_cnt = cursor.fetchone()[0]
    cursor.execute("""
        SELECT COUNT(*) FROM calculations WHERE project_id = ? AND (
            status IN ('Needs Review', 'Error', 'Pending')
            OR COALESCE(approval_status, 'Pending') = 'Needs Review'
            OR (COALESCE(approval_status, 'Pending') != 'Approved' AND (confidence_score < 90.0 OR calc_type IN ('LOD', 'Table Calculation')))
        )
    """, (project_id,))
    review_cnt = cursor.fetchone()[0]

    new_status = "Completed" if (files_cnt > 0 and flagged_cnt == 0 and review_cnt == 0) else ("Validating" if err_cnt > 0 else "In Progress")
    cursor.execute("UPDATE projects SET status = ? WHERE id = ?", (new_status, project_id))
    conn.commit()
    conn.close()

    zip_bytes = PBIPGenerator.generate_pbip_archive(
        project_name=project_name,
        tables=tables,
        columns=columns,
        calculations=calculations,
        relationships=relationships,
        worksheets=worksheets,
        dashboards=dashboards
    )

    log_audit(project_id, "PBIP Project Generated", f"Generated complete PBIP package for '{project_name}'")

    safe_name = "".join(c for c in project_name if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_")
    filename = f"{safe_name}_PowerBI_Project.zip"

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )
