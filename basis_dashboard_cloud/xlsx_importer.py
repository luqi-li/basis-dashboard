from __future__ import annotations

import datetime as dt
import re
import zipfile
from pathlib import Path
from typing import Iterable
from xml.etree import ElementTree as ET

NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"


def _col_index(cell_ref: str) -> int:
    m = re.match(r"([A-Z]+)", cell_ref)
    if not m:
        return 0
    value = 0
    for ch in m.group(1):
        value = value * 26 + (ord(ch) - 64)
    return value - 1


def _excel_date(value: float) -> dt.date:
    # Excel's practical serial-date epoch for the 1900 date system.
    return (dt.datetime(1899, 12, 30) + dt.timedelta(days=float(value))).date()


def _shared_strings(zf: zipfile.ZipFile) -> list[str]:
    name = "xl/sharedStrings.xml"
    if name not in zf.namelist():
        return []
    root = ET.fromstring(zf.read(name))
    values: list[str] = []
    for si in root.findall(f"{{{NS_MAIN}}}si"):
        parts = [node.text or "" for node in si.iter(f"{{{NS_MAIN}}}t")]
        values.append("".join(parts))
    return values


def _sheet_targets(zf: zipfile.ZipFile) -> list[tuple[str, str]]:
    workbook = ET.fromstring(zf.read("xl/workbook.xml"))
    rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    rel_map = {
        rel.attrib["Id"]: rel.attrib["Target"]
        for rel in rels.findall(f"{{{NS_PKG_REL}}}Relationship")
    }
    result: list[tuple[str, str]] = []
    sheets = workbook.find(f"{{{NS_MAIN}}}sheets")
    if sheets is None:
        return result
    for sheet in sheets.findall(f"{{{NS_MAIN}}}sheet"):
        name = sheet.attrib["name"]
        rid = sheet.attrib[f"{{{NS_REL}}}id"]
        target = rel_map[rid]
        if not target.startswith("xl/"):
            target = "xl/" + target.lstrip("/")
        target = str(Path(target)).replace("\\", "/")
        result.append((name, target))
    return result


def _cell_value(cell: ET.Element, shared: list[str]):
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        node = cell.find(f"{{{NS_MAIN}}}is")
        if node is None:
            return None
        return "".join((t.text or "") for t in node.iter(f"{{{NS_MAIN}}}t"))

    value_node = cell.find(f"{{{NS_MAIN}}}v")
    if value_node is None or value_node.text is None:
        return None
    raw = value_node.text
    if cell_type == "s":
        return shared[int(raw)]
    if cell_type == "str":
        return raw
    try:
        number = float(raw)
        return int(number) if number.is_integer() else number
    except ValueError:
        return raw


def _read_rows(zf: zipfile.ZipFile, target: str, shared: list[str]) -> list[list[object]]:
    root = ET.fromstring(zf.read(target))
    sheet_data = root.find(f"{{{NS_MAIN}}}sheetData")
    if sheet_data is None:
        return []
    rows: list[list[object]] = []
    for row in sheet_data.findall(f"{{{NS_MAIN}}}row"):
        mapping: dict[int, object] = {}
        max_col = -1
        for cell in row.findall(f"{{{NS_MAIN}}}c"):
            idx = _col_index(cell.attrib.get("r", "A1"))
            mapping[idx] = _cell_value(cell, shared)
            max_col = max(max_col, idx)
        values = [mapping.get(i) for i in range(max_col + 1)] if max_col >= 0 else []
        rows.append(values)
    return rows


def _region_name(header: str) -> str:
    text = header.strip()
    for sep in ("：", ":"):
        if sep in text:
            text = text.split(sep)[-1].strip()
    return text


def parse_basis_workbook(path: str | Path) -> list[dict]:
    """Parse the user's basis workbook into normalized records.

    Returns records shaped as:
    {sheet_name, trade_date, region, value}
    """
    path = Path(path)
    records: list[dict] = []
    with zipfile.ZipFile(path) as zf:
        shared = _shared_strings(zf)
        for sheet_name, target in _sheet_targets(zf):
            rows = _read_rows(zf, target, shared)
            if not rows:
                continue
            headers = rows[0]
            region_columns: list[tuple[int, str]] = []
            for idx, header in enumerate(headers[1:], start=1):
                if not isinstance(header, str) or not header.strip():
                    continue
                if header.strip().lower() in {"year", "date"}:
                    continue
                region_columns.append((idx, _region_name(header)))

            for row in rows[1:]:
                if not row or not isinstance(row[0], (int, float)):
                    continue
                trade_date = _excel_date(float(row[0])).isoformat()
                for idx, region in region_columns:
                    value = row[idx] if idx < len(row) else None
                    if isinstance(value, (int, float)):
                        records.append(
                            {
                                "sheet_name": sheet_name,
                                "trade_date": trade_date,
                                "region": region,
                                "value": float(value),
                            }
                        )
    return records
