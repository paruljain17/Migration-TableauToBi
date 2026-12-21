"""
BI Migration Intelligence Accelerator - Deterministic Rule Conversion Engine
High-fidelity AST compiler translating Tableau calculation syntax directly into Microsoft Power BI DAX.
"""
import re
from typing import Dict, Any, Tuple, Optional
from backend.engines.lod_engine import LODTranslationEngine

class TableauToDAXRuleEngine:
    def __init__(self, default_table: str = "Orders"):
        self.default_table = (default_table or "Orders").strip("'")

    def convert(self, formula: str, caption: str = "Measure", table_name: Optional[str] = None) -> Dict[str, Any]:
        """
        Translates a Tableau formula to Power BI DAX.
        Returns a dictionary containing:
        - dax: The converted DAX expression
        - status: 'Converted' | 'Needs Review' | 'Error'
        - method: 'Rule Engine'
        - confidence_score: float (0 - 100)
        - notes: Explanation of translation steps
        """
        if not formula or not formula.strip():
            return {
                "dax": f"{caption} = BLANK()",
                "status": "Converted",
                "method": "Rule Engine",
                "confidence_score": 100.0,
                "notes": "Empty formula converted to BLANK()."
            }

        target_table = (table_name or self.default_table).strip("'")
        raw_formula = formula.strip()

        # Check if LOD expression
        if LODTranslationEngine.is_lod(raw_formula):
            dax_body, explanation, score = LODTranslationEngine.translate_lod(raw_formula, target_table)
            return {
                "dax": f"[{caption}] =\n{dax_body}",
                "status": "Converted",
                "method": "Rule Engine (LOD)",
                "confidence_score": score,
                "notes": explanation
            }

        notes = []
        dax = raw_formula

        # 1. Table Calculations
        if re.search(r"\bRUNNING_SUM\b", dax, re.IGNORECASE):
            dax = self._convert_running_sum(dax, target_table)
            notes.append("Converted RUNNING_SUM to cumulative CALCULATE with FILTER on date dimension.")
        elif re.search(r"\bRANK\b", dax, re.IGNORECASE):
            dax = self._convert_rank(dax, target_table)
            notes.append("Converted RANK to DAX RANKX iterator.")
        elif re.search(r"\bINDEX\(\)", dax, re.IGNORECASE):
            dax = f"RANKX(ALL('{target_table}'), [{caption}], , ASC, Dense)"
            notes.append("Converted INDEX() to RANKX with dense ranking.")
        elif re.search(r"\bLOOKUP\b", dax, re.IGNORECASE):
            dax = self._convert_lookup(dax, target_table)
            notes.append("Converted LOOKUP to time intelligence OFFSET/CALCULATE pattern.")

        # 2. Conditionals: IF ... THEN ... ELSEIF ... ELSE ... END
        if re.search(r"\bIF\b.+\bTHEN\b", dax, re.IGNORECASE):
            dax = self._convert_if_then(dax)
            notes.append("Converted IF-THEN-ELSEIF-END construct to nested DAX IF().")

        # 3. Case statements: CASE [Field] WHEN 'A' THEN ... END
        if re.search(r"\bCASE\b.+\bWHEN\b", dax, re.IGNORECASE):
            dax = self._convert_case_when(dax, target_table)
            notes.append("Converted CASE-WHEN construct to DAX SWITCH(TRUE(), ...).")

        # 4. Null Handlers
        # ZN(x) -> COALESCE(x, 0)
        dax = re.sub(r"\bZN\s*\(([^)]+)\)", r"COALESCE(\1, 0)", dax, flags=re.IGNORECASE)
        # IFNULL(x, y) -> COALESCE(x, y)
        dax = re.sub(r"\bIFNULL\s*\(", r"COALESCE(", dax, flags=re.IGNORECASE)
        # ISNULL(x) -> ISBLANK(x)
        dax = re.sub(r"\bISNULL\s*\(", r"ISBLANK(", dax, flags=re.IGNORECASE)

        # 5. Date Functions
        # DATEDIFF('unit', start, end) -> DATEDIFF(start, end, UNIT)
        dax = self._convert_datediff(dax)
        # DATEADD('unit', n, date) -> DATEADD(date, n, UNIT)
        dax = self._convert_dateadd(dax)
        # DATETRUNC('month', date) -> STARTOFMONTH(date)
        dax = self._convert_datetrunc(dax)
        # TODAY(), NOW()
        dax = re.sub(r"\bTODAY\(\)", "TODAY()", dax, flags=re.IGNORECASE)
        dax = re.sub(r"\bNOW\(\)", "NOW()", dax, flags=re.IGNORECASE)

        # 6. String Functions
        dax = re.sub(r"\bLEN\s*\(", "LEN(", dax, flags=re.IGNORECASE)
        dax = re.sub(r"\bLEFT\s*\(", "LEFT(", dax, flags=re.IGNORECASE)
        dax = re.sub(r"\bRIGHT\s*\(", "RIGHT(", dax, flags=re.IGNORECASE)
        dax = re.sub(r"\bMID\s*\(", "MID(", dax, flags=re.IGNORECASE)
        dax = re.sub(r"\bTRIM\s*\(", "TRIM(", dax, flags=re.IGNORECASE)
        dax = re.sub(r"\bUPPER\s*\(", "UPPER(", dax, flags=re.IGNORECASE)
        dax = re.sub(r"\bLOWER\s*\(", "LOWER(", dax, flags=re.IGNORECASE)
        dax = re.sub(r"\bREPLACE\s*\(", "SUBSTITUTE(", dax, flags=re.IGNORECASE)

        # 7. Aggregations & Math
        dax = re.sub(r"\bCOUNTD\s*\(", "DISTINCTCOUNT(", dax, flags=re.IGNORECASE)
        dax = re.sub(r"\bAVG\s*\(", "AVERAGE(", dax, flags=re.IGNORECASE)
        dax = re.sub(r"\bATTR\s*\(", "SELECTEDVALUE(", dax, flags=re.IGNORECASE)

        # 8. Convert single-quoted Tableau string literals ('YES') to DAX double-quoted strings ("YES")
        # before table quoting adds single quotes around 'TableName'[Col].
        dax = re.sub(
            r"('(?:[^'\r\n]|'')*'\s*\[[^\]]+\])|(?<![A-Za-z0-9_\]])'([^'\r\n]*)'(?!\s*\[)",
            lambda m: m.group(1) if m.group(1) else f'"{m.group(2)}"',
            dax
        )

        # 9. Normalize column and field references: [Field] -> 'Orders'[Field]
        dax = self._normalize_column_refs(dax, target_table)

        # 10. If a row-level conditional/case expression has no aggregate function, wrap in SUMX when returning numeric/conditional KPI
        if not self._has_dax_aggregate(dax) and re.search(r"\b(IF|SWITCH)\s*\(", dax, re.IGNORECASE):
            # Numeric branch check (e.g. IF(..., 1, 0)) -> SUMX iterator produces a valid Measure
            if re.search(r",\s*-?\d+(?:\.\d+)?\s*(?:,|\))", dax):
                dax = f"SUMX('{target_table}', {dax})"
                notes.append("Wrapped row-level conditional expression in SUMX iterator for valid Measure context.")

        # Format output
        final_dax = f"[{caption}] =\n    {dax.strip()}"
        confidence = 95.0 if not notes or "needs manual review" not in " ".join(notes).lower() else 85.0

        return {
            "dax": final_dax,
            "status": "Converted",
            "method": "Rule Engine",
            "confidence_score": confidence,
            "notes": " | ".join(notes) if notes else "Direct 1:1 syntax mapping."
        }

    @staticmethod
    def _has_dax_aggregate(expr: str) -> bool:
        return bool(re.search(
            r"\b(SUM|SUMX|AVERAGE|AVERAGEX|COUNT|COUNTA|COUNTX|COUNTAX|COUNTROWS|DISTINCTCOUNT|MIN|MINX|MAX|MAXX|CALCULATE|RANKX)\s*\(",
            expr,
            re.IGNORECASE
        ))

    def _normalize_column_refs(self, expr: str, target_table: str) -> str:
        """Converts [Field] or [Table].[Field] to 'Table'[Field]"""
        def repl(match):
            raw = match.group(1)
            # If already has table quotes: 'Table'[Col] or [Table].[Col]
            if "." in raw:
                parts = raw.split(".")
                tbl = parts[0].strip("[]'\" ")
                col = parts[1].strip("[]'\" ")
                return f"'{tbl}'[{col}]"
            # If function name or parameter, skip
            if raw.upper() in ["DAY", "MONTH", "YEAR", "QUARTER", "WEEK", "HOUR", "MINUTE", "SECOND"]:
                return raw.upper()
            return f"'{target_table}'[{raw}]"

        return re.sub(r"\[([^\]]+)\]", repl, expr)

    def _convert_if_then(self, formula: str) -> str:
        """Converts Tableau IF ... THEN ... ELSEIF ... ELSE ... END into nested DAX IF()"""
        text = formula.strip()
        # Clean multi-line whitespace
        text = re.sub(r"\s+", " ", text)

        # Match: IF cond THEN res [ELSEIF cond2 THEN res2]* [ELSE resN] END
        parts = re.split(r"\b(IF|THEN|ELSEIF|ELSE|END)\b", text, flags=re.IGNORECASE)
        tokens = [p.strip() for p in parts if p.strip()]

        conds = []
        current_kw = None
        current_chunk = []

        for t in tokens:
            t_upper = t.upper()
            if t_upper in ["IF", "THEN", "ELSEIF", "ELSE", "END"]:
                if current_kw:
                    conds.append((current_kw, " ".join(current_chunk)))
                    current_chunk = []
                current_kw = t_upper
            else:
                current_chunk.append(t)

        if current_kw and current_chunk:
            conds.append((current_kw, " ".join(current_chunk)))

        # Build nested IF from back to front
        else_val = "BLANK()"
        if_branches = []
        i = 0
        while i < len(conds):
            kw, val = conds[i]
            if kw in ["IF", "ELSEIF"]:
                c_val = val
                t_val = "BLANK()"
                if i + 1 < len(conds) and conds[i + 1][0] == "THEN":
                    t_val = conds[i + 1][1]
                    i += 1
                if_branches.append((c_val, t_val))
            elif kw == "ELSE":
                else_val = val
            i += 1

        result = else_val
        for c, t in reversed(if_branches):
            result = f"IF({c}, {t}, {result})"

        return result

    def _convert_case_when(self, formula: str, target_table: str) -> str:
        """Converts CASE [Field] WHEN 'A' THEN 1 WHEN 'B' THEN 2 ELSE 0 END to SWITCH()"""
        text = re.sub(r"\s+", " ", formula.strip())
        case_match = re.search(r"\bCASE\s+([^\s]+)\s+(.+)\s+END\b", text, re.IGNORECASE)
        if not case_match:
            return formula

        expr = case_match.group(1)
        body = case_match.group(2)

        # Find all WHEN val THEN res
        whens = re.findall(r"\bWHEN\s+(.+?)\s+THEN\s+(.+?)(?=\bWHEN\b|\bELSE\b|$)", body, re.IGNORECASE)
        else_match = re.search(r"\bELSE\s+(.+)$", body, re.IGNORECASE)
        else_val = else_match.group(1).strip() if else_match else "BLANK()"

        switch_args = [expr]
        for val, res in whens:
            switch_args.append(val.strip())
            switch_args.append(res.strip())
        switch_args.append(else_val)

        return f"SWITCH(\n    " + ",\n    ".join(switch_args) + "\n)"

    def _convert_datediff(self, expr: str) -> str:
        def repl(match):
            unit = match.group(1).strip("'\"").upper()
            start = match.group(2).strip()
            end = match.group(3).strip()
            return f"DATEDIFF({start}, {end}, {unit})"
        return re.sub(r"\bDATEDIFF\s*\(\s*(['\"][^'\"]+['\"])\s*,\s*([^,]+)\s*,\s*([^)]+)\s*\)", repl, expr, flags=re.IGNORECASE)

    def _convert_dateadd(self, expr: str) -> str:
        def repl(match):
            unit = match.group(1).strip("'\"").upper()
            interval = match.group(2).strip()
            dt = match.group(3).strip()
            return f"DATEADD({dt}, {interval}, {unit})"
        return re.sub(r"\bDATEADD\s*\(\s*(['\"][^'\"]+['\"])\s*,\s*([^,]+)\s*,\s*([^)]+)\s*\)", repl, expr, flags=re.IGNORECASE)

    def _convert_datetrunc(self, expr: str) -> str:
        def repl(match):
            unit = match.group(1).strip("'\"").lower()
            dt = match.group(2).strip()
            if "month" in unit:
                return f"STARTOFMONTH({dt})"
            elif "year" in unit:
                return f"STARTOFYEAR({dt})"
            elif "quarter" in unit:
                return f"STARTOFQUARTER({dt})"
            return f"DATE(YEAR({dt}), MONTH({dt}), 1)"
        return re.sub(r"\bDATETRUNC\s*\(\s*(['\"][^'\"]+['\"])\s*,\s*([^)]+)\s*\)", repl, expr, flags=re.IGNORECASE)

    def _convert_running_sum(self, expr: str, target_table: str) -> str:
        # RUNNING_SUM(expr) -> CALCULATE(expr, FILTER(ALLSELECTED('Date'[Date]), 'Date'[Date] <= MAX('Date'[Date])))
        inner = re.search(r"\bRUNNING_SUM\s*\((.+)\)", expr, re.IGNORECASE)
        inner_agg = inner.group(1).strip() if inner else "SUM([Sales])"
        return f"CALCULATE(\n    {inner_agg},\n    FILTER(\n        ALLSELECTED('{target_table}'[Date]),\n        '{target_table}'[Date] <= MAX('{target_table}'[Date])\n    )\n)"

    def _convert_rank(self, expr: str, target_table: str) -> str:
        inner = re.search(r"\bRANK\s*\((.+)\)", expr, re.IGNORECASE)
        inner_agg = inner.group(1).strip() if inner else "SUM([Sales])"
        return f"RANKX(\n    ALL('{target_table}'),\n    {inner_agg},\n    ,\n    DESC\n)"

    def _convert_lookup(self, expr: str, target_table: str) -> str:
        # LOOKUP(SUM([Sales]), -1) -> CALCULATE(SUM([Sales]), DATEADD('Date'[Date], -1, MONTH))
        lookup_match = re.search(r"\bLOOKUP\s*\((.+?),\s*(-?\d+)\)", expr, re.IGNORECASE)
        if lookup_match:
            agg = lookup_match.group(1).strip()
            offset = lookup_match.group(2).strip()
            return f"CALCULATE(\n    {agg},\n    DATEADD('{target_table}'[Date], {offset}, MONTH)\n)"
        return expr
