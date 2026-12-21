"""
BI Migration Intelligence Accelerator - Dashboard Router (Module 1)
"""
from fastapi import APIRouter
from backend.database import get_db_connection

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])

@router.get("/stats")
def get_dashboard_stats():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Fetch projects with actual artifact, validation & manual review counts for workflow consistency
    cursor.execute("""
        SELECT p.id, p.status,
            (SELECT COUNT(*) FROM uploaded_files WHERE project_id = p.id) as files_count,
            (SELECT COUNT(*) FROM validations WHERE project_id = p.id AND status = 'Flagged') as flagged_count,
            (SELECT COUNT(*) FROM validations WHERE project_id = p.id AND severity = 'Error' AND status = 'Flagged') as error_count,
            (SELECT COUNT(*) FROM calculations WHERE project_id = p.id AND (
                status IN ('Needs Review', 'Error', 'Pending')
                OR COALESCE(approval_status, 'Pending') = 'Needs Review'
                OR (COALESCE(approval_status, 'Pending') != 'Approved' AND (confidence_score < 90.0 OR calc_type IN ('LOD', 'Table Calculation')))
            )) as review_count
        FROM projects p
    """)
    project_rows = cursor.fetchall()
    total_projects = len(project_rows)
    completed_projects = 0
    in_progress_projects = 0
    failed_projects = 0

    for p in project_rows:
        st = p["status"]
        if st == "Failed":
            failed_projects += 1
        elif st == "Completed" and p["files_count"] > 0 and p["flagged_count"] == 0 and p["review_count"] == 0:
            completed_projects += 1
        else:
            in_progress_projects += 1

    # Actual workbooks analyzed & calculations from DB
    cursor.execute("SELECT COUNT(*) FROM uploaded_files")
    uploaded_files_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM calculations")
    extracted_calcs_count = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM calculations
        WHERE (status = 'Converted' OR COALESCE(approval_status, 'Pending') = 'Approved')
          AND converted_dax IS NOT NULL AND TRIM(converted_dax) != ''
    """)
    converted_calcs_count = cursor.fetchone()[0]

    # Calculations requiring manual review
    cursor.execute("""
        SELECT COUNT(*) FROM calculations
        WHERE status IN ('Needs Review', 'Error', 'Pending')
           OR COALESCE(approval_status, 'Pending') = 'Needs Review'
           OR (
               COALESCE(approval_status, 'Pending') != 'Approved'
               AND (confidence_score < 90.0 OR calc_type IN ('LOD', 'Table Calculation'))
           )
    """)
    manual_review_count = cursor.fetchone()[0]

    # Pending validations
    cursor.execute("SELECT COUNT(*) FROM validations WHERE status = 'Flagged'")
    pending_validations_count = cursor.fetchone()[0]

    # Calculation Types Breakdown
    cursor.execute("SELECT calc_type, COUNT(*) FROM calculations GROUP BY calc_type")
    calc_type_distribution = dict(cursor.fetchall())

    # Visual Types Breakdown (normalized casing so 'Bar' and 'bar' merge cleanly)
    cursor.execute("SELECT visual_type, COUNT(*) FROM worksheets GROUP BY visual_type")
    visual_type_distribution = {}
    for v_type, cnt in cursor.fetchall():
        norm_key = (v_type or "bar").strip().title()
        visual_type_distribution[norm_key] = visual_type_distribution.get(norm_key, 0) + cnt

    # Recent Activity
    cursor.execute("""
        SELECT a.*, p.name as project_name
        FROM audit_logs a
        LEFT JOIN projects p ON a.project_id = p.id
        ORDER BY a.timestamp DESC
        LIMIT 12
    """)
    recent_activities = [dict(row) for row in cursor.fetchall()]

    conn.close()

    conversion_rate = round((converted_calcs_count / extracted_calcs_count * 100), 1) if extracted_calcs_count > 0 else 0.0

    return {
        "kpis": {
            "total_projects": total_projects,
            "completed_migrations": completed_projects,
            "in_progress_migrations": in_progress_projects,
            "failed_migrations": failed_projects,
            "uploaded_files": uploaded_files_count,
            "total_workbooks_analyzed": uploaded_files_count,
            "extracted_calculations": extracted_calcs_count,
            "converted_calculations": converted_calcs_count,
            "calculations_requiring_manual_review": manual_review_count,
            "pending_validations": pending_validations_count,
            "conversion_success_rate": conversion_rate
        },
        "charts": {
            "calc_types": calc_type_distribution,
            "visual_types": visual_type_distribution,
            "project_statuses": {
                "Completed": completed_projects,
                "In Progress": in_progress_projects,
                "Failed": failed_projects
            }
        },
        "recent_activities": recent_activities
    }
