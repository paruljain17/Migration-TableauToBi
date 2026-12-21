"""
BI Migration Intelligence Accelerator - Source Upload Router (Module 3)
Handles .twb and .twbx ingestion, XML parsing, and automated metadata cataloging.
"""
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from typing import Optional
import shutil
import uuid
import json
from pathlib import Path
from datetime import datetime

from backend.config import UPLOADS_DIR, SAMPLES_DIR
from backend.database import get_db_connection, log_audit
from backend.parsers.twb_parser import TableauWorkbookParser
from backend.parsers.twbx_extractor import TableauPackagedWorkbookExtractor
from backend.engines.semantic_mapper import SemanticMapper
from backend.engines.rule_engine import TableauToDAXRuleEngine
from backend.engines.pq_synthesizer import PowerQuerySynthesizer
from backend.validators.dax_validator import DAXValidator

router = APIRouter(prefix="/api/projects/{project_id}/upload", tags=["Upload"])

@router.get("/files")
def list_uploaded_files(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, project_id, filename, file_type, file_size,
               datasources_count, worksheets_count, dashboards_count, calculations_count, uploaded_at
        FROM uploaded_files
        WHERE project_id = ?
        ORDER BY uploaded_at DESC
    """, (project_id,))
    files = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return files

@router.post("")
async def upload_source_file(
    project_id: str,
    file: Optional[UploadFile] = File(None),
    sample_name: Optional[str] = Form(None),
    replace_existing: bool = Form(True)
):
    conn = get_db_connection()
    cursor = conn.cursor()

    # Validate project
    cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
    project = cursor.fetchone()
    if not project:
        conn.close()
        raise HTTPException(status_code=404, detail="Project not found")

    file_id = str(uuid.uuid4())
    save_path = None
    filename = ""

    if file:
        filename = file.filename
        file_ext = Path(filename).suffix.lower()
        if file_ext not in [".twb", ".twbx"]:
            conn.close()
            raise HTTPException(status_code=400, detail="Invalid file format. Only .twb and .twbx files are supported.")

        save_path = UPLOADS_DIR / f"{file_id}_{filename}"
        with open(save_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        file_size = save_path.stat().st_size
    elif sample_name:
        sample_file = SAMPLES_DIR / sample_name
        if not sample_file.exists():
            conn.close()
            raise HTTPException(status_code=404, detail=f"Sample '{sample_name}' not found.")
        filename = sample_file.name
        file_ext = sample_file.suffix.lower()
        save_path = UPLOADS_DIR / f"{file_id}_{filename}"
        shutil.copy(sample_file, save_path)
        file_size = save_path.stat().st_size
    else:
        conn.close()
        raise HTTPException(status_code=400, detail="Either a file upload or sample_name is required.")

    # 1. Parse File
    try:
        if file_ext == ".twbx":
            extractor = TableauPackagedWorkbookExtractor(str(save_path))
            parsed = extractor.extract_and_parse()
        else:
            parser = TableauWorkbookParser(file_path=str(save_path))
            parsed = parser.parse_all()
    except Exception as e:
        conn.close()
        raise HTTPException(status_code=422, detail=f"Failed to parse Tableau file: {str(e)}")

    summary = parsed["summary"]

    # Clear prior workbook extraction data in this project when replace_existing=True
    # so results strictly reflect ONLY the newly uploaded workbook.
    if replace_existing:
        for tbl in [
            "validations", "semantic_relationships", "dashboards", "worksheets",
            "calculations", "parameters", "columns", "tables", "datasources", "uploaded_files"
        ]:
            cursor.execute(f"DELETE FROM {tbl} WHERE project_id = ?", (project_id,))

    # 2. Record uploaded_files entry
    cursor.execute("""
        INSERT INTO uploaded_files (
            id, project_id, filename, file_type, file_size, file_path,
            datasources_count, worksheets_count, dashboards_count, calculations_count, uploaded_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        file_id, project_id, filename, file_ext, file_size, str(save_path),
        summary["total_datasources"], summary["total_worksheets"],
        summary["total_dashboards"], summary["total_calculations"],
        datetime.utcnow().isoformat()
    ))

    # 3. Store Data Sources & Tables & Columns
    for ds in parsed["datasources"]:
        ds_id = str(uuid.uuid4())
        cursor.execute("""
            INSERT INTO datasources (id, project_id, file_id, name, connection_type, details_json)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (ds_id, project_id, file_id, ds["name"], ds.get("connection_type", "Relational"), json.dumps(ds, default=str)))

        for tbl in ds.get("tables", []):
            tbl_id = str(uuid.uuid4())
            tbl_name = tbl["name"]

            # Generate Power Query M code for table
            pq_m = PowerQuerySynthesizer.synthesize_table_m(
                table_name=tbl_name,
                columns=tbl.get("columns", []),
                connection_type=ds.get("connection_type", "SQL"),
                server=ds.get("server", ""),
                database=ds.get("dbname", ""),
                filename=ds.get("filename", ""),
                directory=ds.get("directory", ""),
                sample_rows=tbl.get("sample_rows")
            )

            cursor.execute("""
                INSERT INTO tables (id, project_id, datasource_id, name, caption, is_fact, powerquery_m)
                VALUES (?, ?, ?, ?, ?, 0, ?)
            """, (tbl_id, project_id, ds_id, tbl_name, tbl.get("caption", tbl_name), pq_m))

            for col in tbl.get("columns", []):
                col_id = str(uuid.uuid4())
                target_col = col.get("caption", col["name"])
                dt = col.get("data_type", "String")
                explanation = SemanticMapper.explain_confidence(
                    col["name"], target_col, dt, dt, bool(col.get("caption") and col.get("caption") != col["name"])
                )
                cursor.execute("""
                    INSERT INTO columns (
                        id, project_id, table_id, name, caption, data_type, role,
                        target_column_name, target_data_type, mapping_confidence,
                        approval_status, confidence_explanation
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 95.0, 'Pending', ?)
                """, (
                    col_id, project_id, tbl_id, col["name"], target_col,
                    dt, col.get("role", "dimension"),
                    target_col, dt, explanation
                ))

    # 3b. Store Parameters
    for param in parsed.get("parameters", []):
        p_id = str(uuid.uuid4())
        cursor.execute("""
            INSERT INTO parameters (id, project_id, file_id, name, datatype, current_value)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (p_id, project_id, file_id, param["name"], param.get("datatype", "String"), param.get("current_value", "")))

    # 4. Store Worksheets
    for ws in parsed["worksheets"]:
        ws_id = str(uuid.uuid4())
        cursor.execute("""
            INSERT INTO worksheets (
                id, project_id, file_id, name, visual_type, recommended_pbi_visual, shelves_json, filters_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            ws_id, project_id, file_id, ws["name"], ws["visual_type"],
            ws["recommended_pbi_visual"], json.dumps({"rows": ws["rows"], "cols": ws["cols"], "encodings": ws["encodings"]}),
            json.dumps(ws.get("filters", []))
        ))

    # 5. Store Dashboards
    for db in parsed["dashboards"]:
        db_id = str(uuid.uuid4())
        cursor.execute("""
            INSERT INTO dashboards (
                id, project_id, file_id, name, zones_json, worksheets_included
            ) VALUES (?, ?, ?, ?, ?, ?)
        """, (
            db_id, project_id, file_id, db["name"],
            json.dumps(db.get("zones", [])), json.dumps(db.get("worksheets", []))
        ))

    # 6. Store & Translate Calculations using Deterministic Rule Engine scoped to uploaded workbook tables
    first_tbl_name = (parsed["tables"][0]["name"] if parsed["tables"] else "MainTable").strip("'")
    rule_engine = TableauToDAXRuleEngine(default_table=first_tbl_name)
    tbl_names_set = {t["name"].strip("'") for t in parsed["tables"]}
    col_names_set = {c["name"] for c in parsed["columns"]}

    for calc in parsed["calculations"]:
        calc_id = str(uuid.uuid4())
        conv = rule_engine.convert(calc["formula"], calc["caption"], table_name=first_tbl_name)
        c_type = calc["calc_type"]
        complexity = "High" if c_type in ("LOD", "Table Calculation") else ("Medium" if c_type == "Conditional" else "Low")
        approval_st = "Needs Review" if (c_type in ("LOD", "Table Calculation") or float(conv["confidence_score"]) < 90.0) else "Pending"

        cursor.execute("""
            INSERT INTO calculations (
                id, project_id, file_id, caption, formula, calc_type,
                converted_dax, conversion_method, status, confidence_score, notes,
                complexity, approval_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            calc_id, project_id, file_id, calc["caption"], calc["formula"], c_type,
            conv["dax"], conv["method"], conv["status"], conv["confidence_score"], conv["notes"],
            complexity, approval_st, datetime.utcnow().isoformat()
        ))

        # Run DAX validator against this workbook's own tables & columns
        issues = DAXValidator.validate(conv["dax"], tbl_names_set or None, col_names_set or None)
        for issue in issues:
            val_id = str(uuid.uuid4())
            cursor.execute("""
                INSERT INTO validations (id, project_id, rule_category, severity, target_entity, message, remediation, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'Flagged')
            """, (val_id, project_id, issue["category"], issue["severity"], calc["caption"], issue["message"], issue["remediation"]))

    # 7. Semantic Topology & Relationships
    classified = SemanticMapper.classify_tables(parsed["tables"], parsed["columns"])
    for cls_t in classified:
        if cls_t["is_fact"]:
            cursor.execute("UPDATE tables SET is_fact = 1 WHERE project_id = ? AND name = ?", (project_id, cls_t["name"]))

    inferred_rels = parsed.get("relationships", []) + SemanticMapper.infer_relationships(parsed["tables"], parsed["columns"])
    for rel in inferred_rels:
        rel_id = str(uuid.uuid4())
        cursor.execute("""
            INSERT INTO semantic_relationships (
                id, project_id, from_table, from_column, to_table, to_column, cardinality, cross_filter_direction, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
        """, (
            rel_id, project_id, rel["from_table"], rel["from_column"],
            rel["to_table"], rel["to_column"], rel.get("cardinality", "OneToMany"), rel.get("cross_filter_direction", "Single")
        ))

    # 8. Update Project Status
    cursor.execute("UPDATE projects SET status = 'In Progress', updated_at = ? WHERE id = ?", (datetime.utcnow().isoformat(), project_id))

    conn.commit()
    conn.close()

    log_audit(project_id, "Source File Uploaded", f"Uploaded & parsed '{filename}' ({summary['total_calculations']} calculations extracted)")

    return {
        "status": "success",
        "file_id": file_id,
        "filename": filename,
        "summary": summary
    }
