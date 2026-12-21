"""
BI Migration Intelligence Accelerator - Power Query M Studio Router (Module 8)
Power Query M script viewer, step inspection, custom editor, and script download.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from backend.database import get_db_connection, log_audit
from backend.engines.pq_synthesizer import PowerQuerySynthesizer

router = APIRouter(prefix="/api/projects/{project_id}/powerquery", tags=["Power Query M Studio"])

class MScriptUpdate(BaseModel):
    powerquery_m: str

@router.get("")
def get_powerquery_scripts(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT t.id, t.name, t.caption, t.powerquery_m, d.connection_type
        FROM tables t
        LEFT JOIN datasources d ON t.datasource_id = d.id
        WHERE t.project_id = ?
        ORDER BY t.name
    """, (project_id,))

    tables = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return tables

@router.put("/{table_id}")
def update_table_m(project_id: str, table_id: str, payload: MScriptUpdate):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE tables SET powerquery_m = ? WHERE id = ? AND project_id = ?", (payload.powerquery_m, table_id, project_id))
    conn.commit()
    conn.close()

    log_audit(project_id, "Power Query M Updated", f"Customized M script for table ID {table_id}")
    return {"status": "success"}

@router.post("/regenerate")
def regenerate_all_m(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id, name, datasource_id FROM tables WHERE project_id = ?", (project_id,))
    tables = [dict(r) for r in cursor.fetchall()]

    for t in tables:
        cursor.execute("SELECT * FROM columns WHERE table_id = ?", (t["id"],))
        cols = [dict(r) for r in cursor.fetchall()]

        cursor.execute("SELECT connection_type, details_json FROM datasources WHERE id = ?", (t["datasource_id"],))
        ds_row = cursor.fetchone()
        conn_type = ds_row[0] if ds_row else "SQL"
        details = {}
        if ds_row and ds_row[1]:
            try:
                import json
                details = json.loads(ds_row[1])
            except Exception:
                details = {}

        new_m = PowerQuerySynthesizer.synthesize_table_m(
            table_name=t["name"],
            columns=cols,
            connection_type=conn_type,
            server=details.get("server", ""),
            database=details.get("dbname", ""),
            filename=details.get("filename", ""),
            directory=details.get("directory", "")
        )

        cursor.execute("UPDATE tables SET powerquery_m = ? WHERE id = ?", (new_m, t["id"]))

    conn.commit()
    conn.close()

    log_audit(project_id, "Power Query M Regenerated", f"Regenerated M scripts for {len(tables)} tables")
    return {"status": "success", "count": len(tables)}
