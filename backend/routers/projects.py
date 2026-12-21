"""
BI Migration Intelligence Accelerator - Projects Router (Module 2)
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import uuid
from datetime import datetime
from backend.database import get_db_connection, log_audit

router = APIRouter(prefix="/api/projects", tags=["Projects"])

class ProjectCreate(BaseModel):
    name: str
    source_platform: str = "Tableau"
    target_platform: str = "Power BI"
    description: Optional[str] = ""
    owner: Optional[str] = "Admin"
    target_mode: Optional[str] = "Import"

class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    owner: Optional[str] = None
    status: Optional[str] = None
    target_mode: Optional[str] = None

@router.get("")
def list_projects():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT p.*,
            (SELECT COUNT(*) FROM uploaded_files WHERE project_id = p.id) as files_count,
            (SELECT COUNT(*) FROM calculations WHERE project_id = p.id) as calculations_count,
            (SELECT COUNT(*) FROM calculations WHERE project_id = p.id AND COALESCE(approval_status, 'Pending') = 'Approved') as approved_calcs_count,
            (SELECT COUNT(*) FROM calculations WHERE project_id = p.id AND (
                status IN ('Needs Review', 'Error', 'Pending')
                OR COALESCE(approval_status, 'Pending') = 'Needs Review'
                OR (COALESCE(approval_status, 'Pending') != 'Approved' AND (confidence_score < 90.0 OR calc_type IN ('LOD', 'Table Calculation')))
            )) as review_calcs_count,
            (SELECT COUNT(*) FROM columns WHERE project_id = p.id) as columns_count,
            (SELECT COUNT(*) FROM columns WHERE project_id = p.id AND COALESCE(approval_status, 'Pending') = 'Approved') as approved_mappings_count,
            (SELECT COUNT(*) FROM worksheets WHERE project_id = p.id) as worksheets_count,
            (SELECT COUNT(*) FROM dashboards WHERE project_id = p.id) as dashboards_count,
            (SELECT COUNT(*) FROM validations WHERE project_id = p.id AND status = 'Flagged') as pending_validations_count,
            (SELECT COUNT(*) FROM validations WHERE project_id = p.id AND severity = 'Error' AND status = 'Flagged') as error_validations_count
        FROM projects p
        ORDER BY p.created_at DESC
    """)
    rows = []
    for row in cursor.fetchall():
        d = dict(row)
        # Keep displayed workflow status consistent with actual DB state
        if d["status"] == "Completed" and (d["files_count"] == 0 or d["pending_validations_count"] > 0 or d["review_calcs_count"] > 0):
            d["status"] = "Validating" if d["error_validations_count"] > 0 else "In Progress"
        rows.append(d)
    conn.close()
    return rows

@router.post("")
def create_project(payload: ProjectCreate):
    proj_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO projects (id, name, source_platform, target_platform, description, owner, status, target_mode, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, 'Draft', ?, ?, ?)
    """, (proj_id, payload.name, payload.source_platform, payload.target_platform, payload.description, payload.owner, payload.target_mode, now, now))
    conn.commit()
    conn.close()

    log_audit(proj_id, "Project Created", f"Created migration project '{payload.name}'", payload.owner)
    return {"id": proj_id, "name": payload.name, "status": "Draft", "created_at": now}

@router.get("/{project_id}")
def get_project(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Project not found")

    proj = dict(row)
    # Get statistics
    cursor.execute("SELECT COUNT(*) FROM uploaded_files WHERE project_id = ?", (project_id,))
    proj["files_count"] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM calculations WHERE project_id = ?", (project_id,))
    proj["calculations_count"] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM worksheets WHERE project_id = ?", (project_id,))
    proj["worksheets_count"] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM dashboards WHERE project_id = ?", (project_id,))
    proj["dashboards_count"] = cursor.fetchone()[0]

    conn.close()
    return proj

@router.put("/{project_id}")
def update_project(project_id: str, payload: ProjectUpdate):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Project not found")

    fields = []
    values = []
    for k, v in payload.dict(exclude_unset=True).items():
        fields.append(f"{k} = ?")
        values.append(v)

    if fields:
        fields.append("updated_at = ?")
        values.append(datetime.utcnow().isoformat())
        values.append(project_id)
        query = f"UPDATE projects SET {', '.join(fields)} WHERE id = ?"
        cursor.execute(query, tuple(values))
        conn.commit()

    conn.close()
    log_audit(project_id, "Project Updated", "Updated project settings")
    return {"status": "success"}

@router.delete("/{project_id}")
def delete_project(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    conn.commit()
    conn.close()
    return {"status": "deleted"}
