"""
BI Migration Intelligence Accelerator - Automated Test Suite
"""
from pathlib import Path
import asyncio
import io
import tempfile
import zipfile

from starlette.datastructures import UploadFile
import backend.config as app_config
import backend.database as app_db
from backend.parsers.twb_parser import TableauWorkbookParser
from backend.engines.lod_engine import LODTranslationEngine
from backend.engines.rule_engine import TableauToDAXRuleEngine
from backend.engines.semantic_mapper import SemanticMapper
from backend.engines.pq_synthesizer import PowerQuerySynthesizer
from backend.validators.dax_validator import DAXValidator
from backend.validators.assessment_engine import MigrationAssessmentEngine
from backend.generators.pbip_generator import PBIPGenerator
from backend.main import startup_event, seed_sample_project_if_empty

# Routers
from backend.routers import (
    projects, dashboard, analyzer, mapping, dax,
    model, powerquery, validation, assessment,
    generator, history, settings, upload
)

def test_twb_parser():
    sample_file = Path("samples/Superstore_Sales_Analytics.twb")
    assert sample_file.exists()
    parser = TableauWorkbookParser(file_path=str(sample_file))
    res = parser.parse_all()
    assert res["summary"]["total_calculations"] >= 8
    assert res["summary"]["total_worksheets"] >= 4
    assert res["summary"]["total_dashboards"] >= 1
    print("✓ TWB Parser Test Passed")

def test_lod_engine():
    fixed_formula = "{FIXED [Region] : SUM([Sales])}"
    dax_code, expl, score = LODTranslationEngine.translate_lod(fixed_formula, "Orders")
    assert "CALCULATE" in dax_code
    assert "ALLEXCEPT" in dax_code
    assert "'Orders'[Region]" in dax_code

    include_formula = "{INCLUDE [Customer ID] : AVG([Sales])}"
    dax_inc, expl_inc, score_inc = LODTranslationEngine.translate_lod(include_formula, "Orders")
    assert "KEEPFILTERS" in dax_inc

    exclude_formula = "{EXCLUDE [Category] : SUM([Profit])}"
    dax_exc, expl_exc, score_exc = LODTranslationEngine.translate_lod(exclude_formula, "Orders")
    assert "ALL" in dax_exc
    print("✓ LOD Engine Translation Test Passed")

def test_rule_engine():
    engine = TableauToDAXRuleEngine("Orders")

    # Conditional
    if_formula = 'IF [Profit] > 0 THEN "Profitable" ELSEIF [Profit] = 0 THEN "Zero" ELSE "Loss" END'
    conv = engine.convert(if_formula, "ProfitStatus")
    assert "IF(" in conv["dax"]

    # Running Sum
    run_formula = "RUNNING_SUM(SUM([Sales]))"
    conv_run = engine.convert(run_formula, "CumSales")
    assert "CALCULATE" in conv_run["dax"]
    assert "ALLSELECTED" in conv_run["dax"]

    # Date diff
    date_formula = 'DATEDIFF("month", [Order Date], [Ship Date])'
    conv_date = engine.convert(date_formula, "ShipDays")
    assert "DATEDIFF" in conv_date["dax"]
    assert "MONTH" in conv_date["dax"]

    # ZN
    zn_formula = "ZN([Discount])"
    conv_zn = engine.convert(zn_formula, "CleanDiscount")
    assert "COALESCE" in conv_zn["dax"]
    print("✓ Rule Engine Translation Test Passed")

def test_semantic_mapper():
    tables = [
        {"name": "Orders", "caption": "Orders"},
        {"name": "People", "caption": "People"}
    ]
    columns = [
        {"name": "Order ID", "data_type": "String", "table_name": "Orders", "role": "dimension"},
        {"name": "Sales", "data_type": "Double", "table_name": "Orders", "role": "measure"},
        {"name": "Region", "data_type": "String", "table_name": "Orders", "role": "dimension"},
        {"name": "Region", "data_type": "String", "table_name": "People", "role": "dimension"}
    ]
    classified = SemanticMapper.classify_tables(tables, columns)
    assert any(t["name"] == "Orders" and t["is_fact"] for t in classified)

    rels = SemanticMapper.infer_relationships(tables, columns)
    assert len(rels) >= 1
    assert rels[0]["from_table"] == "Orders"
    assert rels[0]["to_table"] == "People"
    print("✓ Semantic Mapper & Topology Detector Test Passed")

def test_pbip_generator():
    tables = [{"name": "Orders", "powerquery_m": "let Source = 1 in Source"}]
    columns = [{"name": "Sales", "data_type": "Double", "table_name": "Orders", "role": "measure"}]
    calculations = [{"caption": "Total Sales", "converted_dax": "[Total Sales] = SUM('Orders'[Sales])", "notes": "Test measure"}]
    relationships = []
    worksheets = [{"name": "SalesSheet", "recommended_pbi_visual": "clusteredBarChart"}]
    dashboards = [{"name": "ExecutiveOverview", "worksheets": ["SalesSheet"]}]

    zip_bytes = PBIPGenerator.generate_pbip_archive(
        "TestProject",
        tables,
        columns,
        calculations,
        relationships,
        worksheets,
        dashboards
    )
    assert len(zip_bytes) > 500
    print("✓ PBIP & TMDL Generator Test Passed")

def test_all_modules_apis():
    # Run API tests against an isolated temporary SQLite DB and uploads folder
    # so the user's production data/bi_migration.db is never polluted with sample data.
    orig_db_path = app_db.DB_PATH
    orig_cfg_db = app_config.DB_PATH
    orig_upload_dir = getattr(upload, "UPLOADS_DIR", None)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        tmp_path = Path(tmpdir)
        app_config.DB_PATH = tmp_path / "test_bi_migration.db"
        app_db.DB_PATH = app_config.DB_PATH
        if orig_upload_dir is not None:
            upload.UPLOADS_DIR = tmp_path / "uploads"
            upload.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        try:
            startup_event()
            seed_sample_project_if_empty()

            # 1. Projects
            projs = projects.list_projects()
            assert len(projs) >= 1
            project_id = projs[0]["id"]
            print(f"✓ Project List API Verified (Isolated Test Project: {projs[0]['name']})")

            # 1b. Isolated Upload Verification
            sample_twb = Path("samples/Superstore_Sales_Analytics.twb").read_bytes()
            uf = UploadFile(file=io.BytesIO(sample_twb), filename="Superstore_Sales_Analytics.twb")
            up_res = asyncio.run(upload.upload_source_file(project_id=project_id, file=uf, sample_name=None, replace_existing=True))
            assert up_res["summary"]["total_calculations"] >= 1
            assert up_res["summary"]["total_tables"] >= 1
            print(f"✓ Source Upload API Verified ({up_res['summary']['total_tables']} Tables, {up_res['summary']['total_calculations']} Calcs)")

            # 2. Dashboard Stats
            stats = dashboard.get_dashboard_stats()
            assert stats["kpis"]["total_projects"] >= 1
            print(f"✓ Dashboard Stats API Verified ({stats['kpis']['total_projects']} Projects, {stats['kpis']['extracted_calculations']} Calcs)")

            # 3. Report Analyzer
            analysis = analyzer.get_report_analysis(project_id)
            assert len(analysis["worksheets"]) >= 1
            print(f"✓ Report Analyzer API Verified ({len(analysis['worksheets'])} Worksheets, {len(analysis['dashboards'])} Dashboards)")

            # 4. Field Mapping
            mappings = mapping.get_mappings(project_id)
            assert len(mappings) >= 1
            print(f"✓ Field Mapping API Verified ({len(mappings)} Fields mapped)")

            # 5. Calculations
            calcs = dax.list_calculations(project_id)
            assert len(calcs) >= 1
            print(f"✓ DAX Studio API Verified ({len(calcs)} Calculations converted)")

            # 6. Semantic Model
            model_data = model.get_semantic_model(project_id)
            assert len(model_data["tables"]) >= 1
            print(f"✓ Semantic Model API Verified ({len(model_data['tables'])} Tables, {len(model_data['relationships'])} Relationships)")

            # 7. Power Query M
            pq_scripts = powerquery.get_powerquery_scripts(project_id)
            assert len(pq_scripts) >= 1
            print(f"✓ Power Query M API Verified ({len(pq_scripts)} M Scripts generated)")

            # 8. Validations
            val_res = validation.get_validations(project_id)
            assert "summary" in val_res
            assert "comparisons" in val_res
            print(f"✓ Validation Center API Verified ({val_res['summary']['total_flagged']} Validations, {len(val_res['comparisons'])} Comparisons)")

            # 9. Assessment
            assess_res = assessment.get_assessment(project_id)
            assert assess_res["feasibility_score"] >= 80
            print(f"✓ Migration Assessment API Verified (Score: {assess_res['feasibility_score']}%, Hours Saved: {assess_res['effort_estimation']['hours_saved']} hrs)")

            # 10. Generator Preview & PBIP Archive + TOM Uniqueness
            gen_prev = generator.preview_generated_assets(project_id)
            assert len(gen_prev["files"]) >= 5
            dl_resp = generator.download_pbip(project_id)
            assert len(dl_resp.body) > 1000
            with zipfile.ZipFile(io.BytesIO(dl_resp.body)) as zf:
                for name in zf.namelist():
                    if name.endswith(".tmdl") and "/tables/" in name:
                        members = []
                        for line in zf.read(name).decode("utf-8").splitlines():
                            s = line.strip()
                            if s.startswith("column ") or s.startswith("measure "):
                                members.append(s.split(" ", 1)[1].strip("'\"").lower())
                        assert len(members) == len(set(members)), f"Duplicate TOM names in {name}"
            print(f"✓ Power BI Generator API Verified (PBIP Zip size: {len(dl_resp.body)} bytes)")

            # 11. History
            hist = history.get_project_history(project_id)
            assert len(hist) >= 1
            print(f"✓ Project History API Verified ({len(hist)} Audit events logged)")

            # 12. Settings
            st = settings.get_settings()
            assert "provider" in st
            print("✓ Settings API Verified")
        finally:
            app_db.DB_PATH = orig_db_path
            app_config.DB_PATH = orig_cfg_db
            if orig_upload_dir is not None:
                upload.UPLOADS_DIR = orig_upload_dir

if __name__ == "__main__":
    test_twb_parser()
    test_lod_engine()
    test_rule_engine()
    test_semantic_mapper()
    test_pbip_generator()
    test_all_modules_apis()
    print("\n" + "=" * 65)
    print(" ALL 13 MODULES AND ENGINE TESTS PASSED END-TO-END! ")
    print("=" * 65)
