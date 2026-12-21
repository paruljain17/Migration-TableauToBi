"""
BI Migration Intelligence Accelerator - Level of Detail (LOD) Translation Engine
Translates Tableau {FIXED}, {INCLUDE}, and {EXCLUDE} expressions to Power BI DAX.
"""
import re
from typing import Dict, Any, Tuple

class LODTranslationEngine:
    """Specialized engine for translating Tableau LOD expressions into high-performance DAX."""

    @staticmethod
    def is_lod(formula: str) -> bool:
        return bool(re.search(r"\{\s*(FIXED|INCLUDE|EXCLUDE)", formula, re.IGNORECASE))

    @staticmethod
    def translate_lod(formula: str, default_table: str = "MainTable") -> Tuple[str, str, float]:
        """
        Translates a single LOD formula to DAX.
        Returns (dax_expression, explanation, confidence_score).
        """
        default_table = (default_table or "MainTable").strip().strip("'")
        clean_formula = formula.strip()
        lod_match = re.search(
            r"\{\s*(FIXED|INCLUDE|EXCLUDE)\s*([^:]*)\s*:\s*(.+)\s*\}",
            clean_formula,
            re.IGNORECASE | re.DOTALL
        )

        if not lod_match:
            return clean_formula, "Not recognized as a standard LOD pattern.", 50.0

        lod_type = lod_match.group(1).upper()
        dims_str = lod_match.group(2).strip()
        agg_expr = lod_match.group(3).strip()

        # Parse dimension list e.g. [Region], [Category] or [Customer ID]
        raw_dims = [d.strip().strip("[]") for d in re.split(r"[,;]", dims_str) if d.strip()]
        formatted_dims = []
        for d in raw_dims:
            if "." in d:
                parts = d.split(".")
                tbl = parts[0].strip("[]'")
                col = parts[1].strip("[]")
                formatted_dims.append(f"'{tbl}'[{col}]")
            else:
                formatted_dims.append(f"'{default_table}'[{d}]")

        # Translate aggregation expression
        translated_agg = LODTranslationEngine._translate_inner_agg(agg_expr, default_table)

        if lod_type == "FIXED":
            if not formatted_dims:
                # Table-scoped LOD: {FIXED : SUM([Sales])} -> CALCULATE(SUM('Orders'[Sales]), ALL('Orders'))
                dax = f"CALCULATE(\n    {translated_agg},\n    ALL('{default_table}')\n)"
                explanation = f"Table-scoped FIXED LOD translated to CALCULATE with ALL('{default_table}'), removing all context filters."
                return dax, explanation, 98.0
            else:
                # Scoped FIXED LOD: {FIXED [Region] : SUM([Sales])} -> CALCULATE(..., ALLEXCEPT('Orders', 'Orders'[Region]))
                dims_joined = ", ".join(formatted_dims)
                dax = f"CALCULATE(\n    {translated_agg},\n    ALLEXCEPT('{default_table}', {dims_joined})\n)"
                explanation = f"FIXED LOD on ({dims_joined}) translated to CALCULATE with ALLEXCEPT on target table."
                return dax, explanation, 96.0

        elif lod_type == "INCLUDE":
            # {INCLUDE [Customer] : AVG([Sales])} -> CALCULATE(..., KEEPFILTERS('Orders'[Customer]))
            dims_joined = ", ".join(formatted_dims)
            dax = f"CALCULATE(\n    {translated_agg},\n    KEEPFILTERS({dims_joined})\n)"
            explanation = f"INCLUDE LOD translated to CALCULATE using KEEPFILTERS to add ({dims_joined}) to filter context."
            return dax, explanation, 94.0

        elif lod_type == "EXCLUDE":
            # {EXCLUDE [Category] : SUM([Sales])} -> CALCULATE(..., ALL('Orders'[Category]))
            dims_joined = ", ".join([f"ALL({d})" for d in formatted_dims])
            dax = f"CALCULATE(\n    {translated_agg},\n    {dims_joined}\n)"
            explanation = f"EXCLUDE LOD translated to CALCULATE with ALL() to clear filter context on excluded dimensions."
            return dax, explanation, 95.0

        return clean_formula, "Unsupported LOD pattern.", 60.0

    @staticmethod
    def _translate_inner_agg(agg_expr: str, default_table: str) -> str:
        # Normalize column references: [Sales] -> 'Orders'[Sales]
        normalized = re.sub(
            r"\[([^\]]+)\]",
            lambda m: f"'{default_table}'[{m.group(1)}]" if "'" not in m.group(1) else m.group(0),
            agg_expr
        )
        # Function replacements
        normalized = re.sub(r"\bCOUNTD\b", "DISTINCTCOUNT", normalized, flags=re.IGNORECASE)
        normalized = re.sub(r"\bAVG\b", "AVERAGE", normalized, flags=re.IGNORECASE)
        normalized = re.sub(r"\bATTR\b", "SELECTEDVALUE", normalized, flags=re.IGNORECASE)
        return normalized
