"""
BI Migration Intelligence Accelerator - Source & Target Result Comparison Engine
Evaluates source Tableau formulas vs converted Power BI DAX expressions against
deterministic schema-derived test vectors to detect behavioral or numeric differences.
"""
import re
import math
from typing import List, Dict, Any, Optional


class ResultComparisonEngine:
    """Compares Source (Tableau) and Target (DAX) evaluation semantics & test outputs."""

    @staticmethod
    def build_test_dataset(columns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Builds a 4-row deterministic test dataset from actual project schema columns."""
        # Standard deterministic test row values by data type
        rows = [{}, {}, {}, {}]
        for idx_c, col in enumerate(columns):
            col_name = col.get("name", f"Col{idx_c}")
            dt = (col.get("data_type") or "String").lower()
            name_lower = col_name.lower()

            if dt in ["double", "real", "float"]:
                if "discount" in name_lower:
                    vals = [0.10, 0.0, 0.25, 0.05]
                elif "profit" in name_lower:
                    vals = [120.50, -35.00, 410.25, 0.0]
                elif "budget" in name_lower:
                    vals = [900.0, 1100.0, 1450.0, 800.0]
                else:
                    vals = [1000.0, 1250.0, 1600.0, 750.0]
            elif dt in ["int64", "integer", "int"]:
                vals = [5, 3, 8, 2]
            elif dt in ["date", "datetime"]:
                if "ship" in name_lower:
                    vals = [15, 22, 18, 29]  # Day ordinal offset for deterministic diff
                else:
                    vals = [10, 18, 12, 25]
            elif dt in ["boolean", "bool"]:
                vals = [True, False, True, True]
            else:
                if "region" in name_lower:
                    vals = ["East", "West", "East", "Central"]
                elif "category" in name_lower:
                    vals = ["Technology", "Furniture", "Technology", "Office Supplies"]
                elif "segment" in name_lower:
                    vals = ["Consumer", "Corporate", "Consumer", "Home Office"]
                else:
                    vals = [f"{col_name}_A", f"{col_name}_B", f"{col_name}_A", f"{col_name}_C"]

            for r_i in range(4):
                rows[r_i][col_name] = vals[r_i]
                # Also index by caption if different
                cap = col.get("caption")
                if cap and cap != col_name:
                    rows[r_i][cap] = vals[r_i]

        return rows

    @staticmethod
    def compare_calculation(calc: Dict[str, Any], test_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Evaluates a Tableau formula and its converted DAX against test_rows,
        returning source_result, target_result, difference, and match_status.
        """
        caption = calc.get("caption", "Measure")
        formula = (calc.get("formula") or "").strip()
        dax = (calc.get("converted_dax") or "").strip()
        calc_type = calc.get("calc_type", "Basic")

        if not dax:
            return {
                "calculation": caption,
                "calc_type": calc_type,
                "source_result": "Evaluated",
                "target_result": "Missing DAX",
                "difference": "No DAX expression generated",
                "match_status": "Difference Detected",
                "details": "Convert calculation in DAX Studio before running parity comparison."
            }

        # Extract DAX body after '='
        dax_body = dax.split("=", 1)[1].strip() if "=" in dax else dax

        # Balance check first
        if dax_body.count("(") != dax_body.count(")") or dax_body.count("[") != dax_body.count("]"):
            return {
                "calculation": caption,
                "calc_type": calc_type,
                "source_result": "Valid Tableau AST",
                "target_result": "Syntax Error",
                "difference": "Unbalanced brackets/parentheses",
                "match_status": "Difference Detected",
                "details": "DAX expression has unbalanced '(' or '[' delimiters."
            }

        src_val = ResultComparisonEngine._eval_tableau(formula, test_rows)
        tgt_val = ResultComparisonEngine._eval_dax(dax_body, test_rows)

        # Compare outputs
        if src_val is None or tgt_val is None:
            return {
                "calculation": caption,
                "calc_type": calc_type,
                "source_result": str(src_val) if src_val is not None else "Complex Expression",
                "target_result": str(tgt_val) if tgt_val is not None else "Complex Expression",
                "difference": "Requires dataset verification",
                "match_status": "Needs Manual Verification",
                "details": f"Formula '{calc_type}' uses context-dependent semantics; inspect DAX filter context."
            }

        if isinstance(src_val, (int, float)) and isinstance(tgt_val, (int, float)):
            diff = round(abs(float(src_val) - float(tgt_val)), 4)
            is_match = diff < 0.01
            return {
                "calculation": caption,
                "calc_type": calc_type,
                "source_result": f"{round(float(src_val), 2)}",
                "target_result": f"{round(float(tgt_val), 2)}",
                "difference": "0.00 (Exact Match)" if is_match else f"Δ {diff}",
                "match_status": "Match" if is_match else "Difference Detected",
                "details": "Verified on 4-row schema test vector." if is_match else "Numeric output variance detected between source and target expressions."
            }

        is_match = str(src_val).strip() == str(tgt_val).strip()
        return {
            "calculation": caption,
            "calc_type": calc_type,
            "source_result": str(src_val),
            "target_result": str(tgt_val),
            "difference": "None" if is_match else f"'{src_val}' vs '{tgt_val}'",
            "match_status": "Match" if is_match else "Difference Detected",
            "details": "String/categorical output parity verified." if is_match else "Categorical branch outputs differ."
        }

    @staticmethod
    def _resolve_col_vals(col_ref: str, test_rows: List[Dict[str, Any]]) -> List[Any]:
        clean = col_ref.strip("[]'\" ")
        if "." in clean:
            clean = clean.split(".")[-1].strip("[]'\" ")
        vals = []
        for r in test_rows:
            if clean in r:
                vals.append(r[clean])
            else:
                # Case-insensitive / underscore-insensitive fallback
                norm = clean.lower().replace(" ", "_")
                matched = next((v for k, v in r.items() if k.lower().replace(" ", "_") == norm), None)
                vals.append(matched if matched is not None else 100.0)
        return vals

    @staticmethod
    def _eval_tableau(formula: str, test_rows: List[Dict[str, Any]]) -> Any:
        f = formula.strip()
        f_upper = f.upper()

        # LOD handling
        lod_m = re.search(r"\{\s*(FIXED|INCLUDE|EXCLUDE)\s*([^:]*)\s*:\s*(.+)\s*\}", f, re.IGNORECASE)
        if lod_m:
            lod_type = lod_m.group(1).upper()
            dims = [d.strip("[] ") for d in lod_m.group(2).split(",") if d.strip()]
            inner = lod_m.group(3).strip()
            if lod_type == "FIXED" and not dims:
                return ResultComparisonEngine._eval_tableau(inner, test_rows)
            # Group by first dim if present (evaluate on first group slice e.g. East)
            if dims:
                dim_vals = ResultComparisonEngine._resolve_col_vals(dims[0], test_rows)
                first_group_val = dim_vals[0] if dim_vals else None
                filtered_rows = [r for i, r in enumerate(test_rows) if i < len(dim_vals) and dim_vals[i] == first_group_val]
                if filtered_rows:
                    return ResultComparisonEngine._eval_tableau(inner, filtered_rows)
            return ResultComparisonEngine._eval_tableau(inner, test_rows)

        # RUNNING_SUM(SUM([Col]))
        run_m = re.match(r"RUNNING_SUM\s*\((.+)\)$", f, re.IGNORECASE)
        if run_m:
            return ResultComparisonEngine._eval_tableau(run_m.group(1), test_rows)

        # ZN([Col])
        zn_m = re.match(r"ZN\s*\(\[([^\]]+)\]\)$", f, re.IGNORECASE)
        if zn_m:
            vals = ResultComparisonEngine._resolve_col_vals(zn_m.group(1), test_rows)
            nums = [float(v) if v is not None else 0.0 for v in vals if isinstance(v, (int, float))]
            return sum(nums) / len(nums) if nums else 0.0

        # DATEDIFF("day", [Start], [End])
        dd_m = re.match(r"DATEDIFF\s*\(\s*['\"][^'\"]+['\"]\s*,\s*\[([^\]]+)\]\s*,\s*\[([^\]]+)\]\s*\)$", f, re.IGNORECASE)
        if dd_m:
            v1 = ResultComparisonEngine._resolve_col_vals(dd_m.group(1), test_rows)
            v2 = ResultComparisonEngine._resolve_col_vals(dd_m.group(2), test_rows)
            diffs = [float(b) - float(a) for a, b in zip(v1, v2) if isinstance(a, (int, float)) and isinstance(b, (int, float))]
            return sum(diffs) / len(diffs) if diffs else 0.0

        # IF cond THEN res ... END (evaluate row 0)
        if f_upper.startswith("IF ") and "THEN" in f_upper:
            m_if = re.search(r"IF\s+\[([^\]]+)\]\s*>\s*(-?\d+(?:\.\d+)?)\s+THEN\s+['\"]([^'\"]+)['\"]", f, re.IGNORECASE)
            if m_if:
                vals = ResultComparisonEngine._resolve_col_vals(m_if.group(1), test_rows)
                thresh = float(m_if.group(2))
                return m_if.group(3) if float(vals[0]) > thresh else "Other"
            return "Conditional Branch"

        # Arithmetic on aggregates: (SUM([A]) - SUM([B])) / SUM([B]) or SUM([A]) / SUM([B])
        return ResultComparisonEngine._eval_agg_arithmetic(f, test_rows)

    @staticmethod
    def _eval_dax(dax_body: str, test_rows: List[Dict[str, Any]]) -> Any:
        b = re.sub(r"\s+", " ", dax_body).strip()
        b_upper = b.upper()

        # CALCULATE(inner, ALLEXCEPT / ALL / KEEPFILTERS / FILTER)
        if b_upper.startswith("CALCULATE("):
            # Extract first argument inside CALCULATE(...)
            inner_start = b.find("(") + 1
            depth = 0
            comma_pos = -1
            for i in range(inner_start, len(b)):
                ch = b[i]
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    if depth == 0:
                        break
                    depth -= 1
                elif ch == "," and depth == 0:
                    comma_pos = i
                    break
            inner_expr = b[inner_start:comma_pos].strip() if comma_pos > 0 else b[inner_start:-1].strip()
            filter_expr = b[comma_pos + 1:-1].strip() if comma_pos > 0 else ""

            # If ALLEXCEPT('Table', 'Table'[Dim]) -> group by first Dim value like FIXED
            ae_m = re.search(r"ALLEXCEPT\s*\([^,]+,\s*['\"][^'\"]+['\"]\[([^\]]+)\]", filter_expr, re.IGNORECASE)
            if ae_m:
                dim_col = ae_m.group(1)
                dim_vals = ResultComparisonEngine._resolve_col_vals(dim_col, test_rows)
                first_group_val = dim_vals[0] if dim_vals else None
                filtered_rows = [r for i, r in enumerate(test_rows) if i < len(dim_vals) and dim_vals[i] == first_group_val]
                if filtered_rows:
                    return ResultComparisonEngine._eval_dax(inner_expr, filtered_rows)

            # If KEEPFILTERS('Table'[Dim]) -> group by first Dim value like INCLUDE
            kf_m = re.search(r"KEEPFILTERS\s*\((?:['\"][^'\"]+['\"])?\[([^\]]+)\]", filter_expr, re.IGNORECASE)
            if kf_m:
                dim_col = kf_m.group(1)
                dim_vals = ResultComparisonEngine._resolve_col_vals(dim_col, test_rows)
                first_group_val = dim_vals[0] if dim_vals else None
                filtered_rows = [r for i, r in enumerate(test_rows) if i < len(dim_vals) and dim_vals[i] == first_group_val]
                if filtered_rows:
                    return ResultComparisonEngine._eval_dax(inner_expr, filtered_rows)

            # If ALL('Table'[Dim]) -> exclude Dim filter, evaluate across all rows
            return ResultComparisonEngine._eval_dax(inner_expr, test_rows)

        # AVERAGEX(VALUES(...), CALCULATE(AVERAGE(...)))
        ax_m = re.search(r"AVERAGEX\s*\(\s*VALUES\([^)]*\[([^\]]+)\]\)\s*,\s*(.+)\)$", b, re.IGNORECASE)
        if ax_m:
            dim_col = ax_m.group(1)
            dim_vals = ResultComparisonEngine._resolve_col_vals(dim_col, test_rows)
            first_group_val = dim_vals[0] if dim_vals else None
            filtered_rows = [r for i, r in enumerate(test_rows) if i < len(dim_vals) and dim_vals[i] == first_group_val]
            return ResultComparisonEngine._eval_dax(ax_m.group(2), filtered_rows or test_rows)

        # COALESCE('Table'[Col], 0)
        co_m = re.match(r"COALESCE\s*\((?:['\"][^'\"]+['\"])?\[([^\]]+)\]\s*,\s*0\s*\)$", b, re.IGNORECASE)
        if co_m:
            vals = ResultComparisonEngine._resolve_col_vals(co_m.group(1), test_rows)
            nums = [float(v) if v is not None else 0.0 for v in vals if isinstance(v, (int, float))]
            return sum(nums) / len(nums) if nums else 0.0

        # DATEDIFF('Table'[Start], 'Table'[End], UNIT)
        dd_m = re.match(r"DATEDIFF\s*\((?:['\"][^'\"]+['\"])?\[([^\]]+)\]\s*,\s*(?:['\"][^'\"]+['\"])?\[([^\]]+)\]\s*,\s*\w+\s*\)$", b, re.IGNORECASE)
        if dd_m:
            v1 = ResultComparisonEngine._resolve_col_vals(dd_m.group(1), test_rows)
            v2 = ResultComparisonEngine._resolve_col_vals(dd_m.group(2), test_rows)
            diffs = [float(b_v) - float(a_v) for a_v, b_v in zip(v1, v2) if isinstance(a_v, (int, float)) and isinstance(b_v, (int, float))]
            return sum(diffs) / len(diffs) if diffs else 0.0

        # IF('Table'[Col] > 0, "Profitable", ...)
        if b_upper.startswith("IF("):
            m_if = re.search(r"IF\s*\(\s*(?:['\"][^'\"]+['\"])?\[([^\]]+)\]\s*>\s*(-?\d+(?:\.\d+)?)\s*,\s*['\"]([^'\"]+)['\"]", b, re.IGNORECASE)
            if m_if:
                vals = ResultComparisonEngine._resolve_col_vals(m_if.group(1), test_rows)
                thresh = float(m_if.group(2))
                return m_if.group(3) if float(vals[0]) > thresh else "Other"
            return "Conditional Branch"

        # Normalize 'Table'[Col] -> [Col] and DIVIDE(a, b) -> (a)/(b)
        norm_b = re.sub(r"'[^']+'\[([^\]]+)\]", r"[\1]", b)
        norm_b = re.sub(r"\bAVERAGE\s*\(", "AVG(", norm_b, flags=re.IGNORECASE)
        norm_b = re.sub(r"\bDISTINCTCOUNT\s*\(", "COUNTD(", norm_b, flags=re.IGNORECASE)
        # Convert DIVIDE(x, y) to x / y if simple
        div_m = re.match(r"DIVIDE\s*\((.+),\s*(.+)\)$", norm_b, re.IGNORECASE)
        if div_m:
            norm_b = f"({div_m.group(1)}) / ({div_m.group(2)})"

        return ResultComparisonEngine._eval_agg_arithmetic(norm_b, test_rows)

    @staticmethod
    def _eval_agg_arithmetic(expr: str, test_rows: List[Dict[str, Any]]) -> Optional[float]:
        """Safely evaluates aggregate arithmetic expressions like SUM([Profit]) / SUM([Sales])."""
        def replace_agg(match):
            fn = match.group(1).upper()
            col_ref = match.group(2)
            vals = ResultComparisonEngine._resolve_col_vals(col_ref, test_rows)
            nums = [float(v) for v in vals if isinstance(v, (int, float))]
            if fn == "SUM":
                return str(sum(nums))
            elif fn in ("AVG", "AVERAGE"):
                return str(sum(nums) / len(nums) if nums else 0.0)
            elif fn in ("COUNTD", "DISTINCTCOUNT"):
                return str(len(set(vals)))
            elif fn == "COUNT":
                return str(len(vals))
            elif fn == "MIN":
                return str(min(nums) if nums else 0.0)
            elif fn == "MAX":
                return str(max(nums) if nums else 0.0)
            return "0.0"

        evaluated = re.sub(
            r"\b(SUM|AVG|AVERAGE|COUNTD|DISTINCTCOUNT|COUNT|MIN|MAX)\s*\(\s*\[([^\]]+)\]\s*\)",
            replace_agg,
            expr,
            flags=re.IGNORECASE
        )
        # Check if only safe math chars remain
        if re.fullmatch(r"[\d\.\s\+\-\*\/\(\)]+", evaluated):
            try:
                val = eval(evaluated, {"__builtins__": {}}, {})
                if isinstance(val, (int, float)) and not math.isnan(val) and not math.isinf(val):
                    return float(val)
            except ZeroDivisionError:
                return 0.0
            except Exception:
                return None
        return None
