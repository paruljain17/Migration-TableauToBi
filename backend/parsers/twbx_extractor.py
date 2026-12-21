"""
BI Migration Intelligence Accelerator - Tableau TWBX Package Extractor
Safely decompresses .twbx ZIP archives, extracts the embedded .twb XML,
and catalogs any included data extracts (.hyper, .csv, .xlsx).
"""
import zipfile
import tempfile
import os
import csv
import shutil
from pathlib import Path
from typing import Dict, Any, Optional, List
from backend.parsers.twb_parser import TableauWorkbookParser

class TableauPackagedWorkbookExtractor:
    def __init__(self, twbx_path: str):
        self.twbx_path = Path(twbx_path)
        if not self.twbx_path.exists():
            raise FileNotFoundError(f"File not found: {twbx_path}")

    @staticmethod
    def _extract_embedded_rows(data_paths: List[Path], max_rows: int = 500) -> Dict[str, List[Dict[str, Any]]]:
        """Reads embedded .xlsx and .csv files inside a .twbx into {table_key_lower: [row_dicts]}."""
        table_rows: Dict[str, List[Dict[str, Any]]] = {}
        for p in data_paths:
            suffix = p.suffix.lower()
            if suffix in (".xlsx", ".xlsm"):
                try:
                    import openpyxl
                    wb = openpyxl.load_workbook(str(p), read_only=True, data_only=True)
                    for sheet_name in wb.sheetnames:
                        ws = wb[sheet_name]
                        rows_iter = ws.iter_rows(values_only=True)
                        headers = next(rows_iter, None)
                        if not headers:
                            continue
                        clean_headers = [str(h).strip() if h is not None else f"Col_{i}" for i, h in enumerate(headers)]
                        rows = []
                        for row_vals in rows_iter:
                            if all(v is None for v in row_vals):
                                continue
                            row_dict = {}
                            for i in range(len(clean_headers)):
                                v = row_vals[i] if i < len(row_vals) else None
                                if hasattr(v, "isoformat"):
                                    v = v.isoformat()
                                row_dict[clean_headers[i]] = v
                            rows.append(row_dict)
                            if len(rows) >= max_rows:
                                break
                        # Index under both 'SheetName' and 'SheetName$' (Tableau Excel convention)
                        table_rows[sheet_name.lower()] = rows
                        table_rows[f"{sheet_name.lower()}$"] = rows
                    wb.close()
                except Exception:
                    pass
            elif suffix == ".csv":
                try:
                    with open(p, "r", encoding="utf-8-sig", newline="") as f:
                        reader = csv.DictReader(f)
                        rows = []
                        for row in reader:
                            rows.append(dict(row))
                            if len(rows) >= max_rows:
                                break
                        table_rows[p.stem.lower()] = rows
                except Exception:
                    pass
        return table_rows

    def extract_and_parse(self) -> Dict[str, Any]:
        """Extracts the .twbx, finds the .twb XML, and parses it."""
        temp_dir = tempfile.mkdtemp(prefix="twbx_extract_")
        try:
            with zipfile.ZipFile(self.twbx_path, "r") as zip_ref:
                zip_ref.extractall(temp_dir)

            # Find .twb inside extracted files
            twb_file: Optional[Path] = None
            data_files: List[str] = []
            data_paths: List[Path] = []

            for root, dirs, files in os.walk(temp_dir):
                for file in files:
                    file_lower = file.lower()
                    full_p = Path(root) / file
                    if file_lower.endswith(".twb") and twb_file is None:
                        twb_file = full_p
                    elif file_lower.endswith((".hyper", ".tde", ".csv", ".xlsx", ".xls", ".xlsm")):
                        data_files.append(file)
                        if file_lower.endswith((".xlsx", ".xlsm", ".csv")):
                            data_paths.append(full_p)

            if not twb_file:
                raise ValueError("Invalid .twbx archive: No embedded .twb workbook found.")

            # Parse with TableauWorkbookParser
            parser = TableauWorkbookParser(file_path=str(twb_file))
            parsed_data = parser.parse_all()

            # Attach embedded sample/real rows when .xlsx/.csv files are packaged in .twbx
            embedded_rows = self._extract_embedded_rows(data_paths)
            if embedded_rows:
                for ds in parsed_data.get("datasources", []):
                    for tbl in ds.get("tables", []):
                        t_key = (tbl.get("name") or "").strip().strip("'").lower()
                        c_key = (tbl.get("caption") or "").strip().strip("'").lower()
                        matched = (
                            embedded_rows.get(t_key)
                            or embedded_rows.get(t_key.rstrip("$"))
                            or embedded_rows.get(c_key)
                            or embedded_rows.get(c_key.rstrip("$"))
                        )
                        if not matched and len(embedded_rows) == 1:
                            matched = next(iter(embedded_rows.values()))
                        if matched:
                            tbl["sample_rows"] = matched

            parsed_data["package_info"] = {
                "is_packaged": True,
                "embedded_data_files": data_files,
                "data_files_count": len(data_files)
            }
            return parsed_data

        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)
