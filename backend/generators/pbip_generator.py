"""
BI Migration Intelligence Accelerator - Power BI Project (PBIP) & TMDL Generator
Emits Microsoft-schema-compliant .pbip projects, .Report (definition.pbir + report.json),
and .SemanticModel (definition.pbism + TMDL definitions).
"""
import json
import os
import re
import zipfile
import io
import uuid
from typing import Dict, Any, List, Set, Tuple
from backend.engines.pq_synthesizer import PowerQuerySynthesizer


class PBIPGenerator:
    """Generates standard Microsoft Power BI Project (.pbip) folder structures and archives."""

    @staticmethod
    def _stable_guid(seed: str) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"bi-migration-{seed}"))

    @staticmethod
    def _tmdl_ident(name: str) -> str:
        """Formats a TMDL identifier safely without double-quoting already quoted names."""
        clean = (name or "Item").strip().strip("'")
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", clean):
            return clean
        escaped = clean.replace("'", "''")
        return f"'{escaped}'"

    @staticmethod
    def _safe_file_stem(name: str) -> str:
        """Sanitizes a table name for use as a .tmdl filename."""
        clean = (name or "Table").strip().strip("'")
        return re.sub(r'[<>:"/\\|?*]', "_", clean) or "Table"

    @staticmethod
    def _deduplicate_model(
        tables: List[Dict[str, Any]],
        columns: List[Dict[str, Any]],
        calculations: List[Dict[str, Any]],
        relationships: List[Dict[str, Any]]
    ):
        """Deduplicates tables, columns, calculations, and relationships case-insensitively to satisfy TOM rules."""
        # 1. Deduplicate tables by lowercase name & file stem
        unique_tables: Dict[str, Dict[str, Any]] = {}
        table_id_to_key: Dict[str, str] = {}
        seen_file_stems = set()
        for t in tables:
            t_name = (t.get("name") or "Table").strip().strip("'")
            t_key = t_name.lower()
            stem_key = PBIPGenerator._safe_file_stem(t_name).lower()
            if t.get("id"):
                table_id_to_key[t["id"]] = t_key
            if t_key not in unique_tables and stem_key not in seen_file_stems:
                seen_file_stems.add(stem_key)
                unique_tables[t_key] = {**t, "name": t_name, "_key": t_key}

        if not unique_tables:
            unique_tables["orders"] = {
                "name": "Orders",
                "_key": "orders",
                "powerquery_m": 'let\n    Source = #table({"ID"}, {{1}})\nin\n    Source'
            }

        # 2. Deduplicate columns per table (case-insensitive, since TOM collection keys are case-insensitive!)
        table_cols_map: Dict[str, Dict[str, Dict[str, Any]]] = {k: {} for k in unique_tables}
        for c in columns:
            raw_t = (c.get("table_name") or "").strip().strip("'").lower()
            t_key = raw_t if raw_t in unique_tables else table_id_to_key.get(c.get("table_id"), "")
            if t_key not in unique_tables:
                t_key = next(iter(unique_tables))
            col_target = (c.get("target_column_name") or c.get("caption") or c.get("name") or "Column").strip().strip("'")
            col_key = col_target.lower()
            if col_key not in table_cols_map[t_key]:
                table_cols_map[t_key][col_key] = {
                    **c,
                    "table_name": unique_tables[t_key]["name"],
                    "resolved_name": col_target,
                    "source_col": (c.get("name") or col_target).strip()
                }

        # 3. Deduplicate measures globally by lowercase caption (TOM measure names are globally unique)
        unique_calcs: Dict[str, Dict[str, Any]] = {}
        for calc in calculations:
            cap = (calc.get("caption") or "Measure").strip().strip("'")
            cap_key = cap.lower()
            if cap_key not in unique_calcs:
                unique_calcs[cap_key] = {**calc, "caption": cap}

        # 4. Deduplicate valid relationships (case-insensitive, tolerant of trailing '$')
        table_alias_lookup = {}
        for k in unique_tables:
            table_alias_lookup[k] = k
            table_alias_lookup[k.rstrip("$")] = k
            table_alias_lookup[f"{k}$"] = k

        valid_rels: List[Dict[str, Any]] = []
        seen_rels = set()
        for r in relationships:
            ft_raw = (r.get("from_table") or "").strip().strip("'")
            fc = (r.get("from_column") or "").strip().strip("'")
            tt_raw = (r.get("to_table") or "").strip().strip("'")
            tc = (r.get("to_column") or "").strip().strip("'")
            ft_k = table_alias_lookup.get(ft_raw.lower(), "")
            tt_k = table_alias_lookup.get(tt_raw.lower(), "")
            if ft_k in unique_tables and tt_k in unique_tables and ft_k != tt_k and fc and tc:
                sig = (ft_k, fc.lower(), tt_k, tc.lower())
                if sig not in seen_rels:
                    seen_rels.add(sig)
                    valid_rels.append({
                        **r,
                        "from_table": unique_tables[ft_k]["name"],
                        "from_column": fc,
                        "to_table": unique_tables[tt_k]["name"],
                        "to_column": tc
                    })

        deduped_cols_map = {unique_tables[k]["name"]: list(cols_dict.values()) for k, cols_dict in table_cols_map.items()}
        return list(unique_tables.values()), deduped_cols_map, list(unique_calcs.values()), valid_rels

    @staticmethod
    def generate_pbip_archive(
        project_name: str,
        tables: List[Dict[str, Any]],
        columns: List[Dict[str, Any]],
        calculations: List[Dict[str, Any]],
        relationships: List[Dict[str, Any]],
        worksheets: List[Dict[str, Any]],
        dashboards: List[Dict[str, Any]]
    ) -> bytes:
        """
        Creates an in-memory ZIP archive containing a Microsoft-schema-compliant .pbip project.
        """
        safe_name = "".join(c for c in project_name if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_")
        if not safe_name:
            safe_name = "Migrated_PowerBI_Project"

        clean_tables, table_cols_map, clean_calcs, clean_rels = PBIPGenerator._deduplicate_model(
            tables, columns, calculations, relationships
        )

        zip_buffer = io.BytesIO()

        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            # 1. Root .pbip descriptor (pbipProperties/1.0.0/schema.json)
            pbip_manifest = {
                "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
                "version": "1.0",
                "artifacts": [
                    {
                        "report": {
                            "path": f"{safe_name}.Report"
                        }
                    }
                ],
                "settings": {
                    "enableAutoRecovery": True
                }
            }
            zf.writestr(f"{safe_name}/{safe_name}.pbip", json.dumps(pbip_manifest, indent=2))

            # 2. Report definition: definition.pbir (definitionProperties/1.0.0/schema.json)
            report_def = {
                "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/1.0.0/schema.json",
                "version": "1.0",
                "datasetReference": {
                    "byPath": {
                        "path": f"../{safe_name}.SemanticModel"
                    }
                }
            }
            zf.writestr(f"{safe_name}/{safe_name}.Report/definition.pbir", json.dumps(report_def, indent=2))

            # 3. Report layout: report.json (PBIR-Legacy format matching definition.pbir version 1.0)
            report_json = PBIPGenerator._build_report_json(
                dashboards, worksheets, clean_tables, table_cols_map, clean_calcs
            )
            zf.writestr(f"{safe_name}/{safe_name}.Report/report.json", json.dumps(report_json, indent=2))

            # 4. SemanticModel definition: definition.pbism (semanticModel/definitionProperties/1.0.0/schema.json)
            pbism_def = {
                "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
                "version": "4.2",
                "settings": {
                    "qnaEnabled": True
                }
            }
            zf.writestr(f"{safe_name}/{safe_name}.SemanticModel/definition.pbism", json.dumps(pbism_def, indent=2))

            # 5. TMDL Semantic Model files inside .SemanticModel/definition/
            PBIPGenerator._write_tmdl_files(
                zf, safe_name, clean_tables, table_cols_map, clean_calcs, clean_rels
            )

            # 6. Readme / Migration Metadata
            readme_text = f"""# {project_name} - Power BI Migration Package
Generated by BI Migration Intelligence Accelerator.

## IMPORTANT: How to Open in Power BI Desktop
1. **Extract (Unzip)** this entire ZIP archive to a local folder on your computer first.
   (Do NOT double-click `{safe_name}.pbip` directly from inside the Windows ZIP preview, because Power BI Desktop needs the sibling `{safe_name}.Report` and `{safe_name}.SemanticModel` folders alongside it.)
2. Open **Microsoft Power BI Desktop**.
3. Double-click `{safe_name}/{safe_name}.pbip` to load the Report, TMDL Semantic Model, Power Query M scripts, and DAX Measures.

## Included Artifacts:
- `{safe_name}.pbip`: Power BI Project entry point (`pbipProperties/1.0.0`)
- `{safe_name}.Report/`: `definition.pbir` and `report.json` visual layout
- `{safe_name}.SemanticModel/`: `definition.pbism` (`version 4.2`) and modular TMDL files (`database.tmdl`, `model.tmdl`, `tables/*.tmdl`, `relationships.tmdl`)

## Migration Summary:
- Tables: {len(clean_tables)}
- Converted Measures: {len(clean_calcs)}
- Relationships: {len(clean_rels)}
- Visual Pages: {len(dashboards) or len(worksheets)}
"""
            zf.writestr(f"{safe_name}/MIGRATION_README.md", readme_text)

        zip_buffer.seek(0)
        return zip_buffer.getvalue()

    @staticmethod
    def _has_dax_aggregate(expr: str) -> bool:
        return bool(re.search(
            r"\b(SUM|SUMX|AVERAGE|AVERAGEX|COUNT|COUNTA|COUNTX|COUNTAX|COUNTROWS|DISTINCTCOUNT|MIN|MINX|MAX|MAXX|CALCULATE|RANKX)\s*\(",
            expr,
            re.IGNORECASE
        ))

    @staticmethod
    def _prepare_dax_members(
        calculations: List[Dict[str, Any]],
        first_table: str,
        physical_cols_lower: Set[str],
        table_names_lower: Set[str] = None
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Splits calculations into valid TMDL Calculated Columns vs Measures and rewrites:
        - Single-quoted string literals ('YES' -> "YES") while keeping table names ('Orders$') single-quoted
        - Row-level conditionals without aggregators into SUMX('Table', ...)
        - Invalid SUM('Table'[OtherMeasure]) calls referencing another Measure -> [OtherMeasure]
        - Bare dimension/bin copies (e.g. 'Table'[Age]) -> Calculated Column
        """
        parsed = []
        measure_names_lower: Set[str] = set()
        known_tbls = {t.lower() for t in (table_names_lower or set())}
        known_tbls.add(first_table.lower())

        def _convert_str_literals(m):
            if m.group(1):
                return m.group(1)
            lit = m.group(2)
            # Keep single quotes if this token is a known table reference (e.g. ALLEXCEPT('Orders$', ...))
            if lit.strip().lower() in known_tbls:
                return f"'{lit}'"
            return f'"{lit}"'

        # Pass 1: Normalize literals and classify Measure vs Calculated Column
        for calc in calculations:
            c_name = calc["caption"].strip("'")
            raw_dax = (calc.get("converted_dax") or "BLANK()").strip()
            if "=" in raw_dax:
                raw_dax = raw_dax.split("=", 1)[1].strip()
            if not raw_dax:
                raw_dax = "BLANK()"

            # Replace single-quoted string literals ('YES') with double-quoted strings ("YES")
            # while keeping 'TableName'[Column] and 'TableName' references untouched.
            body = re.sub(
                r"('(?:[^'\r\n]|'')*'\s*\[[^\]]+\])|(?<![A-Za-z0-9_\]])'([^'\r\n]*)'(?!\s*\[)",
                _convert_str_literals,
                raw_dax
            )

            has_agg = PBIPGenerator._has_dax_aggregate(body)
            is_bare_col = bool(re.fullmatch(r"(?:'[^']+'|\"[^\"]+\")?\[[^\]]+\]", body.strip()))
            has_col_ref = bool(re.search(r"'[^']+'\[[^\]]+\]", body))

            is_calc_col = False
            if not has_agg and has_col_ref:
                if is_bare_col and c_name.lower() not in physical_cols_lower:
                    is_calc_col = True
                elif re.search(r"\b(IF|SWITCH)\s*\(", body, re.IGNORECASE):
                    if re.search(r",\s*-?\d+(?:\.\d+)?\s*(?:,|\))", body):
                        body = f"SUMX('{first_table}', {body})"
                    elif c_name.lower() not in physical_cols_lower:
                        is_calc_col = True
                    else:
                        body = re.sub(r"('[^']+'\[[^\]]+\])", r"SELECTEDVALUE(\1)", body, count=1)
                else:
                    if c_name.lower() not in physical_cols_lower:
                        is_calc_col = True
                    else:
                        body = f"SELECTEDVALUE({body})"

            if not is_calc_col:
                measure_names_lower.add(c_name.lower())

            parsed.append({
                "orig": calc,
                "name": c_name,
                "body": body,
                "is_calc_col": is_calc_col
            })

        # Pass 2: Unwrap any invalid aggregator wrapping another Measure (e.g. SUM('HR data$'[Attrition Count]) -> [Attrition Count])
        calc_columns: List[Dict[str, Any]] = []
        measures: List[Dict[str, Any]] = []

        for item in parsed:
            body = item["body"]
            if not item["is_calc_col"] and measure_names_lower:
                def _unwrap_measure_agg(m):
                    ref_name = m.group(1).strip()
                    if ref_name.lower() in measure_names_lower:
                        return f"[{ref_name}]"
                    return m.group(0)

                body = re.sub(
                    r"\b(?:SUM|AVERAGE|MIN|MAX|COUNT|COUNTA|DISTINCTCOUNT)\s*\(\s*(?:'[^']+')?\s*\[([^\]]+)\]\s*\)",
                    _unwrap_measure_agg,
                    body,
                    flags=re.IGNORECASE
                )

                # Replace any qualified 'Table'[Measure] with unqualified [Measure]
                def _unqualify_measure(m):
                    ref_name = m.group(1).strip()
                    if ref_name.lower() in measure_names_lower:
                        return f"[{ref_name}]"
                    return m.group(0)

                body = re.sub(r"'[^']+'\[([^\]]+)\]", _unqualify_measure, body)

            entry = {**item["orig"], "resolved_name": item["name"], "resolved_dax": body}
            if item["is_calc_col"]:
                calc_columns.append(entry)
            else:
                measures.append(entry)

        return calc_columns, measures

    @staticmethod
    def _resolve_safe_partition_m(
        table_name: str,
        t_cols: List[Dict[str, Any]],
        raw_m: str
    ) -> str:
        """
        Ensures the TMDL M partition loads cleanly in Power BI Desktop without fake SQL credential popups
        (localhost;EnterpriseDW), missing local File.Contents paths, or broken Table.RenameColumns steps.
        """
        m_text = (raw_m or "").strip()
        cols_for_m = [{"name": c["source_col"], "data_type": c.get("target_data_type") or c.get("data_type", "String")} for c in t_cols]

        if not m_text:
            return PowerQuerySynthesizer.build_inline_table_m(table_name, cols_for_m)

        # Check for broken legacy "type table [#"Col" = type text]" syntax, placeholder SQL, Table.RenameColumns, or missing local files
        needs_fallback = False
        if (
            "type table [" in m_text
            or 'Sql.Database("localhost", "EnterpriseDW"' in m_text
            or "Table.RenameColumns" in m_text
        ):
            needs_fallback = True
        else:
            file_match = re.search(r'File\.Contents\s*\(\s*"([^"]+)"\s*\)', m_text)
            if file_match:
                fpath = file_match.group(1).replace("\\\\", "\\")
                if not os.path.exists(fpath):
                    needs_fallback = True

        if needs_fallback:
            header = (
                "    // Self-contained typed schema partition so .pbip opens cleanly in Power BI Desktop\n"
                "    // Original source template:\n"
                + "\n".join(f"    // {ln}" for ln in m_text.splitlines()[:4] if ln.strip())
            )
            return PowerQuerySynthesizer.build_inline_table_m(table_name, cols_for_m, header)

        return m_text

    @staticmethod
    def _write_tmdl_files(
        zf: zipfile.ZipFile,
        safe_name: str,
        tables: List[Dict[str, Any]],
        table_cols_map: Dict[str, List[Dict[str, Any]]],
        calculations: List[Dict[str, Any]],
        relationships: List[Dict[str, Any]]
    ):
        """Generates valid TMDL definition files inside <safe_name>.SemanticModel/definition/."""
        tmdl_root = f"{safe_name}/{safe_name}.SemanticModel/definition"

        # 1. database.tmdl (Required root database declaration)
        db_guid = PBIPGenerator._stable_guid(f"{safe_name}-db")
        database_tmdl = f"""database {db_guid}
\tcompatibilityLevel: 1567

"""
        zf.writestr(f"{tmdl_root}/database.tmdl", database_tmdl)

        # 2. model.tmdl
        model_lines = [
            "model Model",
            "\tculture: en-US",
            "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
            "\tsourceQueryCulture: en-US",
            "\tdataAccessOptions",
            "\t\tlegacyRedirects",
            "\t\treturnErrorValuesAsNull",
            ""
        ]
        for t in tables:
            t_name = t["name"]
            quoted_name = PBIPGenerator._tmdl_ident(t_name)
            model_lines.append(f"ref table {quoted_name}")
        model_lines.append("")
        zf.writestr(f"{tmdl_root}/model.tmdl", "\n".join(model_lines))

        # 3. relationships.tmdl (only if valid relationships exist)
        if relationships:
            rel_lines = []
            for idx, r in enumerate(relationships):
                rel_guid = PBIPGenerator._stable_guid(f"rel-{idx}-{r['from_table']}-{r['to_table']}")
                ft_q = PBIPGenerator._tmdl_ident(r["from_table"])
                tt_q = PBIPGenerator._tmdl_ident(r["to_table"])
                fc_q = PBIPGenerator._tmdl_ident(r["from_column"])
                tc_q = PBIPGenerator._tmdl_ident(r["to_column"])
                rel_lines.append(f"relationship {rel_guid}")
                rel_lines.append(f"\tfromColumn: {ft_q}.{fc_q}")
                rel_lines.append(f"\ttoColumn: {tt_q}.{tc_q}")
                if (r.get("cross_filter_direction") or "").lower() == "both":
                    rel_lines.append("\tcrossFilteringBehavior: bothDirections")
                rel_lines.append("")
            zf.writestr(f"{tmdl_root}/relationships.tmdl", "\n".join(rel_lines))

        # 4. Individual table TMDLs
        first_table = tables[0]["name"] if tables else "MainTable"
        for t in tables:
            t_name = t["name"]
            t_guid = PBIPGenerator._stable_guid(f"table-{t_name}")
            t_quoted = PBIPGenerator._tmdl_ident(t_name)
            t_file_stem = PBIPGenerator._safe_file_stem(t_name)
            tbl_lines = [
                f"table {t_quoted}",
                f"\tlineageTag: {t_guid}",
                ""
            ]

            t_cols = table_cols_map.get(t_name, [])
            col_names_lower = {c["resolved_name"].strip("'").lower() for c in t_cols}

            # Physical Columns
            for c in t_cols:
                c_name = c["resolved_name"]
                c_src = c["source_col"]
                c_dt = PBIPGenerator._bim_datatype(c.get("target_data_type") or c.get("data_type", "String"))
                c_role = (c.get("role") or "dimension").lower()
                c_sum = "sum" if (c_dt in ("int64", "double") and c_role == "measure") else "none"
                c_guid = PBIPGenerator._stable_guid(f"col-{t_name}-{c_name}")
                c_quoted = PBIPGenerator._tmdl_ident(c_name)

                tbl_lines.extend([
                    f"\tcolumn {c_quoted}",
                    f"\t\tdataType: {c_dt}",
                    f"\t\tlineageTag: {c_guid}",
                    f"\t\tsummarizeBy: {c_sum}",
                    f"\t\tsourceColumn: {c_src}",
                    ""
                ])

            # Calculated Columns & Measures on primary fact/first table
            if t_name == first_table:
                all_tbls_lower = {tbl["name"].strip("'").lower() for tbl in tables}
                calc_columns, measures = PBIPGenerator._prepare_dax_members(
                    calculations, t_name, col_names_lower, all_tbls_lower
                )
                used_member_keys = set(col_names_lower)

                for cc in calc_columns:
                    cc_name = cc["resolved_name"]
                    while cc_name.lower() in used_member_keys:
                        cc_name = f"{cc_name} Calc"
                    used_member_keys.add(cc_name.lower())
                    cc_guid = PBIPGenerator._stable_guid(f"calccol-{t_name}-{cc_name}")
                    cc_quoted = PBIPGenerator._tmdl_ident(cc_name)
                    cc_dax = cc["resolved_dax"]
                    tbl_lines.extend([
                        f"\tcolumn {cc_quoted} = {cc_dax}",
                        f"\t\tlineageTag: {cc_guid}",
                        "\t\tsummarizeBy: none",
                        ""
                    ])

                for m in measures:
                    m_name = m["resolved_name"]
                    while m_name.lower() in used_member_keys:
                        m_name = f"{m_name} Measure"
                    used_member_keys.add(m_name.lower())

                    m_dax = m["resolved_dax"]
                    m_guid = PBIPGenerator._stable_guid(f"measure-{t_name}-{m_name}")
                    m_quoted = PBIPGenerator._tmdl_ident(m_name)

                    if "\n" in m_dax:
                        tbl_lines.append(f"\tmeasure {m_quoted} = ```")
                        for dax_ln in m_dax.splitlines():
                            tbl_lines.append(f"\t\t{dax_ln}")
                        tbl_lines.append("\t\t```")
                    else:
                        tbl_lines.append(f"\tmeasure {m_quoted} = {m_dax}")

                    tbl_lines.append(f"\t\tlineageTag: {m_guid}")
                    tbl_lines.append("")

            # Partition (Power Query M)
            safe_m = PBIPGenerator._resolve_safe_partition_m(t_name, t_cols, t.get("powerquery_m") or "")

            p_name = f"{t_name.strip(chr(39))}-Partition"
            p_quoted = PBIPGenerator._tmdl_ident(p_name)
            tbl_lines.append(f"\tpartition {p_quoted} = m")
            tbl_lines.append("\t\tmode: import")
            tbl_lines.append("\t\tsource = ```")
            for m_ln in safe_m.splitlines():
                tbl_lines.append(f"\t\t\t{m_ln}")
            tbl_lines.append("\t\t\t```")
            tbl_lines.append("")

            zf.writestr(f"{tmdl_root}/tables/{t_file_stem}.tmdl", "\n".join(tbl_lines))

    @staticmethod
    def _build_visual_bindings(
        ws_item: Dict[str, Any],
        v_type: str,
        tables: List[Dict[str, Any]],
        table_cols_map: Dict[str, List[Dict[str, Any]]],
        measure_names: List[str]
    ) -> Dict[str, Any]:
        """Builds PBIR-Legacy projections and prototypeQuery for a visual from worksheet shelves or model schema."""
        if not tables:
            return {}

        primary_tbl = tables[0]["name"]
        dim_candidates: List[Tuple[str, str]] = []
        num_candidates: List[Tuple[str, str]] = []

        for t in tables:
            t_name = t["name"]
            for c in table_cols_map.get(t_name, []):
                c_res = c["resolved_name"]
                c_dt = PBIPGenerator._bim_datatype(c.get("target_data_type") or c.get("data_type", "String"))
                c_role = (c.get("role") or "dimension").lower()
                if c_dt in ("int64", "double") and c_role == "measure":
                    num_candidates.append((t_name, c_res))
                else:
                    dim_candidates.append((t_name, c_res))

        # Extract field hints from Tableau rows / cols / encodings / shelves_json
        raw_tokens = []
        for key in ("shelves_json", "rows", "cols", "rows_json", "cols_json", "encodings", "encodings_json"):
            val = ws_item.get(key)
            if isinstance(val, str) and val.strip():
                try:
                    decoded = json.loads(val)
                    raw_tokens.append(str(decoded))
                except Exception:
                    raw_tokens.append(val)
            elif val:
                raw_tokens.append(str(val))
        shelf_blob = " ".join(raw_tokens).lower()

        # Prefer longer/exact bracketed matches (e.g. 'Customer Name' over short names)
        chosen_dim = next(
            ((t, d) for (t, d) in sorted(dim_candidates, key=lambda x: len(x[1]), reverse=True) if d.lower() in shelf_blob),
            None
        )
        if not chosen_dim and dim_candidates:
            chosen_dim = dim_candidates[0]

        chosen_measure = next((m for m in measure_names if m.lower() in shelf_blob), None)
        chosen_num_col = None
        if not chosen_measure:
            if measure_names:
                chosen_measure = measure_names[0]
            else:
                chosen_num_col = next(((t, n) for (t, n) in num_candidates if n.lower() in shelf_blob), None)
                if not chosen_num_col and num_candidates:
                    chosen_num_col = num_candidates[0]

        if not chosen_dim and not chosen_measure and not chosen_num_col:
            return {}

        # Map entities to short aliases for prototypeQuery From clause
        from_list = []
        alias_map: Dict[str, str] = {}

        def _get_alias(tbl: str) -> str:
            if tbl not in alias_map:
                alias = f"t{len(alias_map)}"
                alias_map[tbl] = alias
                from_list.append({"Name": alias, "Entity": tbl, "Type": 0})
            return alias_map[tbl]

        select_list = []
        projections: Dict[str, List[Dict[str, Any]]] = {}

        if chosen_dim and v_type != "card":
            d_tbl, d_col = chosen_dim
            d_ref = f"{d_tbl}.{d_col}"
            d_alias = _get_alias(d_tbl)
            select_list.append({
                "Column": {"Expression": {"SourceRef": {"Source": d_alias}}, "Property": d_col},
                "Name": d_ref
            })
            proj_bucket = "Values" if v_type == "tableEx" else "Category"
            projections.setdefault(proj_bucket, []).append({"queryRef": d_ref, "active": True})

        if chosen_measure:
            m_alias = _get_alias(primary_tbl)
            m_ref = f"{primary_tbl}.{chosen_measure}"
            select_list.append({
                "Measure": {"Expression": {"SourceRef": {"Source": m_alias}}, "Property": chosen_measure},
                "Name": m_ref
            })
            proj_bucket = "Values" if v_type in ("tableEx", "card") else "Y"
            projections.setdefault(proj_bucket, []).append({"queryRef": m_ref})
        elif chosen_num_col:
            n_tbl, n_col = chosen_num_col
            n_alias = _get_alias(n_tbl)
            n_ref = f"Sum({n_tbl}.{n_col})"
            select_list.append({
                "Aggregation": {
                    "Expression": {"Column": {"Expression": {"SourceRef": {"Source": n_alias}}, "Property": n_col}},
                    "Function": 0
                },
                "Name": n_ref
            })
            proj_bucket = "Values" if v_type in ("tableEx", "card") else "Y"
            projections.setdefault(proj_bucket, []).append({"queryRef": n_ref})

        if not select_list:
            return {}

        return {
            "projections": projections,
            "prototypeQuery": {
                "Version": 2,
                "From": from_list,
                "Select": select_list
            }
        }

    @staticmethod
    def _build_report_json(
        dashboards: List[Dict[str, Any]],
        worksheets: List[Dict[str, Any]],
        tables: List[Dict[str, Any]] = None,
        table_cols_map: Dict[str, List[Dict[str, Any]]] = None,
        calculations: List[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Constructs report.json containing pages mirroring Tableau dashboards/worksheets."""
        sections = []
        ws_lookup = {w.get("name", ""): w for w in worksheets if w.get("name")}
        pages = dashboards if dashboards else worksheets

        # Compute valid measure names (excluding Calculated Columns) so prototypeQuery uses Measure vs Column accurately
        measure_names: List[str] = []
        if tables and calculations:
            first_tbl = tables[0]["name"]
            phys_lower = {c["resolved_name"].strip("'").lower() for c in (table_cols_map or {}).get(first_tbl, [])}
            _, measures = PBIPGenerator._prepare_dax_members(calculations, first_tbl, phys_lower)
            measure_names = [m["resolved_name"] for m in measures]

        # Deduplicate pages by name
        seen_pages = set()
        unique_pages = []
        for item in pages:
            p_name = item.get("name", "Page")
            if p_name not in seen_pages:
                seen_pages.add(p_name)
                unique_pages.append(item)

        if not unique_pages:
            unique_pages = [{"name": "Overview", "recommended_pbi_visual": "clusteredBarChart"}]

        for idx, item in enumerate(unique_pages):
            p_name = item.get("name", f"Page {idx+1}")
            # If this page is a dashboard with child worksheets, tile its sheets in a clean grid
            raw_ws_list = item.get("worksheets")
            if raw_ws_list is None:
                ws_str = item.get("worksheets_included") or item.get("worksheets_json")
                if ws_str:
                    try:
                        raw_ws_list = json.loads(ws_str)
                    except Exception:
                        raw_ws_list = []
            sheet_names = [s for s in (raw_ws_list or []) if s in ws_lookup] if dashboards else []
            if not sheet_names and dashboards and worksheets and idx == 0:
                sheet_items = list(worksheets[:8])
            elif not sheet_names:
                sheet_items = [item]
            else:
                sheet_items = [ws_lookup[s] for s in sheet_names[:8]]

            n_cards = len(sheet_items)
            cols_grid = 1 if n_cards == 1 else (2 if n_cards <= 4 else 3)
            rows_grid = max(1, (n_cards + cols_grid - 1) // cols_grid)
            margin = 24.0
            usable_w = 1280.0 - margin * (cols_grid + 1)
            usable_h = 720.0 - margin * (rows_grid + 1)
            card_w = round(usable_w / cols_grid, 1)
            card_h = round(usable_h / rows_grid, 1)

            containers = []
            for v_idx, ws_item in enumerate(sheet_items):
                r_pos = v_idx // cols_grid
                c_pos = v_idx % cols_grid
                x = round(margin + c_pos * (card_w + margin), 1)
                y = round(margin + r_pos * (card_h + margin), 1)
                v_title = ws_item.get("name", f"Visual {v_idx+1}")
                v_type = ws_item.get("recommended_pbi_visual", "clusteredBarChart")
                bindings = PBIPGenerator._build_visual_bindings(
                    ws_item, v_type, tables or [], table_cols_map or {}, measure_names
                )
                single_visual = {
                    "visualType": v_type,
                    "drillFilterOtherVisuals": True,
                    **bindings,
                    "vcObjects": {
                        "title": [{
                            "properties": {
                                "show": {"expr": {"Literal": {"Value": "true"}}},
                                "text": {"expr": {"Literal": {"Value": f"'{v_title}'"}}}
                            }
                        }]
                    }
                }
                containers.append({
                    "x": x,
                    "y": y,
                    "z": float(v_idx),
                    "width": card_w,
                    "height": card_h,
                    "config": json.dumps({
                        "name": f"Visual_{idx+1}_{v_idx+1}",
                        "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": float(v_idx), "width": card_w, "height": card_h}}],
                        "singleVisual": single_visual
                    })
                })

            sections.append({
                "name": f"ReportSection{idx+1}",
                "displayName": p_name,
                "filters": "[]",
                "ordinal": idx,
                "width": 1280.0,
                "height": 720.0,
                "visualContainers": containers
            })

        return {
            "config": json.dumps({"version": "5.50", "themeCollection": {"baseTheme": {"name": "CY24SU08"}}}),
            "layoutOptimization": 0,
            "sections": sections
        }

    @staticmethod
    def _bim_datatype(dt: str) -> str:
        d = (dt or "string").lower()
        if d in ["int64", "integer", "int"]:
            return "int64"
        elif d in ["double", "real", "float", "decimal"]:
            return "double"
        elif d in ["date", "datetime"]:
            return "dateTime"
        elif d in ["boolean", "bool"]:
            return "boolean"
        return "string"
