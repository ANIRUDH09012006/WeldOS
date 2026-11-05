"""Load CAD files.

STL: triangles only — trimesh. No true edges, so Part 1 picks two
     points on the mesh to define a seam.
STEP / IGES: true faces + edges — pythonocc-core (OCP). Installed via
     conda, not pip. Until it is installed, STEP loading raises a
     clear error instead of crashing the app.
"""
from pathlib import Path


def load_cad(path: str | Path):
    """Return a dict: {"kind": "stl"|"step", "mesh_or_shape": ..., "bounds": ...}.

    Raises FileNotFoundError / ValueError for missing or unsupported files.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"CAD file not found: {path}")
    suffix = path.suffix.lower()
    if suffix == ".stl":
        return _load_stl(path)
    if suffix in (".step", ".stp", ".iges", ".igs"):
        return _load_step(path)
    raise ValueError(f"Unsupported CAD format: {suffix} (use STL, STEP or IGES)")


def _load_stl(path: Path) -> dict:
    import trimesh  # pip install trimesh

    mesh = trimesh.load(str(path), force="mesh")
    return {"kind": "stl", "mesh_or_shape": mesh, "bounds": mesh.bounds.tolist()}


def _load_step(path: Path) -> dict:
    try:
        from OCP.STEPControl import STEPControl_Reader  # conda: pythonocc-core
    except ImportError as exc:
        raise ImportError(
            "STEP support needs pythonocc-core, which is installed with conda, "
            "not pip:  conda install -c conda-forge pythonocc-core"
        ) from exc

    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != 1:
        raise ValueError(f"Could not read STEP file: {path}")
    reader.TransferRoots()
    shape = reader.OneShape()
    # TODO (next step): walk the shape's faces/edges with TopExp_Explorer
    # and return the true edge list, so the UI can offer edge-picking.
    return {"kind": "step", "mesh_or_shape": shape, "bounds": None}
