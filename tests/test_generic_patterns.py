"""Tests de las sustituciones genéricas de base.yaml (patrones con etiqueta,
propagación de valores, rutas, correos, propietario) y de `sanitize --rename`.

Todos los nombres y códigos son ficticios.
"""

from pathlib import Path

import pymupdf
import pytest

from sanitizer.audit import build_blacklist
from sanitizer.cli import main
from sanitizer.mapping import load_map
from sanitizer.redact import find_matches, redact_pdf
from sanitizer.rules import load_config

CONFIGS = Path(__file__).parent.parent / "configs"


@pytest.fixture(scope="module")
def base():
    return load_config(CONFIGS / "base.yaml")


def _replaced(config, text: str) -> dict[str, str]:
    """Texto sustituido → id de la regla."""
    accepted, _ = find_matches(config, text)
    return {text[m.start : m.end]: m.rule.id for m in accepted}


# ---------------------------------------------------------------------------
# Coincidencias
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, value, rule",
    [
        ("Project No. 4711", "4711", "project_ref"),
        ("Comm.-Nr. 990012", "990012", "project_ref"),
        ("JOB NO: 23-1234", "23-1234", "project_ref"),
        ("P.O. No: 7788123", "7788123", "project_ref"),
        ("Proyecto Nº 2024/017", "2024/017", "project_ref"),
        ("Drawing No. 12345-ABC-PID-0001", "12345-ABC-PID-0001", "document_ref"),
        ("Vendor Drawing No. VD-889-001", "VD-889-001", "vendor_doc_ref"),
        ("EMOC No. 2019-0412", "2019-0412", "change_ref"),
        ("Drawn by: J. Doe", "J. Doe", "people_by_role"),
        ("CHECKED: JD", "JD", "people_by_role"),
        ("Aprobado por: María Pérez", "María Pérez", "people_by_role"),
        ("© 2019 ACME Engineering GmbH. All rights reserved", "ACME Engineering GmbH", "document_owner"),
        ("This drawing is the property of Initech Ltd", "Initech Ltd", "document_owner"),
        ("contact jdoe@example.com", "jdoe@example.com", "email"),
        ("see www.example.com.", "www.example.com", "web_address"),
    ],
)
def test_labelled_value_is_replaced_and_label_kept(base, text, value, rule):
    assert _replaced(base, text) == {value: rule}


def test_file_path_with_tags_inside_is_removed_whole(base):
    path = r"X:\CAD\12345\Site A\P-101.dwg"
    assert _replaced(base, f"{path}   PLOT 1:1") == {path: "file_path"}
    assert _replaced(base, r"\\fileserver\cad$\sheet 1.dwg") == {r"\\fileserver\cad$\sheet 1.dwg": "file_path"}


@pytest.mark.parametrize(
    "text",
    [
        "Checked: DATE",  # la siguiente etiqueta del cajetín no es un nombre
        "DWG No. PID-001",  # parece un tag: manda la lista blanca
        "PO-101 FIC-1203",  # tags, no un nº de pedido
        "IN ORDER TO START P-101A",
        "PROJECT NOTES",
        "6\"-PL-1001-A1A 15 barg",
    ],
)
def test_no_false_positives(base, text):
    assert _replaced(base, text) == {}


def test_tags_outside_paths_are_still_protected(base):
    # La barra invertida es parte del token, pero el resto de límites no cambia
    accepted, blocked = find_matches(base, "Project No. P-101")
    assert accepted == [] and blocked


# ---------------------------------------------------------------------------
# PDF: propagación y auditoría
# ---------------------------------------------------------------------------


def _pdf(path: Path, lines: list[str]) -> Path:
    doc = pymupdf.open()
    page = doc.new_page(width=842, height=595)
    for i, line in enumerate(lines):
        page.insert_text((50, 80 + 25 * i), line, fontsize=11)
    doc.save(path)
    return path


def test_propagated_value_gets_the_same_name_everywhere(base, tmp_path):
    src = _pdf(
        tmp_path / "in.pdf",
        [
            "PUMP P-101A 15 barg",
            "Project No. 4471230",
            "SEE SHEET 4471230-PID-002",
            "Drawn by: J. Doe",
            r"X:\CAD\4471230\P-101A.dwg",
        ],
    )
    out = tmp_path / "out.pdf"
    report = redact_pdf(src, out, base)
    with pymupdf.open(out) as doc:
        text = doc[0].get_text()
    assert "4471230" not in text and "Doe" not in text and "CAD" not in text
    assert "Project No." in text and "Drawn by:" in text and "P-101A" in text
    names = {r.original: r.replacement for r in report.replacements}
    assert names["4471230"] == "PROJECT-1"
    assert report.problems == []


def test_short_values_are_not_propagated(base, tmp_path):
    src = _pdf(tmp_path / "in.pdf", ["DWG NO. 1135", "ELEV 1135"])
    out = tmp_path / "out.pdf"
    redact_pdf(src, out, base)
    with pymupdf.open(out) as doc:
        text = doc[0].get_text()
    assert "ELEV 1135" in text and "DWG NO. 1135" not in text


def test_audit_does_not_flag_its_own_generic_values(base):
    bl = build_blacklist(base, {"entries": {"PROJECT-1": {"template": "PROJECT-{n}", "originals": {"4471230": {}}}}})
    hits = [h[2] for h in bl.text_hits("Project No. PROJECT-1")]
    assert hits == []
    assert bl.text_hits("Project No. 4711")


# ---------------------------------------------------------------------------
# sanitize --rename
# ---------------------------------------------------------------------------


def test_rename_hides_the_original_file_name(tmp_path):
    cfg = tmp_path / "cfg.yaml"
    cfg.write_text(f"version: 1\nname: T\nextends: {CONFIGS / 'base.yaml'}\nocr:\n  rotations: [0]\n", encoding="utf-8")
    src = tmp_path / "in"
    src.mkdir()
    _pdf(src / "SITEX-12345-PID-001.pdf", ["PUMP P-101A"])
    _pdf(src / "SITEX-12345-PID-002.pdf", ["PUMP P-102A"])
    data = tmp_path / "data"
    args = [str(src), "--config", str(cfg), "--out", str(data / "out"), "--reports", str(data / "reports")]
    args += ["--map", str(data / "maps" / "p.map.json"), "--rename", "PID"]
    assert main(args) == 0
    assert sorted(p.name for p in (data / "out").iterdir()) == ["PID_001.sanitized.pdf", "PID_002.sanitized.pdf"]
    docs = {d["source"]: d["output"] for d in load_map(data / "maps" / "p.map.json")["documents"]}
    assert docs["SITEX-12345-PID-001.pdf"] == "PID_001.sanitized.pdf"


def test_rename_rejects_unsafe_prefix(tmp_path):
    with pytest.raises(SystemExit):
        main([str(tmp_path), "--config", str(CONFIGS / "base.yaml"), "--rename", "../x"])
