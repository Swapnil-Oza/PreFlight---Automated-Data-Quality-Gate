"""Unit tests for core.data_loader."""

from __future__ import annotations

import io
from pathlib import Path

import openpyxl
import pytest

from core.data_loader import ingest_file_bytes, load_file_from_path


@pytest.mark.unit
def test_valid_csv_loads_successfully(temp_csv_file: Path) -> None:
    df, headers, dups, err = load_file_from_path(str(temp_csv_file))
    assert err is None
    assert df is not None
    assert df.shape == (3, 5)
    assert headers == ["order_id", "order_date", "customer_name", "category", "amount"]
    assert dups == []


@pytest.mark.unit
def test_valid_xlsx_loads_successfully(temp_xlsx_file: Path) -> None:
    df, headers, dups, err = load_file_from_path(str(temp_xlsx_file))
    assert err is None
    assert df is not None
    assert df.shape == (2, 5)
    assert "Order #" in headers
    assert dups == []


@pytest.mark.unit
def test_empty_files_are_rejected() -> None:
    df, _, _, err = ingest_file_bytes(b"", "empty.csv")
    assert df is None
    assert err is not None
    assert "empty" in err.lower()


@pytest.mark.unit
def test_headers_only_file_is_rejected() -> None:
    df, _, _, err = ingest_file_bytes(
        b"order_id,order_date,customer_name,category,amount\n", "headers_only.csv"
    )
    assert df is None
    assert err is not None
    assert "0 data rows" in err


@pytest.mark.unit
def test_malformed_xlsx_returns_safe_error() -> None:
    df, _, _, err = ingest_file_bytes(b"corrupt-non-zip-bytes", "bad.xlsx")
    assert df is None
    assert err is not None


@pytest.mark.unit
def test_duplicate_headers_are_detected() -> None:
    csv_bytes = b"order_id,amount,order_date,customer_name,category,amount\nO1,10,2026-12-01,Alice,Food,20\n"
    df, headers, dups, err = ingest_file_bytes(csv_bytes, "dup_cols.csv")
    assert err is None
    assert df is not None
    assert "amount" in dups
    assert any("dup #2" in h for h in headers)


@pytest.mark.unit
def test_unsupported_extensions_are_rejected() -> None:
    df, _, _, err = ingest_file_bytes(b'{"a": 1}', "data.json")
    assert df is None
    assert err is not None
    assert "Unsupported file type" in err


@pytest.mark.unit
def test_xlsx_formulas_not_evaluated_during_load() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["order_id", "order_date", "customer_name", "category", "amount"])
    ws.append(["O1", "2026-12-01", "=1+1", "Office", 25.0])
    buf = io.BytesIO()
    wb.save(buf)
    df, _, _, err = ingest_file_bytes(buf.getvalue(), "formula.xlsx")
    assert err is None
    assert df is not None
    assert df.iloc[0]["customer_name"] == "=1+1"
