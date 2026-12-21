"""
BI Migration Intelligence Accelerator - DAX Conversion Studio Router
Side-by-side formula translation, LOD expression handling, AI assistance,
complexity classification, semantic warnings, and approval workflow.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, List
import json
from backend.database import get_db_connection, log_audit
from backend.engines.ai_service import AIService
from backend.engines.rule_engine import TableauToDAXRuleEngine
from backend.validators.dax_validator import DAXValidator

router = APIRouter(prefix="/api/projects/{project_id}/calculations", tags=["DAX Studio"])

class CalcUpdate(BaseModel):
    converted_dax: str
    status: Optional[str] = "Converted"
    notes: Optional[str] = ""

class ConvertRequest(BaseModel):
    mode: str = "auto" # "auto", "rule", "ai"

class CalcApprovalRequest(BaseModel):
    approval_status: str = "Approved" # "Approved", "Needs Review", "Pending"

def _compute_complexity(calc_type: str, formula: str) -> str:
    f_len = len(formula or "")
    if calc_type in ("LOD", "Table Calculation") or f_len > 140:
        return "High"
    elif calc_type in ("Conditional", "Date") or f_len > 70:
        return "Medium"
    return "Low"

@router.get("")
def list_calculations(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT name FROM tables WHERE project_id = ?", (project_id,))
    available_tables = {r[0] for r in cursor.fetchall()}

    cursor.execute("SELECT name FROM columns WHERE project_id = ?", (project_id,))
    available_columns = {r[0] for r in cursor.fetchall()}

    cursor.execute("""
        SELECT * FROM calculations
        WHERE project_id = ?
        ORDER BY
            CASE calc_type
                WHEN 'LOD' THEN 1
                WHEN 'Table Calculation' THEN 2
                WHEN 'Conditional' THEN 3
                ELSE 4
            END,
            caption
    """, (project_id,))

    rows = []
    for r in cursor.fetchall():
        d = dict(r)
        d["complexity"] = _compute_complexity(d.get("calc_type", "Basic"), d.get("formula", ""))
        cur_app = d.get("approval_status") or "Pending"
        if cur_app == "Pending" and (d["complexity"] == "High" or float(d.get("confidence_score") or 0) < 90.0):
            d["approval_status"] = "Needs Review"
        else:
            d["approval_status"] = cur_app
        d["semantic_warnings"] = DAXValidator.validate(d.get("converted_dax", ""), available_tables or None, available_columns or None)
        rows.append(d)

    conn.close()
    return rows

@router.post("/{calc_id}/convert")
def convert_single_calculation(project_id: str, calc_id: str, payload: ConvertRequest):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM calculations WHERE id = ? AND project_id = ?", (calc_id, project_id))
    calc = cursor.fetchone()
    if not calc:
        conn.close()
        raise HTTPException(status_code=404, detail="Calculation not found")

    calc_dict = dict(calc)
    formula = calc_dict["formula"]
    caption = calc_dict["caption"]

    # Retrieve system settings for AI
    cursor.execute("SELECT value FROM system_settings WHERE key = 'app_settings'")
    ai_row = cursor.fetchone()
    ai_config = json.loads(ai_row[0]) if ai_row else None

    # Fetch model context for AI
    cursor.execute("SELECT name FROM tables WHERE project_id = ?", (project_id,))
    tbls = [r[0].strip("'") for r in cursor.fetchall() if r[0]]
    cursor.execute("SELECT name FROM columns WHERE project_id = ?", (project_id,))
    cols = [r[0] for r in cursor.fetchall()]

    # Translation
    default_tbl = tbls[0] if tbls else "MainTable"
    if payload.mode == "rule":
        engine = TableauToDAXRuleEngine(default_table=default_tbl)
        result = engine.convert(formula, caption)
    else:
        ai_service = AIService(ai_config)
        result = ai_service.translate_calculation(formula, caption, {"table_name": default_tbl, "columns": cols})

    complexity = _compute_complexity(calc_dict.get("calc_type", "Basic"), formula)

    cursor.execute("""
        UPDATE calculations
        SET converted_dax = ?, conversion_method = ?, status = ?, confidence_score = ?, notes = ?, complexity = ?
        WHERE id = ? AND project_id = ?
    """, (result["dax"], result["method"], result["status"], result["confidence_score"], result["notes"], complexity, calc_id, project_id))

    # Validate
    issues = DAXValidator.validate(result["dax"], set(tbls) if tbls else None, set(cols) if cols else None)
    cursor.execute("DELETE FROM validations WHERE project_id = ? AND target_entity = ?", (project_id, caption))
    for issue in issues:
        cursor.execute("""
            INSERT INTO validations (id, project_id, rule_category, severity, target_entity, message, remediation, status)
            VALUES (lower(hex(randomblob(16))), ?, ?, ?, ?, ?, ?, 'Flagged')
        """, (project_id, issue["category"], issue["severity"], caption, issue["message"], issue["remediation"]))

    conn.commit()
    conn.close()

    result["complexity"] = complexity
    result["semantic_warnings"] = issues
    log_audit(project_id, "Calculation Converted", f"Converted '{caption}' via {result['method']}")
    return result

@router.post("/batch-convert")
def batch_convert(project_id: str, payload: ConvertRequest):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM calculations WHERE project_id = ?", (project_id,))
    calcs = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT value FROM system_settings WHERE key = 'app_settings'")
    ai_row = cursor.fetchone()
    ai_config = json.loads(ai_row[0]) if ai_row else None

    cursor.execute("SELECT name FROM tables WHERE project_id = ?", (project_id,))
    tbls = [r[0].strip("'") for r in cursor.fetchall() if r[0]]

    default_tbl = tbls[0] if tbls else "MainTable"
    ai_service = AIService(ai_config)
    rule_engine = TableauToDAXRuleEngine(default_table=default_tbl)

    converted_count = 0
    for calc in calcs:
        if payload.mode == "rule":
            res = rule_engine.convert(calc["formula"], calc["caption"])
        else:
            res = ai_service.translate_calculation(calc["formula"], calc["caption"], {"table_name": default_tbl})

        complexity = _compute_complexity(calc.get("calc_type", "Basic"), calc["formula"])
        cursor.execute("""
            UPDATE calculations
            SET converted_dax = ?, conversion_method = ?, status = ?, confidence_score = ?, notes = ?, complexity = ?
            WHERE id = ?
        """, (res["dax"], res["method"], res["status"], res["confidence_score"], res["notes"], complexity, calc["id"]))
        converted_count += 1

    conn.commit()
    conn.close()

    log_audit(project_id, "Batch Conversion Completed", f"Batch converted {converted_count} calculations")
    return {"status": "success", "converted_count": converted_count}

@router.put("/{calc_id}/approve")
def approve_calculation(project_id: str, calc_id: str, payload: CalcApprovalRequest):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT caption FROM calculations WHERE id = ? AND project_id = ?", (calc_id, project_id))
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Calculation not found")

    new_status = "Needs Review" if payload.approval_status == "Needs Review" else "Converted"
    cursor.execute("""
        UPDATE calculations
        SET approval_status = ?, status = ?
        WHERE id = ? AND project_id = ?
    """, (payload.approval_status, new_status, calc_id, project_id))
    conn.commit()
    conn.close()

    log_audit(project_id, "Calculation Review Updated", f"'{row['caption']}' marked as {payload.approval_status}")
    return {"status": "success", "approval_status": payload.approval_status}

@router.post("/approve-all")
def approve_all_calculations(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE calculations
        SET approval_status = 'Approved', status = 'Converted'
        WHERE project_id = ? AND converted_dax IS NOT NULL AND TRIM(converted_dax) != ''
    """, (project_id,))
    count = cursor.rowcount
    conn.commit()
    conn.close()

    log_audit(project_id, "Calculations Approved", f"Approved {count} converted DAX calculations")
    return {"status": "success", "approved_count": count}

@router.put("/{calc_id}")
def update_calculation(project_id: str, calc_id: str, payload: CalcUpdate):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE calculations
        SET converted_dax = ?, status = ?, notes = ?, conversion_method = 'Manual Override',
            confidence_score = 100.0, approval_status = 'Approved'
        WHERE id = ? AND project_id = ?
    """, (payload.converted_dax, payload.status, payload.notes, calc_id, project_id))

    conn.commit()
    conn.close()

    log_audit(project_id, "Calculation Saved", f"Saved manual updates & approved calculation ID {calc_id}")
    return {"status": "success"}
