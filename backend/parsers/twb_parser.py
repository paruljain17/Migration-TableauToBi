"""
BI Migration Intelligence Accelerator - Tableau TWB XML Parser
Deconstructs Tableau Workbook XML into structured metadata models.
"""
import xml.etree.ElementTree as ET
import re
from typing import Dict, List, Any, Optional
from pathlib import Path

class TableauWorkbookParser:
    def __init__(self, xml_content: Optional[str] = None, file_path: Optional[str] = None):
        self.xml_content = xml_content
        self.file_path = file_path
        self.root: Optional[ET.Element] = None
        self._load_xml()

    def _load_xml(self):
        if self.file_path:
            tree = ET.parse(self.file_path)
            self.root = tree.getroot()
        elif self.xml_content:
            self.root = ET.fromstring(self.xml_content)
        else:
            raise ValueError("Either xml_content or file_path must be provided.")

    def parse_all(self) -> Dict[str, Any]:
        """Runs complete extraction pipeline."""
        datasources = self.parse_datasources()
        worksheets = self.parse_worksheets()
        dashboards = self.parse_dashboards()
        calculations = self.parse_calculations()
        parameters = self.parse_parameters()
        relationships = self.parse_relationships()

        # Extract all tables and columns from datasources
        tables = []
        columns = []
        for ds in datasources:
            for t in ds.get("tables", []):
                tables.append(t)
                for c in t.get("columns", []):
                    columns.append(c)

        dependencies = self.analyze_dependencies(calculations, columns, worksheets, dashboards)
        unsupported_features = self.detect_unsupported_features(calculations, worksheets, parameters)

        return {
            "datasources": datasources,
            "tables": tables,
            "columns": columns,
            "calculations": calculations,
            "parameters": parameters,
            "worksheets": worksheets,
            "dashboards": dashboards,
            "relationships": relationships,
            "dependencies": dependencies,
            "unsupported_features": unsupported_features,
            "summary": {
                "total_datasources": len(datasources),
                "total_tables": len(tables),
                "total_columns": len(columns),
                "total_calculations": len(calculations),
                "total_parameters": len(parameters),
                "total_worksheets": len(worksheets),
                "total_dashboards": len(dashboards),
                "total_relationships": len(relationships),
                "total_unsupported": len(unsupported_features)
            }
        }

    def parse_datasources(self) -> List[Dict[str, Any]]:
        datasources = []
        if self.root is None:
            return datasources

        # Prefer top-level <datasources><datasource> to avoid duplicate worksheet view stubs
        ds_elements = self.root.findall("./datasources/datasource")
        if not ds_elements:
            ds_elements = self.root.findall(".//datasource")

        for ds_elem in ds_elements:
            name = ds_elem.get("name", "Unknown DataSource")
            caption = ds_elem.get("caption", name)
            if name == "Parameters":
                continue  # Handled separately

            ds_info = {
                "name": caption or name,
                "technical_name": name,
                "connection_type": "Relational",
                "tables": []
            }

            conn_elem = ds_elem.find("./connection") or ds_elem.find(".//connection")
            if conn_elem is not None:
                c_class = conn_elem.get("class", "Generic Connection")
                target_conn = conn_elem
                if c_class == "federated":
                    named_conn = (
                        conn_elem.find("./named-connections/named-connection/connection")
                        or ds_elem.find(".//named-connection/connection")
                    )
                    if named_conn is not None:
                        target_conn = named_conn
                        c_class = named_conn.get("class", c_class)

                ds_info["connection_type"] = c_class
                ds_info["server"] = target_conn.get("server", "")
                ds_info["dbname"] = target_conn.get("dbname", "")
                ds_info["filename"] = target_conn.get("filename", "")
                ds_info["directory"] = target_conn.get("directory", "")

            # Parse physical Relations (Tables) from primary connection first (avoiding <extract> duplicate cache tables)
            rel_elems = ds_elem.findall("./connection//relation")
            if not rel_elems:
                rel_elems = ds_elem.findall(".//relation")

            table_map = {}
            for rel in rel_elems:
                if rel.get("type") == "join":
                    continue
                table_name = rel.get("table", rel.get("name", "Table"))
                clean_name = re.sub(r"[\[\]]", "", table_name).split(".")[-1].strip("'").strip()
                if not clean_name or clean_name.lower() == "extract" and len(table_map) > 0:
                    continue
                if clean_name.lower() not in {k.lower() for k in table_map}:
                    table_map[clean_name] = {
                        "name": clean_name,
                        "caption": (rel.get("name") or clean_name).strip("'"),
                        "type": rel.get("type", "table"),
                        "columns": []
                    }

            if not table_map:
                fallback_name = (caption or "MainTable").strip("'")
                table_map[fallback_name] = {
                    "name": fallback_name,
                    "caption": fallback_name,
                    "type": "table",
                    "columns": []
                }

            # Parse optional <cols><map key='[Col]' value='[Table].[Col]'/></cols>
            col_table_map = {}
            for map_elem in ds_elem.findall(".//cols/map"):
                k = (map_elem.get("key") or "").strip("[]")
                v = map_elem.get("value") or ""
                if "." in v:
                    tbl_part = v.split(".")[0].strip("[]'")
                    if k and tbl_part:
                        col_table_map[k] = tbl_part

            # Collect column definitions (merge physical metadata-records + direct ./column overrides, deduped case-insensitively per table)
            merged_cols: Dict[str, Dict[str, Any]] = {}

            # 1) Metadata records (physical source columns in real TWB/TWBX)
            for mrec in ds_elem.findall(".//metadata-record"):
                if mrec.get("class") != "column":
                    continue
                local_name = (mrec.findtext("local-name") or mrec.findtext("remote-name") or "").strip("[]")
                if not local_name or "__tableau_internal_object_id__" in local_name:
                    continue
                local_type = mrec.findtext("local-type") or "string"
                parent_name = (mrec.findtext("parent-name") or col_table_map.get(local_name, "")).strip("[]'")
                c_key = f"{parent_name.lower()}::{local_name.lower()}" if parent_name else local_name.lower()
                if c_key not in merged_cols:
                    merged_cols[c_key] = {
                        "name": local_name,
                        "caption": local_name,
                        "data_type": self._normalize_datatype(local_type),
                        "role": "measure" if local_type in ("integer", "real") and not any(k in local_name.lower() for k in ["id", "no", "number", "year", "age"]) else "dimension",
                        "parent_table": parent_name
                    }

            # 2) Direct ./column definitions (captions, roles, explicit types)
            direct_cols = ds_elem.findall("./column")
            if not direct_cols:
                direct_cols = ds_elem.findall(".//column")

            for col in direct_cols:
                col_name = col.get("name", "")
                if "__tableau_internal_object_id__" in col_name:
                    continue
                calc_elem = col.find("./calculation") or col.find(".//calculation")
                if calc_elem is not None:
                    continue  # Calculations handled separately

                clean_col_name = col_name.strip("[]")
                if not clean_col_name:
                    continue
                col_caption = col.get("caption", clean_col_name)
                datatype = col.get("datatype", "string")
                role = col.get("role", "dimension")
                p_hint = col_table_map.get(clean_col_name, "")
                c_key = f"{p_hint.lower()}::{clean_col_name.lower()}" if p_hint else clean_col_name.lower()

                matched_keys = [k for k, v in merged_cols.items() if v["name"].lower() == clean_col_name.lower()]
                if c_key in merged_cols or matched_keys:
                    update_keys = [c_key] if c_key in merged_cols else matched_keys
                    for uk in update_keys:
                        merged_cols[uk]["caption"] = col_caption
                        if col.get("datatype"):
                            merged_cols[uk]["data_type"] = self._normalize_datatype(datatype)
                        if col.get("role"):
                            merged_cols[uk]["role"] = role
                else:
                    merged_cols[c_key] = {
                        "name": clean_col_name,
                        "caption": col_caption,
                        "data_type": self._normalize_datatype(datatype),
                        "role": role,
                        "parent_table": p_hint
                    }

            # Assign columns to tables (match both 'Table' and 'Table$' Excel sheet convention)
            table_lookup_lower: Dict[str, Dict[str, Any]] = {}
            for k, v in table_map.items():
                table_lookup_lower[k.lower()] = v
                table_lookup_lower[k.lower().rstrip("$")] = v
                cap_k = (v.get("caption") or "").lower()
                if cap_k:
                    table_lookup_lower[cap_k] = v
            default_tbl = list(table_map.values())[0]
            for c_obj in merged_cols.values():
                p_tbl = (c_obj.get("parent_table") or "").lower()
                target_table = table_lookup_lower.get(p_tbl) or table_lookup_lower.get(p_tbl.rstrip("$")) or default_tbl
                target_table["columns"].append({
                    "name": c_obj["name"],
                    "caption": c_obj["caption"],
                    "data_type": c_obj["data_type"],
                    "role": c_obj["role"],
                    "table_name": target_table["name"]
                })

            ds_info["tables"] = list(table_map.values())
            datasources.append(ds_info)

        return datasources

    def parse_calculations(self) -> List[Dict[str, Any]]:
        calculations = []
        if self.root is None:
            return calculations

        # Read calculations only from top-level datasources (excluding Parameters)
        ds_elements = self.root.findall("./datasources/datasource")
        col_elements = []
        if ds_elements:
            for ds_elem in ds_elements:
                if ds_elem.get("name") == "Parameters":
                    continue
                col_elements.extend(ds_elem.findall("./column"))
        else:
            col_elements = self.root.findall(".//column")

        # First pass: build internal calculation ID -> friendly caption map
        calc_id_to_caption = {}
        for col in col_elements:
            if col.find("./calculation") is not None or col.find(".//calculation") is not None:
                c_id = (col.get("name") or "").strip("[]")
                c_cap = col.get("caption") or c_id
                if c_id and c_cap:
                    calc_id_to_caption[c_id] = c_cap

        seen_calcs = set()
        for col in col_elements:
            calc_elem = col.find("./calculation") or col.find(".//calculation")
            if calc_elem is not None:
                formula = calc_elem.get("formula", "")
                if not formula:
                    continue

                # Replace internal Tableau IDs like [Calculation_236720...] with readable [Caption]
                resolved_formula = re.sub(
                    r"\[([^\]]+)\]",
                    lambda m: f"[{calc_id_to_caption[m.group(1)]}]" if m.group(1) in calc_id_to_caption else m.group(0),
                    formula
                )

                caption = col.get("caption", col.get("name", "Calculation").strip("[]"))
                calc_id = col.get("name", caption)

                if (caption.lower(), resolved_formula) in seen_calcs:
                    continue
                seen_calcs.add((caption.lower(), resolved_formula))

                calc_type = self._classify_calculation(resolved_formula)
                datatype = col.get("datatype", "real")
                role = col.get("role", "measure")

                calculations.append({
                    "id": calc_id,
                    "caption": caption,
                    "formula": resolved_formula,
                    "calc_type": calc_type,
                    "datatype": self._normalize_datatype(datatype),
                    "role": role
                })

        return calculations

    def parse_parameters(self) -> List[Dict[str, Any]]:
        parameters = []
        if self.root is None:
            return parameters

        param_ds = self.root.find(".//datasource[@name='Parameters']")
        if param_ds is not None:
            for col in param_ds.findall(".//column"):
                caption = col.get("caption", col.get("name", "").strip("[]"))
                datatype = col.get("datatype", "string")
                current_val = col.get("value", "")
                parameters.append({
                    "name": caption,
                    "datatype": self._normalize_datatype(datatype),
                    "current_value": current_val
                })
        return parameters

    def parse_worksheets(self) -> List[Dict[str, Any]]:
        worksheets = []
        if self.root is None:
            return worksheets

        for ws in self.root.findall(".//worksheet"):
            name = ws.get("name", "Sheet")
            mark_elem = ws.find(".//pane/mark")
            mark_class = mark_elem.get("class", "bar") if mark_elem is not None else "bar"

            rows = [c.text for c in ws.findall(".//rows") if c.text]
            cols = [c.text for c in ws.findall(".//cols") if c.text]

            # Collect encodings (color, size, text)
            encodings = []
            for enc in ws.findall(".//encoding"):
                enc_attr = enc.get("attr", "")
                enc_field = enc.get("field", "")
                if enc_field:
                    encodings.append({"attribute": enc_attr, "field": enc_field.strip("[]")})

            # Filters
            filters = []
            for flt in ws.findall(".//filter"):
                f_col = flt.get("column", "")
                if f_col:
                    filters.append({"column": f_col.strip("[]")})

            pbi_visual = self._map_visual_type(mark_class)

            worksheets.append({
                "name": name,
                "visual_type": mark_class,
                "recommended_pbi_visual": pbi_visual,
                "rows": rows,
                "cols": cols,
                "encodings": encodings,
                "filters": filters
            })

        return worksheets

    def parse_dashboards(self) -> List[Dict[str, Any]]:
        dashboards = []
        if self.root is None:
            return dashboards

        for db in self.root.findall(".//dashboard"):
            name = db.get("name", "Dashboard")
            zones = []
            sheets = []

            for zone in db.findall(".//zone"):
                z_name = zone.get("name", "")
                if z_name:
                    sheets.append(z_name)
                    zones.append({
                        "name": z_name,
                        "w": zone.get("w", "100"),
                        "h": zone.get("h", "100"),
                        "x": zone.get("x", "0"),
                        "y": zone.get("y", "0")
                    })

            dashboards.append({
                "name": name,
                "zones": zones,
                "worksheets": list(set(sheets))
            })

        return dashboards

    def _classify_calculation(self, formula: str) -> str:
        f_upper = formula.upper()
        if re.search(r"\{\s*(FIXED|INCLUDE|EXCLUDE)", f_upper):
            return "LOD"
        elif any(fn in f_upper for fn in ["RUNNING_SUM", "RUNNING_AVG", "WINDOW_SUM", "WINDOW_AVG", "LOOKUP", "INDEX()", "RANK("]):
            return "Table Calculation"
        elif any(fn in f_upper for fn in ["IF ", "IIF(", "CASE ", "WHEN "]):
            return "Conditional"
        elif any(fn in f_upper for fn in ["DATEDIFF", "DATEADD", "DATETRUNC", "YEAR(", "MONTH(", "TODAY()"]):
            return "Date"
        elif any(fn in f_upper for fn in ["LEFT(", "RIGHT(", "MID(", "REPLACE(", "TRIM(", "UPPER(", "LOWER("]):
            return "String"
        elif any(fn in f_upper for fn in ["SUM(", "AVG(", "COUNT(", "COUNTD(", "MIN(", "MAX(", "STDEV("]):
            return "Aggregate"
        return "Basic"

    def _normalize_datatype(self, datatype: str) -> str:
        dt = (datatype or "string").lower()
        if dt in ["integer", "int"]:
            return "Int64"
        elif dt in ["real", "float", "double"]:
            return "Double"
        elif dt in ["date"]:
            return "Date"
        elif dt in ["datetime"]:
            return "DateTime"
        elif dt in ["boolean", "bool"]:
            return "Boolean"
        return "String"

    def _map_visual_type(self, mark: str) -> str:
        mark_map = {
            "bar": "clusteredBarChart",
            "line": "lineChart",
            "area": "areaChart",
            "text": "tableEx",
            "circle": "scatterChart",
            "shape": "scatterChart",
            "square": "matrix",
            "pie": "pieChart",
            "map": "map",
            "polygon": "shapeMap"
        }
        return mark_map.get(mark.lower(), "clusteredColumnChart")

    def parse_relationships(self) -> List[Dict[str, Any]]:
        """Extracts explicit Tableau join clauses & object model relationships from XML."""
        relationships = []
        if self.root is None:
            return relationships

        # 1. Join clauses: <relation type='join' join='left'><clause type='join'>...
        for rel in self.root.findall(".//relation[@type='join']"):
            join_type = rel.get("join", "inner")
            clause = rel.find("./clause")
            if clause is not None:
                exprs = [e.get("op", "") for e in clause.findall(".//expression") if e.get("op")]
                # Look for [Table].[Col] patterns
                refs = [op for op in exprs if "." in op]
                if len(refs) >= 2:
                    left_parts = refs[0].split(".", 1)
                    right_parts = refs[1].split(".", 1)
                    relationships.append({
                        "from_table": left_parts[0].strip("[]"),
                        "from_column": left_parts[1].strip("[]"),
                        "to_table": right_parts[0].strip("[]"),
                        "to_column": right_parts[1].strip("[]"),
                        "join_type": join_type,
                        "cardinality": "OneToMany"
                    })

        # 2. Modern Tableau Logical Model <relationships><relationship>
        for rel_elem in self.root.findall(".//relationships/relationship"):
            first_ep = rel_elem.find("./first-end-point")
            second_ep = rel_elem.find("./second-end-point")
            expr = rel_elem.find("./expression")
            if first_ep is not None and second_ep is not None:
                t1 = first_ep.get("object-id", "Table1")
                t2 = second_ep.get("object-id", "Table2")
                col_ops = [e.get("op", "").strip("[]") for e in expr.findall(".//expression")] if expr is not None else []
                relationships.append({
                    "from_table": t1,
                    "from_column": col_ops[0] if len(col_ops) > 0 else "ID",
                    "to_table": t2,
                    "to_column": col_ops[1] if len(col_ops) > 1 else "ID",
                    "join_type": "logical_relationship",
                    "cardinality": "OneToMany"
                })

        return relationships

    @staticmethod
    def analyze_dependencies(
        calculations: List[Dict[str, Any]],
        columns: List[Dict[str, Any]],
        worksheets: List[Dict[str, Any]],
        dashboards: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Builds field -> calculation -> worksheet -> dashboard dependency edges."""
        dependencies = []
        col_names = {c.get("name", ""): c.get("caption", c.get("name", "")) for c in columns}
        calc_by_id = {}
        for calc in calculations:
            c_id = calc.get("id", "").strip("[]")
            c_cap = calc.get("caption", c_id)
            if c_id:
                calc_by_id[c_id] = c_cap
            calc_by_id[c_cap] = c_cap

        # Calculation -> Field / Nested Calculation dependencies
        for calc in calculations:
            formula = calc.get("formula", "")
            refs = re.findall(r"\[([^\]]+)\]", formula)
            unique_refs = list(dict.fromkeys(refs))
            for ref in unique_refs:
                ref_clean = ref.strip("[]")
                if ref_clean in calc_by_id and calc_by_id[ref_clean] != calc.get("caption"):
                    dependencies.append({
                        "source": calc_by_id[ref_clean],
                        "source_type": "Calculation",
                        "target": calc.get("caption"),
                        "target_type": "Calculation",
                        "relationship": "Referenced in formula"
                    })
                elif ref_clean in col_names:
                    dependencies.append({
                        "source": col_names[ref_clean],
                        "source_type": "Column",
                        "target": calc.get("caption"),
                        "target_type": "Calculation",
                        "relationship": "Input field"
                    })

        # Worksheet -> Column / Calculation dependencies
        for ws in worksheets:
            ws_name = ws.get("name", "Worksheet")
            shelves = ws.get("shelves") or {"rows": ws.get("rows", []), "cols": ws.get("cols", []), "encodings": ws.get("encodings", [])}
            all_tokens = []
            for r in shelves.get("rows", []):
                all_tokens.extend(re.findall(r"\[([^\]]+)\]", str(r)))
            for c in shelves.get("cols", []):
                all_tokens.extend(re.findall(r"\[([^\]]+)\]", str(c)))
            for enc in shelves.get("encodings", []):
                if enc.get("field"):
                    all_tokens.append(enc["field"].strip("[]"))
            for flt in ws.get("filters", []):
                if flt.get("column"):
                    all_tokens.append(flt["column"].strip("[]"))

            for tok in list(dict.fromkeys(all_tokens)):
                if tok in calc_by_id:
                    dependencies.append({
                        "source": calc_by_id[tok],
                        "source_type": "Calculation",
                        "target": ws_name,
                        "target_type": "Worksheet",
                        "relationship": "Displayed on visual"
                    })
                elif tok in col_names:
                    dependencies.append({
                        "source": col_names[tok],
                        "source_type": "Column",
                        "target": ws_name,
                        "target_type": "Worksheet",
                        "relationship": "Used on shelf/filter"
                    })

        # Dashboard -> Worksheet dependencies
        for db in dashboards:
            db_name = db.get("name", "Dashboard")
            for ws_ref in db.get("worksheets", []):
                dependencies.append({
                    "source": ws_ref,
                    "source_type": "Worksheet",
                    "target": db_name,
                    "target_type": "Dashboard",
                    "relationship": "Embedded in dashboard zone"
                })

        return dependencies

    @staticmethod
    def detect_unsupported_features(
        calculations: List[Dict[str, Any]],
        worksheets: List[Dict[str, Any]],
        parameters: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Detects Tableau features requiring special adaptation or unsupported 1:1 in Power BI."""
        findings = []

        # 1. Calculation checks
        for calc in calculations:
            f_upper = (calc.get("formula") or "").upper()
            cap = calc.get("caption", "Calculation")
            c_type = calc.get("calc_type", "")

            if c_type == "Table Calculation" or any(fn in f_upper for fn in ["RUNNING_SUM", "RUNNING_AVG", "WINDOW_", "LOOKUP(", "INDEX(", "PREVIOUS_VALUE"]):
                findings.append({
                    "entity": cap,
                    "category": "Table Calculation",
                    "severity": "Warning",
                    "tableau_feature": "Partitioned Table Calculation",
                    "recommendation": "Verify visual sort/partition order in DAX using ALLSELECTED, WINDOW, or OFFSET patterns."
                })
            if re.search(r"\{\s*(INCLUDE|EXCLUDE)", f_upper):
                findings.append({
                    "entity": cap,
                    "category": "LOD Nuance",
                    "severity": "Info",
                    "tableau_feature": "INCLUDE / EXCLUDE Level of Detail",
                    "recommendation": "Verify visual grain against DAX CALCULATE + KEEPFILTERS / ALL filter context."
                })
            if any(fn in f_upper for fn in ["REGEXP_", "SCRIPT_", "RAWSQL", "ATTR("]):
                findings.append({
                    "entity": cap,
                    "category": "Unsupported Function",
                    "severity": "High",
                    "tableau_feature": "Tableau-only function (REGEXP / SCRIPT / RAWSQL / ATTR)",
                    "recommendation": "Rewrite using Power Query M / Python visual / SELECTEDVALUE in DAX."
                })

        # 2. Visual checks
        for ws in worksheets:
            v_type = (ws.get("visual_type") or "").lower()
            ws_name = ws.get("name", "Worksheet")
            if v_type in ["polygon", "ganttbar", "shape", "automatic", "circle"]:
                if v_type in ["polygon", "ganttbar"]:
                    findings.append({
                        "entity": ws_name,
                        "category": "Visual Parity",
                        "severity": "Warning",
                        "tableau_feature": f"Tableau '{v_type}' mark",
                        "recommendation": "Use Power BI Shape Map or certified AppSource visual for full parity."
                    })
                elif v_type == "circle":
                    findings.append({
                        "entity": ws_name,
                        "category": "Visual Parity",
                        "severity": "Info",
                        "tableau_feature": "Multi-encoding Circle / Bubble Scatter",
                        "recommendation": "Mapped to Power BI Scatter Chart; verify size & color legend behavior."
                    })

        # 3. Parameters
        if parameters:
            for p in parameters:
                findings.append({
                    "entity": p.get("name", "Parameter"),
                    "category": "Parameter",
                    "severity": "Info",
                    "tableau_feature": f"Workbook Parameter ({p.get('datatype', 'String')})",
                    "recommendation": "Create a Power BI Numeric Range / Field Parameter table and bind via SELECTEDVALUE()."
                })

        return findings
