"""
BI Migration Intelligence Accelerator - Intelligent Field Mapping Router
Data type normalization, column renaming, semantic alignment, confidence explanation, and approval workflow.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from backend.database import get_db_connection, log_audit
from backend.engines.semantic_mapper import SemanticMapper

router = APIRouter(prefix="/api/projects/{project_id}/mappings", tags=["Field Mapping"])

class MappingUpdate(BaseModel):
    column_id: str
    target_column_name: str
    target_data_type: str

class BatchMappingUpdate(BaseModel):
    mappings: List[MappingUpdate]

class ApprovalPayload(BaseModel):
    approval_status: str = "Approved"  # "Approved", "Needs Review", "Pending"

@router.get("")
def get_mappings(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT c.*, t.name as table_name, t.caption as table_caption
        FROM columns c
        JOIN tables t ON c.table_id = t.id
        WHERE c.project_id = ?
        ORDER BY t.name, c.name
    """, (project_id,))

    rows = []
    for r in cursor.fetchall():
        d = dict(r)
        src_type = d.get("data_type", "String")
        tgt_type = d.get("target_data_type") or src_type
        tgt_name = d.get("target_column_name") or d.get("caption") or d.get("name")
        d["data_type_compatibility"] = SemanticMapper.check_datatype_compatibility(src_type, tgt_type)
        if not d.get("confidence_explanation"):
            d["confidence_explanation"] = SemanticMapper.explain_confidence(
                d.get("name", ""), tgt_name, src_type, tgt_type, bool(d.get("caption") and d.get("caption") != d.get("name"))
            )
        if not d.get("approval_status"):
            d["approval_status"] = "Pending"
        rows.append(d)

    conn.close()
    return rows

@router.put("")
def update_mapping(project_id: str, payload: MappingUpdate):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT name, data_type FROM columns WHERE id = ? AND project_id = ?", (payload.column_id, project_id))
    col_row = cursor.fetchone()
    if not col_row:
        conn.close()
        raise HTTPException(status_code=404, detail="Column not found")

    compat = SemanticMapper.check_datatype_compatibility(col_row["data_type"], payload.target_data_type)
    explanation = f"Manual correction applied • {col_row['data_type']} → {payload.target_data_type} ({compat})"

    cursor.execute("""
        UPDATE columns
        SET target_column_name = ?, target_data_type = ?, mapping_confidence = 100.0,
            confidence_explanation = ?, approval_status = 'Approved'
        WHERE id = ? AND project_id = ?
    """, (payload.target_column_name, payload.target_data_type, explanation, payload.column_id, project_id))

    conn.commit()
    conn.close()

    log_audit(project_id, "Field Mapping Updated", f"Updated & approved mapping for '{col_row['name']}' -> '{payload.target_column_name}'")
    return {"status": "success"}

@router.put("/{column_id}/approve")
def approve_mapping(project_id: str, column_id: str, payload: ApprovalPayload):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE columns
        SET approval_status = ?
        WHERE id = ? AND project_id = ?
    """, (payload.approval_status, column_id, project_id))
    conn.commit()
    conn.close()

    log_audit(project_id, "Field Mapping Approval", f"Set mapping {column_id} status to {payload.approval_status}")
    return {"status": "success", "approval_status": payload.approval_status}

@router.post("/approve-all")
def approve_all_mappings(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE columns
        SET approval_status = 'Approved'
        WHERE project_id = ?
    """, (project_id,))
    affected = cursor.rowcount
    conn.commit()
    conn.close()

    log_audit(project_id, "Field Mappings Approved", f"Approved all {affected} field mappings")
    return {"status": "success", "approved_count": affected}

@router.post("/auto-map")
def auto_map_all(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT c.*, t.name as table_name
        FROM columns c
        JOIN tables t ON c.table_id = t.id
        WHERE c.project_id = ?
    """, (project_id,))
    cols = [dict(r) for r in cursor.fetchall()]

    generated = SemanticMapper.generate_field_mappings(cols)

    for g in generated:
        cursor.execute("""
            UPDATE columns
            SET target_column_name = ?, target_data_type = ?, mapping_confidence = ?, confidence_explanation = ?
            WHERE project_id = ? AND name = ? AND table_id IN (SELECT id FROM tables WHERE name = ?)
        """, (
            g["target_column"], g["target_data_type"], g["mapping_confidence"],
            g["confidence_explanation"], project_id, g["source_column"], g["source_table"]
        ))

    conn.commit()
    conn.close()

    log_audit(project_id, "Auto-Mapping Executed", f"Re-mapped {len(generated)} fields with semantic normalization")
    return {"status": "success", "mapped_count": len(generated)}
