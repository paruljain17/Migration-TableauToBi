"""
BI Migration Intelligence Accelerator - Semantic Model Designer Router
Visual ERD relationship management, Fact vs Dimension recommendations,
cardinality control, relationship inference, and model approval workflow.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, List
import uuid
from datetime import datetime
from backend.database import get_db_connection, log_audit
from backend.engines.semantic_mapper import SemanticMapper

router = APIRouter(prefix="/api/projects/{project_id}/model", tags=["Semantic Model Designer"])

class RelationshipCreate(BaseModel):
    from_table: str
    from_column: str
    to_table: str
    to_column: str
    cardinality: str = "OneToMany"
    cross_filter_direction: str = "Single"
    is_active: bool = True

class TableRoleUpdate(BaseModel):
    is_fact: bool

class ModelApprovePayload(BaseModel):
    approved: bool = True

@router.get("")
def get_semantic_model(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT model_approved, model_approved_at FROM projects WHERE id = ?", (project_id,))
    proj_row = cursor.fetchone()
    model_approved = bool(proj_row["model_approved"]) if proj_row and proj_row["model_approved"] else False
    model_approved_at = proj_row["model_approved_at"] if proj_row else None

    # Tables with column details
    cursor.execute("SELECT * FROM tables WHERE project_id = ?", (project_id,))
    tables = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM columns WHERE project_id = ?", (project_id,))
    columns = [dict(r) for r in cursor.fetchall()]

    # Nest columns inside tables
    table_dict = {t["id"]: {**t, "columns": []} for t in tables}
    tbl_id_to_name = {t["id"]: t["name"] for t in tables}
    cols_with_table = []
    for c in columns:
        if c["table_id"] in table_dict:
            table_dict[c["table_id"]]["columns"].append(c)
        cols_with_table.append({**c, "table_name": tbl_id_to_name.get(c["table_id"], "")})

    # Compute Fact vs Dimension recommendations
    classified = {c["name"]: c for c in SemanticMapper.classify_tables(tables, cols_with_table)}
    for t_obj in table_dict.values():
        rec = classified.get(t_obj["name"], {})
        t_obj["recommended_role"] = rec.get("role", "Fact" if t_obj.get("is_fact") else "Dimension")
        t_obj["recommendation_reason"] = rec.get("recommendation_reason", "Heuristic schema analysis")

    # Relationships
    cursor.execute("SELECT * FROM semantic_relationships WHERE project_id = ?", (project_id,))
    relationships = [dict(r) for r in cursor.fetchall()]

    conn.close()

    return {
        "tables": list(table_dict.values()),
        "relationships": relationships,
        "model_approved": model_approved,
        "model_approved_at": model_approved_at
    }

@router.post("/relationships")
def add_relationship(project_id: str, payload: RelationshipCreate):
    rel_id = str(uuid.uuid4())
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO semantic_relationships (
            id, project_id, from_table, from_column, to_table, to_column, cardinality, cross_filter_direction, is_active
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        rel_id, project_id, payload.from_table, payload.from_column,
        payload.to_table, payload.to_column, payload.cardinality, payload.cross_filter_direction,
        1 if payload.is_active else 0
    ))

    conn.commit()
    conn.close()

    log_audit(project_id, "Relationship Created", f"Linked {payload.from_table}[{payload.from_column}] -> {payload.to_table}[{payload.to_column}]")
    return {"id": rel_id, "status": "created"}

@router.post("/infer-relationships")
def infer_relationships(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM tables WHERE project_id = ?", (project_id,))
    tables = [dict(r) for r in cursor.fetchall()]
    cursor.execute("SELECT * FROM columns WHERE project_id = ?", (project_id,))
    columns = [dict(r) for r in cursor.fetchall()]
    tbl_id_to_name = {t["id"]: t["name"] for t in tables}
    cols_with_table = [{**c, "table_name": tbl_id_to_name.get(c["table_id"], "")} for c in columns]

    inferred = SemanticMapper.infer_relationships(tables, cols_with_table)

    # Existing relationships to prevent duplicates
    cursor.execute("SELECT from_table, from_column, to_table, to_column FROM semantic_relationships WHERE project_id = ?", (project_id,))
    existing = {(r[0], r[1], r[2], r[3]) for r in cursor.fetchall()}

    added = 0
    for rel in inferred:
        sig = (rel["from_table"], rel["from_column"], rel["to_table"], rel["to_column"])
        if sig not in existing:
            cursor.execute("""
                INSERT INTO semantic_relationships (
                    id, project_id, from_table, from_column, to_table, to_column, cardinality, cross_filter_direction, is_active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
            """, (
                str(uuid.uuid4()), project_id, rel["from_table"], rel["from_column"],
                rel["to_table"], rel["to_column"], rel["cardinality"], rel["cross_filter_direction"]
            ))
            added += 1

    conn.commit()
    conn.close()

    log_audit(project_id, "Relationships Inferred", f"Auto-detected {added} new star schema relationships")
    return {"status": "success", "added_count": added}

@router.delete("/relationships/{rel_id}")
def delete_relationship(project_id: str, rel_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM semantic_relationships WHERE id = ? AND project_id = ?", (rel_id, project_id))
    conn.commit()
    conn.close()
    log_audit(project_id, "Relationship Deleted", f"Deleted relationship ID {rel_id}")
    return {"status": "deleted"}

@router.put("/tables/{table_id}/role")
def update_table_role(project_id: str, table_id: str, payload: TableRoleUpdate):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE tables SET is_fact = ? WHERE id = ? AND project_id = ?", (1 if payload.is_fact else 0, table_id, project_id))
    conn.commit()
    conn.close()
    log_audit(project_id, "Table Role Updated", f"Updated table {table_id} role to {'Fact' if payload.is_fact else 'Dimension'}")
    return {"status": "updated"}

@router.post("/approve")
def approve_semantic_model(project_id: str, payload: ModelApprovePayload):
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.utcnow().isoformat() if payload.approved else None
    cursor.execute("""
        UPDATE projects SET model_approved = ?, model_approved_at = ?, updated_at = ?
        WHERE id = ?
    """, (1 if payload.approved else 0, now, datetime.utcnow().isoformat(), project_id))
    conn.commit()
    conn.close()

    log_audit(project_id, "Semantic Model Approved" if payload.approved else "Semantic Model Unapproved", "Semantic model & Power Query M sign-off updated")
    return {"status": "success", "model_approved": payload.approved, "model_approved_at": now}
