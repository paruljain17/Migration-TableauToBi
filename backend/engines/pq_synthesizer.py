"""
BI Migration Intelligence Accelerator - Power Query M Synthesizer
Generates production-grade Power Query M code for table transformations, schema typing, and column renaming.
"""
import os
from datetime import date, datetime
from typing import List, Dict, Any, Optional

class PowerQuerySynthesizer:
    """Synthesizes Power Query M code for Microsoft Power BI models."""

    @staticmethod
    def _format_m_literal(val: Any, data_type: str) -> str:
        """Formats a Python/CSV/Excel cell value as a valid Power Query M literal."""
        if val is None or val == "":
            return "null"
        dt = (data_type or "string").lower()
        if dt in ["int64", "integer", "int"]:
            try:
                return str(int(float(str(val).strip())))
            except Exception:
                return "null"
        elif dt in ["double", "real", "float", "number"]:
            try:
                return str(float(str(val).strip()))
            except Exception:
                return "null"
        elif dt in ["boolean", "bool"]:
            s = str(val).strip().lower()
            if s in ("true", "1", "yes"):
                return "true"
            if s in ("false", "0", "no"):
                return "false"
            return "null"
        elif dt in ["date", "datetime"]:
            if isinstance(val, datetime):
                if dt == "date":
                    return f"#date({val.year}, {val.month}, {val.day})"
                return f"#datetime({val.year}, {val.month}, {val.day}, {val.hour}, {val.minute}, {val.second})"
            if isinstance(val, date):
                return f"#date({val.year}, {val.month}, {val.day})"
            s = str(val).strip()[:10]
            parts = s.split("-")
            if len(parts) == 3 and all(p.isdigit() for p in parts):
                return f"#date({int(parts[0])}, {int(parts[1])}, {int(parts[2])})"
            escaped = str(val).replace('"', '""')
            return f'"{escaped}"'
        escaped = str(val).replace('"', '""').replace("\n", " ").replace("\r", " ")
        return f'"{escaped}"'

    @staticmethod
    def build_inline_table_m(
        table_name: str,
        columns: List[Dict[str, Any]],
        source_comment: str = "",
        sample_rows: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        """
        Builds a valid, self-contained Power Query M #table(...) definition with Table.TransformColumnTypes
        and optional embedded data rows extracted from a .twbx package.
        Ensures Power BI Desktop opens .pbip packages cleanly without credential prompts or M syntax errors.
        """
        col_names_list = []
        type_pairs = []
        ordered_cols = []
        seen_cols = set()
        for col in columns:
            c_name = (col.get("name") or col.get("source_col") or "").strip()
            if not c_name or c_name.lower() in seen_cols:
                continue
            seen_cols.add(c_name.lower())
            dt = col.get("data_type", "String")
            m_type = PowerQuerySynthesizer._map_m_type(dt)
            escaped_col = c_name.replace('"', '""')
            col_names_list.append(f'"{escaped_col}"')
            type_pairs.append(f'{{"{escaped_col}", {m_type}}}')
            ordered_cols.append((c_name, dt))

        if not col_names_list:
            col_names_list = ['"ID"']
            type_pairs = ['{"ID", Int64.Type}']
            ordered_cols = [("ID", "Int64")]

        cols_m = "{" + ", ".join(col_names_list) + "}"
        types_m = "{" + ", ".join(type_pairs) + "}"
        comment_block = f"{source_comment}\n" if source_comment else ""

        rows_m = "{}"
        if sample_rows:
            row_literals = []
            for row in sample_rows:
                # Case-insensitive lookup so Excel headers match Tableau column names
                row_lower = {str(k).strip().lower(): v for k, v in row.items()}
                vals = []
                for c_name, dt in ordered_cols:
                    raw_val = row.get(c_name) if c_name in row else row_lower.get(c_name.lower())
                    vals.append(PowerQuerySynthesizer._format_m_literal(raw_val, dt))
                row_literals.append("{" + ", ".join(vals) + "}")
            rows_m = "{\n        " + ",\n        ".join(row_literals) + "\n    }"

        return (
            f"let\n"
            f"{comment_block}"
            f"    Source = #table({cols_m}, {rows_m}),\n"
            f'    #"Changed Type" = Table.TransformColumnTypes(Source, {types_m})\n'
            f"in\n"
            f'    #"Changed Type"'
        )

    @staticmethod
    def synthesize_table_m(
        table_name: str,
        columns: List[Dict[str, Any]],
        connection_type: str = "SQL",
        server: str = "",
        database: str = "",
        filename: str = "",
        directory: str = "",
        sample_rows: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        """Generates a complete Power Query M script for a single table."""
        clean_tbl = (table_name or "MainTable").strip().strip("'")
        ctype = (connection_type or "").lower()
        clean_file = (filename or "").strip()
        if not clean_file and directory and clean_tbl:
            clean_file = os.path.join(directory, clean_tbl)

        # If the .twbx archive contained real embedded .xlsx/.csv rows, embed them directly into #table
        # so Power BI Desktop renders real visuals & data immediately without external file/credential failures.
        if sample_rows:
            comment = f'    // Embedded dataset extracted directly from packaged Tableau workbook ({len(sample_rows)} rows)'
            return PowerQuerySynthesizer.build_inline_table_m(clean_tbl, columns, comment, sample_rows=sample_rows)

        # Determine if an external source is actually configured and locally reachable
        if ctype in ["excel", "excel-direct"]:
            excel_path = (clean_file or f"C:\\Data\\{clean_tbl}.xlsx").replace("/", "\\")
            if clean_file and os.path.exists(clean_file):
                sheet_name = clean_tbl.rstrip("$")
                source_line = (
                    f'Source = Excel.Workbook(File.Contents("{excel_path}"), null, true),\n'
                    f'    SheetData = Source{{[Item="{sheet_name}",Kind="Sheet"]}}[Data],\n'
                    f'    PromotedHeaders = Table.PromoteHeaders(SheetData, [PromoteAllScalars=true])'
                )
                prev_ref = "PromotedHeaders"
            else:
                comment = (
                    f'    // Original Tableau Excel Source: {excel_path}\n'
                    f'    // Replace #table below with Excel.Workbook(File.Contents("<local-or-sharepoint-path>"), null, true) when loading live rows'
                )
                return PowerQuerySynthesizer.build_inline_table_m(clean_tbl, columns, comment)
        elif ctype in ["textscan", "csv", "text"]:
            csv_path = (clean_file or f"C:\\Data\\{clean_tbl}.csv").replace("/", "\\")
            if clean_file and os.path.exists(clean_file):
                source_line = f'Source = Csv.Document(File.Contents("{csv_path}"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.None])'
                prev_ref = "Source"
            else:
                comment = (
                    f'    // Original Tableau CSV Source: {csv_path}\n'
                    f'    // Replace #table below with Csv.Document(File.Contents("<path>"), ...) when loading live rows'
                )
                return PowerQuerySynthesizer.build_inline_table_m(clean_tbl, columns, comment)
        elif ctype in ["sql", "sqlserver"] and server and database and server.lower() != "localhost":
            source_line = f'Source = Sql.Database("{server}", "{database}", [Query="SELECT * FROM [dbo].[{clean_tbl}]"])'
            prev_ref = "Source"
        else:
            comment = (
                f'    // Original Tableau Connection: {connection_type or "Extract"}'
                + (f' (Server: {server}, DB: {database})' if (server or database) else '')
                + (f' (File: {clean_file})' if clean_file else '')
                + '\n    // Self-contained typed schema partition (connect live warehouse/file in Transform Data when ready)'
            )
            return PowerQuerySynthesizer.build_inline_table_m(clean_tbl, columns, comment)

        # Step 2: Transform Column Types for reachable live sources (keep raw column names matching TMDL sourceColumn)
        type_mappings = []
        seen_cols = set()
        for col in columns:
            c_name = (col.get("name") or "").strip()
            if not c_name or c_name.lower() in seen_cols:
                continue
            seen_cols.add(c_name.lower())
            dt = col.get("data_type", "String")
            m_type = PowerQuerySynthesizer._map_m_type(dt)
            type_mappings.append(f'{{"{c_name}", {m_type}}}')

        type_step = ""
        final_step = prev_ref
        if type_mappings:
            types_str = ", ".join(type_mappings)
            type_step = f',\n    #"Changed Type" = Table.TransformColumnTypes({prev_ref}, {{{types_str}}})'
            final_step = '#"Changed Type"'

        return f"""let
    {source_line}{type_step}
in
    {final_step}"""

    @staticmethod
    def _map_m_type(data_type: str) -> str:
        dt = data_type.lower()
        if dt in ["int64", "integer", "int"]:
            return "Int64.Type"
        elif dt in ["double", "real", "float", "number"]:
            return "type number"
        elif dt in ["date"]:
            return "type date"
        elif dt in ["datetime"]:
            return "type datetime"
        elif dt in ["boolean", "bool"]:
            return "type logical"
        return "type text"
