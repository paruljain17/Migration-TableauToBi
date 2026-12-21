"""
BI Migration Intelligence Accelerator - Migration Report & Export Router
Executive readiness scorecard, conversion & validation coverage, unsupported feature summary,
DAX/M/TMDL previews, and Excel (.xlsx), PDF (.pdf), and HTML report exports.
"""
from fastapi import APIRouter, Response, HTTPException
from fastapi.responses import HTMLResponse
import io
import json
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
import pymupdf

from backend.database import get_db_connection, log_audit
from backend.validators.assessment_engine import MigrationAssessmentEngine
from backend.parsers.twb_parser import TableauWorkbookParser

router = APIRouter(prefix="/api/projects/{project_id}/assessment", tags=["Migration Assessment"])


def _build_tmdl_preview(tables, columns, calculations, relationships):
    lines = ["// === model.tmdl ===", "model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", ""]
    for t in tables:
        lines.append(f"ref table '{t.get('name')}'")
    lines.append("")
    lines.append("// === relationships.tmdl ===")
    if not relationships:
        lines.append("// No relationships defined yet.")
    for r in relationships:
        lines.append(f"relationship rel_{r.get('from_table')}_{r.get('to_table')}")
        lines.append(f"\tfromColumn: '{r.get('from_table')}'[{r.get('from_column')}]")
        lines.append(f"\ttoColumn: '{r.get('to_table')}'[{r.get('to_column')}]")
        lines.append(f"\tcrossFilteringBehavior: {(r.get('cross_filter_direction') or 'single').lower()}")
        lines.append("")

    first_table = tables[0].get("name", "Orders") if tables else "Orders"
    for t in tables[:3]:
        t_name = t.get("name", "Table")
        lines.append(f"// === tables/{t_name}.tmdl ===")
        lines.append(f"table '{t_name}'")
        t_cols = [c for c in columns if c.get("table_id") == t.get("id")]
        for c in t_cols[:12]:
            c_name = c.get("target_column_name") or c.get("name")
            lines.append(f"\tcolumn '{c_name}'")
            lines.append(f"\t\tdataType: {c.get('target_data_type') or c.get('data_type', 'String')}")
            lines.append(f"\t\tsourceColumn: {c.get('name')}")
        if t_name == first_table:
            for m in calculations[:12]:
                dax_expr = (m.get("converted_dax") or "BLANK()").strip()
                if "=" in dax_expr:
                    dax_expr = dax_expr.split("=", 1)[1].strip()
                lines.append(f"\tmeasure '{m.get('caption')}' = {dax_expr}")
        lines.append("")
    return "\n".join(lines)


@router.get("")
def get_assessment(project_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
    proj_row = cursor.fetchone()
    if not proj_row:
        conn.close()
        raise HTTPException(status_code=404, detail="Project not found")
    project = dict(proj_row)

    cursor.execute("SELECT * FROM calculations WHERE project_id = ?", (project_id,))
    calculations = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM columns WHERE project_id = ?", (project_id,))
    columns = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM tables WHERE project_id = ?", (project_id,))
    tables = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM semantic_relationships WHERE project_id = ?", (project_id,))
    relationships = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM worksheets WHERE project_id = ?", (project_id,))
    worksheets = []
    for r in cursor.fetchall():
        ws = dict(r)
        ws["shelves"] = json.loads(ws["shelves_json"]) if ws.get("shelves_json") else {}
        ws["filters"] = json.loads(ws["filters_json"]) if ws.get("filters_json") else []
        worksheets.append(ws)

    cursor.execute("SELECT * FROM dashboards WHERE project_id = ?", (project_id,))
    dashboards = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM parameters WHERE project_id = ?", (project_id,))
    parameters = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM validations WHERE project_id = ?", (project_id,))
    validations = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT COUNT(*) FROM datasources WHERE project_id = ?", (project_id,))
    ds_count = cursor.fetchone()[0]

    conn.close()

    summary = {
        "total_datasources": ds_count,
        "total_worksheets": len(worksheets),
        "total_dashboards": len(dashboards),
        "total_calculations": len(calculations)
    }

    assessment = MigrationAssessmentEngine.evaluate(summary, calculations, worksheets, dashboards)
    assessment["project_name"] = project["name"]
    assessment["project_status"] = project["status"]
    assessment["target_mode"] = project.get("target_mode", "Import")
    assessment["model_approved"] = bool(project.get("model_approved"))

    # Real database conversion coverage
    total_calcs = len(calculations)
    converted_calcs = sum(1 for c in calculations if (c.get("converted_dax") or "").strip())
    approved_calcs = sum(1 for c in calculations if c.get("approval_status") == "Approved")
    total_cols = len(columns)
    approved_cols = sum(1 for c in columns if c.get("approval_status") == "Approved")

    conversion_pct = round((converted_calcs / total_calcs * 100), 1) if total_calcs > 0 else 0.0
    calc_approval_pct = round((approved_calcs / total_calcs * 100), 1) if total_calcs > 0 else 0.0
    mapping_approval_pct = round((approved_cols / total_cols * 100), 1) if total_cols > 0 else 0.0

    # Real database validation coverage
    total_vals = len(validations)
    resolved_vals = sum(1 for v in validations if v.get("status") == "Resolved")
    flagged_errors = sum(1 for v in validations if v.get("status") == "Flagged" and v.get("severity") == "Error")
    flagged_warnings = sum(1 for v in validations if v.get("status") == "Flagged" and v.get("severity") == "Warning")
    if total_vals > 0:
        validation_pct = round((resolved_vals / total_vals * 100), 1)
    elif total_calcs > 0 or total_cols > 0:
        validation_pct = 100.0
    else:
        validation_pct = 0.0

    unsupported = TableauWorkbookParser.detect_unsupported_features(calculations, worksheets, parameters)

    # Generated DAX, M, and TMDL snippets
    dax_bundle = "\n\n".join(
        f"// Measure: {c['caption']} ({c['calc_type']})\n{c.get('converted_dax') or ''}"
        for c in calculations
    ) or "// No DAX measures generated yet."

    m_bundle = "\n\n".join(
        f"// Table: {t['name']}\n{t.get('powerquery_m') or ''}"
        for t in tables
    ) or "// No Power Query M scripts generated yet."

    tmdl_bundle = _build_tmdl_preview(tables, columns, calculations, relationships)

    assessment["conversion_coverage"] = {
        "total_calculations": total_calcs,
        "converted_calculations": converted_calcs,
        "approved_calculations": approved_calcs,
        "conversion_percentage": conversion_pct,
        "calc_approval_percentage": calc_approval_pct,
        "total_fields": total_cols,
        "approved_fields": approved_cols,
        "mapping_approval_percentage": mapping_approval_pct
    }
    assessment["validation_coverage"] = {
        "total_validations": total_vals,
        "resolved_validations": resolved_vals,
        "flagged_errors": flagged_errors,
        "flagged_warnings": flagged_warnings,
        "validation_pass_percentage": validation_pct
    }
    assessment["unsupported_features"] = unsupported
    assessment["generated_artifacts_preview"] = {
        "dax": dax_bundle,
        "power_query_m": m_bundle,
        "tmdl": tmdl_bundle
    }

    return assessment


def _render_report_html(data: dict) -> str:
    eff = data["effort_estimation"]
    cov = data["conversion_coverage"]
    val = data["validation_coverage"]
    unsupported = data.get("unsupported_features", [])

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Migration Assessment Dossier - {data['project_name']}</title>
  <style>
    body {{ font-family: 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background: #FFFFFF; color: #211B27; padding: 32px; line-height: 1.5; }}
    .header {{ border-bottom: 2px solid #EDE4ED; padding-bottom: 18px; margin-bottom: 24px; }}
    .title {{ font-size: 24px; font-weight: 700; color: #711B70; margin: 0 0 6px 0; }}
    .tagline {{ font-size: 13px; color: #706777; margin: 0; }}
    .kpi-grid {{ display: table; width: 100%; border-spacing: 12px; margin-bottom: 24px; }}
    .kpi-card {{ display: table-cell; background: #F8F3F8; border: 1px solid #EDE4ED; border-radius: 10px; padding: 14px; text-align: center; width: 25%; }}
    .kpi-val {{ font-size: 24px; font-weight: 800; color: #711B70; margin-bottom: 4px; }}
    .kpi-lbl {{ font-size: 11px; font-weight: 600; color: #706777; text-transform: uppercase; }}
    h2 {{ font-size: 17px; color: #711B70; margin-top: 26px; border-bottom: 1px solid #EDE4ED; padding-bottom: 6px; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 12.5px; }}
    th, td {{ padding: 9px 12px; text-align: left; border-bottom: 1px solid #EDE4ED; }}
    th {{ background: #F8F3F8; color: #711B70; font-weight: 600; }}
    .badge {{ display: inline-block; padding: 3px 8px; border-radius: 12px; font-size: 11px; font-weight: 600; }}
    .badge-success {{ background: #E3F8F2; color: #159B78; }}
    .badge-warning {{ background: #FEF6EB; color: #E69A32; }}
    @media print {{ body {{ padding: 12px; }} }}
  </style>
</head>
<body>
  <div class="header">
    <h1 class="title">BI Migration Intelligence Accelerator</h1>
    <p class="tagline">Executive Migration Report & Readiness Dossier • Project: <strong>{data['project_name']}</strong> • Mode: {data['target_mode']}</p>
  </div>

  <div class="kpi-grid">
    <div class="kpi-card">
      <div class="kpi-val">{data['feasibility_score']}%</div>
      <div class="kpi-lbl">Feasibility Score</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-val">{data['complexity_tier']}</div>
      <div class="kpi-lbl">Complexity Tier</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-val">{cov['conversion_percentage']}%</div>
      <div class="kpi-lbl">Conversion Coverage</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-val">{eff['hours_saved']} hrs</div>
      <div class="kpi-lbl">Labor Hours Saved</div>
    </div>
  </div>

  <h2>1. Readiness, Coverage & Labor Impact</h2>
  <p>Manual baseline effort: <strong>{eff['manual_hours']} hrs</strong> | Accelerated effort: <strong>{eff['accelerated_hours']} hrs</strong> ({eff['effort_reduction_percentage']}% reduction).<br/>
  Calculations converted: <strong>{cov['converted_calculations']} / {cov['total_calculations']}</strong> ({cov['approved_calculations']} approved) • Field mappings approved: <strong>{cov['approved_fields']} / {cov['total_fields']}</strong>.<br/>
  Validation coverage: <strong>{val['resolved_validations']} / {val['total_validations']}</strong> resolved ({val['flagged_errors']} errors, {val['flagged_warnings']} warnings flagged).</p>

  <h2>2. Feature & Visual Parity Matrix</h2>
  <table>
    <thead>
      <tr>
        <th>Tableau Capability</th>
        <th>Source Status</th>
        <th>Recommended Power BI Target</th>
        <th>Fidelity Rating</th>
      </tr>
    </thead>
    <tbody>
"""
    for p in data["parity_matrix"]:
        html += f"""
      <tr>
        <td><strong>{p['feature']}</strong></td>
        <td>{p['tableau_status']}</td>
        <td>{p['powerbi_status']}</td>
        <td><span class="badge badge-success">{p['fidelity']}</span></td>
      </tr>"""

    html += """
    </tbody>
  </table>

  <h2>3. Unsupported & Adaptation Feature Summary</h2>
  <table>
    <thead>
      <tr>
        <th>Entity</th>
        <th>Category</th>
        <th>Severity</th>
        <th>Tableau Feature</th>
        <th>Recommended Action</th>
      </tr>
    </thead>
    <tbody>
"""
    if not unsupported:
        html += '<tr><td colspan="5">No unsupported Tableau features detected.</td></tr>'
    else:
        for u in unsupported:
            html += f"""
      <tr>
        <td><strong>{u['entity']}</strong></td>
        <td>{u['category']}</td>
        <td><span class="badge badge-warning">{u['severity']}</span></td>
        <td>{u['tableau_feature']}</td>
        <td>{u['recommendation']}</td>
      </tr>"""

    html += """
    </tbody>
  </table>
</body>
</html>"""
    return html


@router.get("/export-html", response_class=HTMLResponse)
def export_assessment_html(project_id: str):
    data = get_assessment(project_id)
    return _render_report_html(data)


@router.get("/export-pdf")
def export_assessment_pdf(project_id: str):
    data = get_assessment(project_id)
    html_content = _render_report_html(data)

    pdf_buffer = io.BytesIO()
    story = pymupdf.Story(html=html_content)
    writer = pymupdf.DocumentWriter(pdf_buffer)
    mediabox = pymupdf.paper_rect("a4")
    where = mediabox + (36, 36, -36, -36)

    more = True
    while more:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device, None)
        writer.end_page()
    writer.close()

    pdf_bytes = pdf_buffer.getvalue()
    safe_name = "".join(c for c in data["project_name"] if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_") or "Migration_Report"
    log_audit(project_id, "PDF Report Exported", f"Exported PDF assessment dossier for '{data['project_name']}'")

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={safe_name}_Migration_Report.pdf"}
    )


@router.get("/export-excel")
def export_assessment_excel(project_id: str):
    data = get_assessment(project_id)

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM calculations WHERE project_id = ?", (project_id,))
    calcs = [dict(r) for r in cursor.fetchall()]

    cursor.execute("""
        SELECT c.*, t.name as table_name
        FROM columns c JOIN tables t ON c.table_id = t.id
        WHERE c.project_id = ?
    """, (project_id,))
    cols = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM semantic_relationships WHERE project_id = ?", (project_id,))
    rels = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM tables WHERE project_id = ?", (project_id,))
    tbls = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM validations WHERE project_id = ?", (project_id,))
    vals = [dict(r) for r in cursor.fetchall()]
    conn.close()

    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="711B70", end_color="711B70", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    def style_header(ws, row_idx=1):
        for cell in ws[row_idx]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="left", vertical="center")

    # Sheet 1: Executive Summary
    ws_sum = wb.active
    ws_sum.title = "Executive Summary"
    ws_sum.append(["Metric", "Value"])
    style_header(ws_sum)
    eff = data["effort_estimation"]
    cov = data["conversion_coverage"]
    val = data["validation_coverage"]
    summary_rows = [
        ("Project Name", data["project_name"]),
        ("Project Status", data["project_status"]),
        ("Feasibility Score", f"{data['feasibility_score']}%"),
        ("Complexity Tier", data["complexity_tier"]),
        ("Manual Baseline Hours", eff["manual_hours"]),
        ("Accelerated Migration Hours", eff["accelerated_hours"]),
        ("Hours Saved", eff["hours_saved"]),
        ("Calculations Converted", f"{cov['converted_calculations']} / {cov['total_calculations']} ({cov['conversion_percentage']}%)"),
        ("Calculations Approved", f"{cov['approved_calculations']} / {cov['total_calculations']}"),
        ("Field Mappings Approved", f"{cov['approved_fields']} / {cov['total_fields']}"),
        ("Validation Pass Rate", f"{val['validation_pass_percentage']}%"),
        ("Flagged Errors / Warnings", f"{val['flagged_errors']} Errors / {val['flagged_warnings']} Warnings"),
    ]
    for r in summary_rows:
        ws_sum.append(list(r))

    # Sheet 2: DAX Calculations
    ws_calc = wb.create_sheet("DAX Conversions")
    ws_calc.append(["Caption", "Type", "Complexity", "Source Tableau Formula", "Converted DAX", "Method", "Confidence %", "Approval Status"])
    style_header(ws_calc)
    for c in calcs:
        ws_calc.append([
            c.get("caption"), c.get("calc_type"), c.get("complexity", "Low"),
            c.get("formula"), c.get("converted_dax"), c.get("conversion_method"),
            c.get("confidence_score"), c.get("approval_status", "Pending")
        ])

    # Sheet 3: Field Mappings
    ws_map = wb.create_sheet("Field Mappings")
    ws_map.append(["Source Table", "Source Column", "Source Type", "Target Column", "Target Type", "Confidence %", "Approval Status"])
    style_header(ws_map)
    for m in cols:
        ws_map.append([
            m.get("table_name"), m.get("name"), m.get("data_type"),
            m.get("target_column_name"), m.get("target_data_type"),
            m.get("mapping_confidence"), m.get("approval_status", "Pending")
        ])

    # Sheet 4: Semantic Model & Power Query M
    ws_mod = wb.create_sheet("Semantic Model & M")
    ws_mod.append(["Table", "Role", "Power Query M Script"])
    style_header(ws_mod)
    for t in tbls:
        ws_mod.append([t.get("name"), "Fact" if t.get("is_fact") else "Dimension", t.get("powerquery_m")])
    ws_mod.append([])
    ws_mod.append(["From Table", "From Column", "To Table", "To Column", "Cardinality", "Cross Filter"])
    style_header(ws_mod, ws_mod.max_row)
    for r in rels:
        ws_mod.append([r.get("from_table"), r.get("from_column"), r.get("to_table"), r.get("to_column"), r.get("cardinality"), r.get("cross_filter_direction")])

    # Sheet 5: Validations & Unsupported
    ws_val = wb.create_sheet("Validations & Unsupported")
    ws_val.append(["Severity", "Category", "Entity", "Message", "Remediation", "Status"])
    style_header(ws_val)
    for v in vals:
        ws_val.append([v.get("severity"), v.get("rule_category"), v.get("target_entity"), v.get("message"), v.get("remediation"), v.get("status")])

    for ws in wb.worksheets:
        for col in ws.columns:
            max_len = max((len(str(cell.value or "")) for cell in col), default=12)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 14), 52)

    out_buf = io.BytesIO()
    wb.save(out_buf)
    out_buf.seek(0)

    safe_name = "".join(c for c in data["project_name"] if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_") or "Migration_Report"
    log_audit(project_id, "Excel Report Exported", f"Exported Excel workbook report for '{data['project_name']}'")

    return Response(
        content=out_buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={safe_name}_Migration_Report.xlsx"}
    )
