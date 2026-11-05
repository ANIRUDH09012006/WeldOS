"""Run:  python -m pytest tests/   (from the WeldOS folder)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.exporter import export_seams
from core.models import Seam


def test_seam_200mm(tmp_path):
    seam = Seam(id="Seam-01", start=[0.0, 0.0, 0.0], end=[200.0, 0.0, 0.0])
    assert seam.length_mm == 200.0
    assert seam.direction == [1.0, 0.0, 0.0]
    out = export_seams("Plate-Joint-Test", [seam], tmp_path)
    assert Path(out["json"]).exists()
    assert Path(out["csv"]).exists()
    assert '"length_mm": 200.0' in Path(out["json"]).read_text()
