"""
BI Migration Intelligence Accelerator - FastAPI Main Server
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
import os
import uuid
from datetime import datetime

from backend.config import FRONTEND_DIR, SAMPLES_DIR, APP_NAME, APP_VERSION
from backend.database import get_db_connection, init_db
from backend.parsers.twb_parser import TableauWorkbookParser
from backend.engines.semantic_mapper import SemanticMapper
from backend.engines.rule_engine import TableauToDAXRuleEngine
from backend.engines.pq_synthesizer import PowerQuerySynthesizer
from backend.validators.dax_validator import DAXValidator

# Routers
from backend.routers import (
    projects, dashboard, upload, analyzer, mapping,
    dax, model, powerquery, validation, assessment,
    generator, history, settings
)

app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="Enterprise platform for automated migration of Business Intelligence solutions from Tableau to Microsoft Power BI."
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Routers
app.include_router(dashboard.router)
app.include_router(projects.router)
app.include_router(upload.router)
app.include_router(analyzer.router)
app.include_router(mapping.router)
app.include_router(dax.router)
app.include_router(model.router)
app.include_router(powerquery.router)
app.include_router(validation.router)
app.include_router(assessment.router)
app.include_router(generator.router)
app.include_router(history.router)
app.include_router(settings.router)

def seed_sample_project_if_empty():
    """Auto-seeds a rich sample project on initial run for immediate interactive demonstration."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM projects")
    count = cursor.fetchone()[0]

    if count == 0:
        sample_file = SAMPLES_DIR / "Superstore_Sales_Analytics.twb"
        if sample_file.exists():
            proj_id = str(uuid.uuid4())
            now = datetime.utcnow().isoformat()
            cursor.execute("""
                INSERT INTO projects (id, name, source_platform, target_platform, description, owner, status, target_mode, created_at, updated_at)
                VALUES (?, 'Global Superstore Enterprise Migration', 'Tableau', 'Power BI', 'Enterprise sales, margin and customer profitability migration project with LOD and table calcs.', 'Sarah Jenkins (BI Lead)', 'In Progress', 'Import', ?, ?)
            """, (proj_id, now, now))

            # Parse sample
            parser = TableauWorkbookParser(file_path=str(sample_file))
            parsed = parser.parse_all()
            summary = parsed["summary"]

            file_id = str(uuid.uuid4())
            cursor.execute("""
                INSERT INTO uploaded_files (id, project_id, filename, file_type, file_size, file_path, datasources_count, worksheets_count, dashboards_count, calculations_count, uploaded_at)
                VALUES (?, ?, 'Superstore_Sales_Analytics.twb', '.twb', ?, ?, ?, ?, ?, ?, ?)
            """, (file_id, proj_id, sample_file.stat().st_size, str(sample_file), summary["total_datasources"], summary["total_worksheets"], summary["total_dashboards"], summary["total_calculations"], now))

            # Store datasources, tables & columns
            for ds in parsed["datasources"]:
                ds_id = str(uuid.uuid4())
                cursor.execute("""
                    INSERT INTO datasources (id, project_id, file_id, name, connection_type, details_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (ds_id, proj_id, file_id, ds["name"], ds.get("connection_type", "SQL"), "{}"))

                for tbl in ds.get("tables", []):
                    tbl_id = str(uuid.uuid4())
                    pq_m = PowerQuerySynthesizer.synthesize_table_m(tbl["name"], tbl.get("columns", []), "SQL")
                    cursor.execute("""
                        INSERT INTO tables (id, project_id, datasource_id, name, caption, is_fact, powerquery_m)
                        VALUES (?, ?, ?, ?, ?, 0, ?)
                    """, (tbl_id, proj_id, ds_id, tbl["name"], tbl.get("caption", tbl["name"]), pq_m))

                    for col in tbl.get("columns", []):
                        col_id = str(uuid.uuid4())
                        cursor.execute("""
                            INSERT INTO columns (id, project_id, table_id, name, caption, data_type, role, target_column_name, target_data_type, mapping_confidence)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 96.0)
                        """, (col_id, proj_id, tbl_id, col["name"], col.get("caption", col["name"]), col.get("data_type", "String"), col.get("role", "dimension"), col.get("caption", col["name"]), col.get("data_type", "String")))

            # Store Worksheets
            for ws in parsed["worksheets"]:
                ws_id = str(uuid.uuid4())
                import json
                cursor.execute("""
                    INSERT INTO worksheets (id, project_id, file_id, name, visual_type, recommended_pbi_visual, shelves_json, filters_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (ws_id, proj_id, file_id, ws["name"], ws["visual_type"], ws["recommended_pbi_visual"], json.dumps({"rows": ws["rows"], "cols": ws["cols"], "encodings": ws["encodings"]}), json.dumps(ws.get("filters", []))))

            # Store Dashboards
            for db in parsed["dashboards"]:
                db_id = str(uuid.uuid4())
                import json
                cursor.execute("""
                    INSERT INTO dashboards (id, project_id, file_id, name, zones_json, worksheets_included)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (db_id, proj_id, file_id, db["name"], json.dumps(db.get("zones", [])), json.dumps(db.get("worksheets", []))))

            # Store & Convert Calculations
            rule_engine = TableauToDAXRuleEngine()
            for calc in parsed["calculations"]:
                calc_id = str(uuid.uuid4())
                conv = rule_engine.convert(calc["formula"], calc["caption"], table_name="Orders")
                cursor.execute("""
                    INSERT INTO calculations (id, project_id, file_id, caption, formula, calc_type, converted_dax, conversion_method, status, confidence_score, notes, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (calc_id, proj_id, file_id, calc["caption"], calc["formula"], calc["calc_type"], conv["dax"], conv["method"], conv["status"], conv["confidence_score"], conv["notes"], now))

                # DAX validations
                for issue in DAXValidator.validate(conv["dax"]):
                    cursor.execute("""
                        INSERT INTO validations (id, project_id, rule_category, severity, target_entity, message, remediation, status)
                        VALUES (lower(hex(randomblob(16))), ?, ?, ?, ?, ?, ?, 'Flagged')
                    """, (proj_id, issue["category"], issue["severity"], calc["caption"], issue["message"], issue["remediation"]))

            # Classify tables & relationships
            classified = SemanticMapper.classify_tables(parsed["tables"], parsed["columns"])
            for cls_t in classified:
                if cls_t["is_fact"]:
                    cursor.execute("UPDATE tables SET is_fact = 1 WHERE project_id = ? AND name = ?", (proj_id, cls_t["name"]))

            for rel in SemanticMapper.infer_relationships(parsed["tables"], parsed["columns"]):
                cursor.execute("""
                    INSERT INTO semantic_relationships (id, project_id, from_table, from_column, to_table, to_column, cardinality, cross_filter_direction, is_active)
                    VALUES (lower(hex(randomblob(16))), ?, ?, ?, ?, ?, ?, ?, 1)
                """, (proj_id, rel["from_table"], rel["from_column"], rel["to_table"], rel["to_column"], rel["cardinality"], rel["cross_filter_direction"]))

            # Log audit
            cursor.execute("""
                INSERT INTO audit_logs (id, project_id, timestamp, action, details, user)
                VALUES (lower(hex(randomblob(16))), ?, ?, 'Project Initialized', 'Auto-seeded sample Superstore project with 8 calculations, 4 worksheets, and star schema relationships', 'System')
            """, (proj_id, now))

            conn.commit()

    conn.close()

@app.middleware("http")
async def disable_static_cache(request, call_next):
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response

@app.on_event("startup")
def startup_event():
    init_db()

# Static Frontend mounting
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/")
    def serve_index():
        return FileResponse(FRONTEND_DIR / "index.html")
