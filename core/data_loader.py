"""
Data ingestion module for PreFlight.
Safely parses CSV and XLSX uploads without evaluating spreadsheet formulas,
detects empty/headers-only/malformed files, and preserves raw headers.
"""

from __future__ import annotations

import csv
import io
import os
import zipfile
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
import pandas as pd

from config.settings import MAX_FILE_SIZE_BYTES, MAX_ROW_COUNT
from core.schema import is_null_like, safe_str


def normalize_header_key(header: str) -> str:
    """Normalize a column header for comparison while collapsing extra whitespace."""
    return " ".join(str(header).strip().split()).lower()


def _deduplicate_raw_headers(raw_headers: List[str]) -> Tuple[List[str], List[str]]:
    """Assign unique internal names to duplicate raw headers while recording duplicates."""
    seen: Dict[str, int] = {}
    unique_cols: List[str] = []
    duplicate_headers: List[str] = []
    for h in raw_headers:
        key = normalize_header_key(h)
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            duplicate_headers.append(h)
            unique_cols.append(f"{h} (dup #{seen[key]})")
        else:
            unique_cols.append(h)
    return unique_cols, duplicate_headers


def ingest_file_bytes(
    file_bytes: bytes, filename: str
) -> Tuple[Optional[pd.DataFrame], List[str], List[str], Optional[str]]:
    """
    Parse CSV or XLSX bytes into a raw DataFrame without evaluating Excel formulas.

    Returns:
        (df, raw_headers, duplicate_raw_headers, error_message)
    """
    if not file_bytes or len(file_bytes) == 0:
        return (
            None,
            [],
            [],
            "Uploaded file is empty (0 bytes). Please provide a valid CSV or XLSX file.",
        )

    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        mb = len(file_bytes) / (1024 * 1024)
        return (
            None,
            [],
            [],
            f"File size ({mb:.2f} MB) exceeds the {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB safety limit.",
        )

    ext = os.path.splitext(filename.lower())[1]
    raw_headers: List[str] = []
    duplicate_headers: List[str] = []

    try:
        if ext == ".csv" or ext == "":
            decoded_text: Optional[str] = None
            for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
                try:
                    decoded_text = file_bytes.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            if decoded_text is None:
                return None, [], [], "Unable to decode CSV file text using UTF-8 or Latin-1."

            if not decoded_text.strip():
                return None, [], [], "CSV file contains no data."

            df = pd.read_csv(
                io.StringIO(decoded_text),
                dtype=str,
                keep_default_na=False,
                na_filter=False,
            )
            reader = csv.reader(io.StringIO(decoded_text))
            header_row = next(reader, [])
            raw_headers = [str(h) for h in header_row]
            unique_cols, duplicate_headers = _deduplicate_raw_headers(raw_headers)
            if len(unique_cols) == len(df.columns):
                df.columns = unique_cols

        elif ext in (".xlsx", ".xlsm"):
            wb = openpyxl.load_workbook(
                io.BytesIO(file_bytes), data_only=False, read_only=True
            )
            try:
                if not wb.sheetnames:
                    return None, [], [], "XLSX workbook contains no worksheets."
                ws = wb[wb.sheetnames[0]]
                rows_iter = ws.iter_rows(values_only=True)
                header_tuple = next(rows_iter, None)
                if header_tuple is None:
                    return None, [], [], "XLSX worksheet is empty."

                raw_headers = [safe_str(h) for h in header_tuple]
                while raw_headers and raw_headers[-1] == "":
                    raw_headers.pop()
                if not raw_headers:
                    return None, [], [], "XLSX worksheet has no column headers in the first row."

                unique_cols, duplicate_headers = _deduplicate_raw_headers(raw_headers)

                records: List[List[Any]] = []
                for r in rows_iter:
                    row_slice = list(r[: len(unique_cols)])
                    if len(row_slice) < len(unique_cols):
                        row_slice.extend([None] * (len(unique_cols) - len(row_slice)))
                    if all(is_null_like(v) for v in row_slice):
                        continue
                    records.append(row_slice)
                    if len(records) > MAX_ROW_COUNT:
                        return (
                            None,
                            [],
                            [],
                            f"Row count exceeds maximum supported limit ({MAX_ROW_COUNT:,} rows).",
                        )

                df = pd.DataFrame(records, columns=unique_cols)
            finally:
                wb.close()
        else:
            return (
                None,
                [],
                [],
                f"Unsupported file type '{ext or 'unknown'}'. Please upload a .csv or .xlsx file.",
            )
    except (
        pd.errors.EmptyDataError,
        pd.errors.ParserError,
        zipfile.BadZipFile,
        openpyxl.utils.exceptions.InvalidFileException,
        ValueError,
        OSError,
    ) as exc:
        return None, [], [], f"Could not parse file '{filename}': {exc}"
    except Exception as exc:
        return None, [], [], f"Unexpected file ingestion error for '{filename}': {exc}"

    if df.shape[1] == 0:
        return None, [], [], "No columns detected in uploaded file."

    if df.shape[0] == 0:
        return (
            None,
            raw_headers,
            duplicate_headers,
            "File contains headers only and 0 data rows. At least 1 transaction row is required.",
        )

    if df.shape[0] > MAX_ROW_COUNT:
        return (
            None,
            raw_headers,
            duplicate_headers,
            f"Row count ({df.shape[0]:,}) exceeds the maximum supported limit ({MAX_ROW_COUNT:,} rows).",
        )

    return df, list(df.columns), duplicate_headers, None


def load_file_from_path(
    file_path: str,
) -> Tuple[Optional[pd.DataFrame], List[str], List[str], Optional[str]]:
    """Read a CSV or XLSX file from disk and parse via ingest_file_bytes."""
    try:
        with open(file_path, "rb") as fh:
            data = fh.read()
    except OSError as exc:
        return None, [], [], f"Could not read file '{file_path}': {exc}"
    return ingest_file_bytes(data, os.path.basename(file_path))
