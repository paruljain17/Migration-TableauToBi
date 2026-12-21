"""
BI Migration Intelligence Accelerator - SQLite Database Layer
"""
import sqlite3
import json
import uuid
from datetime import datetime
from typing import List, Dict, Any, Optional
from backend.config import DB_PATH

def get_db_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=20.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn

def _ensure_column(cursor: sqlite3.Cursor, table_name: str, column_name: str, col_def: str):
    """Safely adds a column to an existing table without touching existing rows."""
    cursor.execute(f"PRAGMA table_info({table_name})")
    existing_cols = {row[1] for row in cursor.fetchall()}
    if column_name not in existing_cols:
        cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {col_def}")

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.executescript("""
    CREATE TABLE IF NOT EXISTS projects (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        source_platform TEXT NOT NULL DEFAULT 'Tableau',
        target_platform TEXT NOT NULL DEFAULT 'Power BI',
        description TEXT,
        owner TEXT NOT NULL DEFAULT 'Admin',
        status TEXT NOT NULL DEFAULT 'In Progress',
        target_mode TEXT NOT NULL DEFAULT 'Import',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS uploaded_files (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        filename TEXT NOT NULL,
        file_type TEXT NOT NULL,
        file_size INTEGER NOT NULL,
        file_path TEXT NOT NULL,
        datasources_count INTEGER DEFAULT 0,
        worksheets_count INTEGER DEFAULT 0,
        dashboards_count INTEGER DEFAULT 0,
        calculations_count INTEGER DEFAULT 0,
        uploaded_at TEXT NOT NULL,
        FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS datasources (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        file_id TEXT,
        name TEXT NOT NULL,
        connection_type TEXT DEFAULT 'Custom',
        details_json TEXT,
        FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS tables (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        datasource_id TEXT,
        name TEXT NOT NULL,
        caption TEXT,
        is_fact INTEGER DEFAULT 0,
        powerquery_m TEXT,
        FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS columns (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        table_id TEXT,
        name TEXT NOT NULL,
        caption TEXT,
        data_type TEXT NOT NULL,
        role TEXT DEFAULT 'dimension',
        target_column_name TEXT,
        target_data_type TEXT,
        mapping_confidence REAL DEFAULT 95.0,
        FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS calculations (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        file_id TEXT,
        caption TEXT NOT NULL,
        formula TEXT NOT NULL,
        calc_type TEXT DEFAULT 'Basic',
        converted_dax TEXT,
        conversion_method TEXT DEFAULT 'Rule Engine',
        status TEXT DEFAULT 'Converted',
        confidence_score REAL DEFAULT 95.0,
        notes TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS parameters (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        file_id TEXT,
        name TEXT NOT NULL,
        datatype TEXT DEFAULT 'String',
        current_value TEXT,
        FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS worksheets (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        file_id TEXT,
        name TEXT NOT NULL,
        visual_type TEXT DEFAULT 'bar',
        recommended_pbi_visual TEXT DEFAULT 'clusteredBarChart',
        shelves_json TEXT,
        filters_json TEXT,
        FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS dashboards (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        file_id TEXT,
        name TEXT NOT NULL,
        zones_json TEXT,
        worksheets_included TEXT,
        FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS semantic_relationships (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        from_table TEXT NOT NULL,
        from_column TEXT NOT NULL,
        to_table TEXT NOT NULL,
        to_column TEXT NOT NULL,
        cardinality TEXT DEFAULT 'OneToMany',
        cross_filter_direction TEXT DEFAULT 'Single',
        is_active INTEGER DEFAULT 1,
        FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS validations (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        rule_category TEXT NOT NULL,
        severity TEXT NOT NULL,
        target_entity TEXT NOT NULL,
        message TEXT NOT NULL,
        remediation TEXT,
        status TEXT DEFAULT 'Flagged',
        FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS audit_logs (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        action TEXT NOT NULL,
        details TEXT,
        user TEXT DEFAULT 'System',
        FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS system_settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """)

    # Non-destructive additive migrations for existing tables
    _ensure_column(cursor, "projects", "model_approved", "INTEGER DEFAULT 0")
    _ensure_column(cursor, "projects", "model_approved_at", "TEXT")
    _ensure_column(cursor, "columns", "approval_status", "TEXT DEFAULT 'Pending'")
    _ensure_column(cursor, "columns", "confidence_explanation", "TEXT")
    _ensure_column(cursor, "calculations", "complexity", "TEXT DEFAULT 'Low'")
    _ensure_column(cursor, "calculations", "approval_status", "TEXT DEFAULT 'Pending'")

    conn.commit()
    conn.close()

def log_audit(project_id: str, action: str, details: str = "", user: str = "Admin"):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO audit_logs (id, project_id, timestamp, action, details, user)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (str(uuid.uuid4()), project_id, datetime.utcnow().isoformat(), action, details, user))
    conn.commit()
    conn.close()

# Auto-initialize database on import
init_db()
