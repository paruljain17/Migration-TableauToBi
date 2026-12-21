"""
BI Migration Intelligence Accelerator - Report Analyzer Router (Module 4)
Visual hierarchy inspection, shelves, encodings, filters, parameters, dependencies,
relationships, and unsupported feature detection.
"""
from fastapi import APIRouter
import json
from pathlib import Path
from backend.database import get_db_connection
from backend.parsers.twb_parser import TableauWorkbookParser

router = APIRouter(prefix="/api/projects/{project_id}/analyzer", tags=["Report Analyzer"])

@router.get("")
def get_report_analysis(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    # Uploaded Files
    cursor.execute("""
        SELECT id, filename, file_type, file_size, file_path,
               datasources_count, worksheets_count, dashboards_count, calculations_count, uploaded_at
        FROM uploaded_files WHERE project_id = ? ORDER BY uploaded_at DESC
    """, (project_id,))
    uploaded_files = [dict(r) for r in cursor.fetchall()]

    # Data Sources
    cursor.execute("SELECT * FROM datasources WHERE project_id = ?", (project_id,))
    datasources = [dict(r) for r in cursor.fetchall()]

    # Tables & Columns
    cursor.execute("SELECT * FROM tables WHERE project_id = ?", (project_id,))
    tables = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM columns WHERE project_id = ?", (project_id,))
    columns = [dict(r) for r in cursor.fetchall()]

    # Calculations
    cursor.execute("SELECT * FROM calculations WHERE project_id = ? ORDER BY calc_type, caption", (project_id,))
    calculations = [dict(r) for r in cursor.fetchall()]

    # Parameters
    cursor.execute("SELECT * FROM parameters WHERE project_id = ?", (project_id,))
    parameters = [dict(r) for r in cursor.fetchall()]

    # Fallback: if existing files were uploaded prior to parameters table, read parameters from saved .twb XML
    if not parameters and uploaded_files:
        seen_params = set()
        for uf in uploaded_files:
            fpath = Path(uf.get("file_path") or "")
            if fpath.exists() and fpath.suffix.lower() == ".twb":
                try:
                    parser = TableauWorkbookParser(file_path=str(fpath))
                    for p in parser.parse_parameters():
                        if p["name"] not in seen_params:
                            seen_params.add(p["name"])
                            parameters.append(p)
                except Exception:
                    pass

    # Worksheets
    cursor.execute("SELECT * FROM worksheets WHERE project_id = ?", (project_id,))
    worksheets = []
    all_filters = []
    for r in cursor.fetchall():
        ws = dict(r)
        ws["shelves"] = json.loads(ws["shelves_json"]) if ws.get("shelves_json") else {}
        ws["filters"] = json.loads(ws["filters_json"]) if ws.get("filters_json") else []
        for f in ws["filters"]:
            all_filters.append({
                "worksheet": ws["name"],
                "column": f.get("column", ""),
                "scope": "Worksheet Filter"
            })
        worksheets.append(ws)

    # Dashboards
    cursor.execute("SELECT * FROM dashboards WHERE project_id = ?", (project_id,))
    dashboards = []
    for r in cursor.fetchall():
        db = dict(r)
        db["zones"] = json.loads(db["zones_json"]) if db.get("zones_json") else []
        db["worksheets"] = json.loads(db["worksheets_included"]) if db.get("worksheets_included") else []
        dashboards.append(db)

    # Relationships
    cursor.execute("SELECT * FROM semantic_relationships WHERE project_id = ?", (project_id,))
    relationships = [dict(r) for r in cursor.fetchall()]

    # Calculations summary
    cursor.execute("SELECT calc_type, COUNT(*) FROM calculations WHERE project_id = ? GROUP BY calc_type", (project_id,))
    calcs_by_type = dict(cursor.fetchall())

    conn.close()

    # Dynamic Dependency Analysis & Unsupported Feature Detection
    dependencies = TableauWorkbookParser.analyze_dependencies(calculations, columns, worksheets, dashboards)
    unsupported_features = TableauWorkbookParser.detect_unsupported_features(calculations, worksheets, parameters)

    return {
        "uploaded_files": uploaded_files,
        "datasources": datasources,
        "tables": tables,
        "columns": columns,
        "columns_count": len(columns),
        "calculations": calculations,
        "parameters": parameters,
        "filters": all_filters,
        "worksheets": worksheets,
        "dashboards": dashboards,
        "relationships": relationships,
        "dependencies": dependencies,
        "unsupported_features": unsupported_features,
        "calculation_types": calcs_by_type
    }
