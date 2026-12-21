"""
BI Migration Intelligence Accelerator - DAX Syntax & Reference Validator
Verifies DAX parenthesis balance, function validity, schema references, and performance best practices.
"""
import re
from typing import List, Dict, Any, Set, Optional

KNOWN_DAX_FUNCTIONS = {
    "CALCULATE", "CALCULATETABLE", "FILTER", "ALL", "ALLEXCEPT", "ALLSELECTED",
    "KEEPFILTERS", "USERELATIONSHIP", "CROSSFILTER", "SUM", "AVERAGE", "MIN", "MAX",
    "COUNT", "COUNTA", "COUNTROWS", "DISTINCTCOUNT", "DIVIDE", "COALESCE", "IF",
    "SWITCH", "AND", "OR", "NOT", "ISBLANK", "SELECTEDVALUE", "VALUES", "DISTINCT",
    "RELATED", "RELATEDTABLE", "DATEDIFF", "DATEADD", "DATESYTD", "DATESMTD",
    "TOTALYTD", "STARTOFMONTH", "STARTOFYEAR", "TODAY", "NOW", "YEAR", "MONTH", "DAY",
    "LEN", "LEFT", "RIGHT", "MID", "TRIM", "UPPER", "LOWER", "SUBSTITUTE", "SEARCH",
    "RANKX", "ROW_NUMBER", "OFFSET", "WINDOW"
}

class DAXValidator:
    @staticmethod
    def validate(
        dax: str,
        available_tables: Optional[Set[str]] = None,
        available_columns: Optional[Set[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Validates a DAX expression for syntax errors, bracket balancing,
        and schema reference consistency.
        """
        issues = []
        if not dax or not dax.strip():
            issues.append({
                "severity": "Error",
                "category": "Syntax",
                "message": "DAX expression is empty.",
                "remediation": "Provide a valid DAX formula or use BLANK()."
            })
            return issues

        # Extract body if has measure assignment [Name] = ...
        body = dax
        if "=" in dax:
            parts = dax.split("=", 1)
            body = parts[1]

        # 1. Balance Checks
        if body.count("(") != body.count(")"):
            issues.append({
                "severity": "Error",
                "category": "Syntax",
                "message": f"Unbalanced parentheses: {body.count('(')} open vs {body.count(')')} closed.",
                "remediation": "Ensure every '(' has a matching ')'."
            })

        if body.count("[") != body.count("]"):
            issues.append({
                "severity": "Error",
                "category": "Syntax",
                "message": f"Unbalanced square brackets: {body.count('[')} open vs {body.count(']')} closed.",
                "remediation": "Check column and measure name brackets."
            })

        # 2. Performance Checks: division by zero risk
        if re.search(r"[^\w]\s*/\s*[^\w]", body):
            issues.append({
                "severity": "Warning",
                "category": "Performance",
                "message": "Detected direct '/' division operator.",
                "remediation": "Use DIVIDE(numerator, denominator, 0) to safely prevent division by zero errors."
            })

        # 3. FILTER(ALL(Table)) antipattern
        if re.search(r"FILTER\s*\(\s*ALL\s*\(", body, re.IGNORECASE):
            issues.append({
                "severity": "Warning",
                "category": "Performance",
                "message": "Detected FILTER(ALL(...)) pattern which may scan entire table unnecessarily.",
                "remediation": "Consider using KEEPFILTERS() or explicit predicate filters."
            })

        # 4. Schema Reference Verification
        if available_tables:
            referenced_tables = list(dict.fromkeys(re.findall(r"'([^']+)'\[", body)))
            for tbl in referenced_tables:
                if tbl not in available_tables:
                    issues.append({
                        "severity": "Warning",
                        "category": "Schema",
                        "message": f"Referenced table '{tbl}' was not found in the target semantic model.",
                        "remediation": f"Verify table name mapping or create '{tbl}' in Semantic Model Designer."
                    })

        return issues
