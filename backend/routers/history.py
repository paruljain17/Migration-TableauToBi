"""
BI Migration Intelligence Accelerator - Project History & Audit Log Router (Module 12)
"""
from fastapi import APIRouter
from backend.database import get_db_connection

router = APIRouter(prefix="/api/projects/{project_id}/history", tags=["Project History"])

@router.get("")
def get_project_history(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM audit_logs
        WHERE project_id = ?
        ORDER BY timestamp DESC
    """, (project_id,))

    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows
