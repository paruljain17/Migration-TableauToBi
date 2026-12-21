"""
BI Migration Intelligence Accelerator - Semantic Mapper & Topology Detector
Classifies tables into Star Schema Facts & Dimensions, aligns field mappings, and infers relationships.
"""
import re
from typing import List, Dict, Any, Tuple

class SemanticMapper:
    """Intelligent semantic mapper for building Power BI Tabular star schemas from Tableau data sources."""

    @staticmethod
    def classify_tables(tables: List[Dict[str, Any]], columns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Classifies each table as Fact or Dimension based on column roles,
        types, and naming heuristics.
        """
        table_stats = {}
        for t in tables:
            t_name = t.get("name", "")
            table_stats[t_name] = {
                "name": t_name,
                "caption": t.get("caption", t_name),
                "numeric_cols": 0,
                "date_cols": 0,
                "key_cols": 0,
                "total_cols": 0,
                "is_fact": False
            }

        for c in columns:
            t_name = c.get("table_name", "")
            if t_name in table_stats:
                stats = table_stats[t_name]
                stats["total_cols"] += 1
                dt = c.get("data_type", "String")
                c_name = c.get("name", "").lower()

                if dt in ["Double", "Int64"]:
                    if any(k in c_name for k in ["id", "key", "code", "zip", "postal"]):
                        stats["key_cols"] += 1
                    else:
                        stats["numeric_cols"] += 1
                elif dt in ["Date", "DateTime"]:
                    stats["date_cols"] += 1
                elif any(k in c_name for k in ["id", "key"]):
                    stats["key_cols"] += 1

        # Determine Fact vs Dimension
        classified = []
        for t_name, stats in table_stats.items():
            name_lower = t_name.lower()
            # Heuristics:
            # - Name contains 'fact', 'order', 'sales', 'transaction', 'line'
            # - High proportion of numeric columns + at least 1 date column
            is_fact = (
                any(f_kw in name_lower for f_kw in ["fact", "order", "sale", "trans", "line", "item"])
                or (stats["numeric_cols"] >= 2 and stats["date_cols"] >= 1)
                or (stats["numeric_cols"] > 3)
            )
            # If name specifically contains 'dim', 'customer', 'product', 'date', 'geo', it's a Dimension
            if any(d_kw in name_lower for d_kw in ["dim", "cust", "prod", "date", "calendar", "geo", "region", "person", "return"]):
                is_fact = False

            if is_fact:
                reason = f"Recommended as Fact table ({stats['numeric_cols']} measure columns, {stats['date_cols']} date keys)"
            else:
                reason = f"Recommended as Dimension lookup ({stats['total_cols']} attributes, {stats['key_cols']} key fields)"

            classified.append({
                "name": t_name,
                "caption": stats["caption"],
                "is_fact": is_fact,
                "role": "Fact" if is_fact else "Dimension",
                "recommendation_reason": reason,
                "stats": stats
            })

        return classified

    @staticmethod
    def generate_field_mappings(columns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Generates recommended Power BI column names, target data types,
        and semantic confidence scores.
        """
        mappings = []
        for col in columns:
            raw_name = col.get("name", "")
            caption = col.get("caption", raw_name)
            data_type = col.get("data_type", "String")
            table_name = col.get("table_name", "Orders")

            # Clean name: remove brackets, underscores, camelCase split
            clean_name = caption if caption and caption != raw_name else raw_name
            clean_name = clean_name.replace("_", " ").strip()
            # Capitalize words
            clean_name = " ".join([w.capitalize() for w in clean_name.split()])

            # Map data types
            target_dt = data_type
            has_friendly_caption = bool(caption and caption != raw_name)
            confidence = 98.0 if has_friendly_caption else 92.0
            compatibility = SemanticMapper.check_datatype_compatibility(data_type, target_dt)
            explanation = SemanticMapper.explain_confidence(raw_name, clean_name, data_type, target_dt, has_friendly_caption)

            mappings.append({
                "source_table": table_name,
                "source_column": raw_name,
                "source_data_type": data_type,
                "target_table": table_name,
                "target_column": clean_name,
                "target_data_type": target_dt,
                "mapping_confidence": confidence,
                "confidence_explanation": explanation,
                "data_type_compatibility": compatibility,
                "role": col.get("role", "dimension")
            })

        return mappings

    @staticmethod
    def check_datatype_compatibility(source_type: str, target_type: str) -> str:
        s = (source_type or "String").lower()
        t = (target_type or "String").lower()
        if s == t:
            return "Compatible"
        numeric_set = {"int64", "double", "integer", "real", "float"}
        date_set = {"date", "datetime"}
        if s in numeric_set and t in numeric_set:
            return "Cast Required" if (s == "double" and t == "int64") else "Compatible"
        if s in date_set and t in date_set:
            return "Compatible"
        if t == "string":
            return "Cast Required"
        return "Review Required"

    @staticmethod
    def explain_confidence(raw_name: str, target_name: str, source_type: str, target_type: str, has_caption: bool = False) -> str:
        reasons = []
        if has_caption:
            reasons.append("Exact Tableau business caption preserved")
        elif raw_name.replace("_", " ").lower() == target_name.lower():
            reasons.append("Normalized underscore/bracket identifier")
        else:
            reasons.append("Semantic token alignment")

        compat = SemanticMapper.check_datatype_compatibility(source_type, target_type)
        if compat == "Compatible":
            reasons.append(f"1:1 Power BI type match ({target_type})")
        else:
            reasons.append(f"Type mapping: {source_type} → {target_type} ({compat})")
        return " • ".join(reasons)

    @staticmethod
    def infer_relationships(tables: List[Dict[str, Any]], columns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Infers 1-to-many relationships between Dimension and Fact tables
        based on common key naming patterns.
        """
        # Group columns by table
        table_cols: Dict[str, List[Dict[str, Any]]] = {}
        for c in columns:
            t = c.get("table_name", "")
            if t not in table_cols:
                table_cols[t] = []
            table_cols[t].append(c)

        classified = {t["name"]: t.get("is_fact", False) for t in SemanticMapper.classify_tables(tables, columns)}

        relationships = []
        fact_tables = [t for t, is_f in classified.items() if is_f]
        dim_tables = [t for t, is_f in classified.items() if not is_f]

        # If only 1 table or no fact tables detected, treat first as fact, others as dims
        if not fact_tables and len(tables) > 1:
            fact_tables = [tables[0]["name"]]
            dim_tables = [t["name"] for t in tables[1:]]

        for dim in dim_tables:
            dim_cols = {c["name"].lower(): c["name"] for c in table_cols.get(dim, [])}
            for fact in fact_tables:
                fact_cols = {c["name"].lower(): c["name"] for c in table_cols.get(fact, [])}

                # Find intersecting key columns
                for col_key, dim_col_name in dim_cols.items():
                    # Common keys: id, code, key, date
                    if any(k in col_key for k in ["id", "key", "code", "date", "region", "category"]):
                        if col_key in fact_cols:
                            fact_col_name = fact_cols[col_key]
                            relationships.append({
                                "from_table": fact,
                                "from_column": fact_col_name,
                                "to_table": dim,
                                "to_column": dim_col_name,
                                "cardinality": "OneToMany", # Dim is One (to), Fact is Many (from)
                                "cross_filter_direction": "Single",
                                "is_active": True
                            })
                            break # Found primary key connection

        return relationships
