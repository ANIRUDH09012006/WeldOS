"""Load CAD files.

STL: triangles only — trimesh. No true edges, so Part 1 extracts
     sharp feature edges from the mesh (see cad/edges.py).
STEP / IGES: true faces + edges — pythonocc-core (OCP). Installed via
     conda, not pip. Until it is installed, STEP loading raises a
     clear error instead of crashing the app.

load_cad() returns:
  {"kind": "stl"|"step", "mesh_or_shape": ..., "bounds": ...,
   "edges": [Edge, ...], "vertices": [[x,y,z], ...] | None,
   "display_vertices": [[x,y,z], ...],
   "display_faces": [[i0,i1,i2], ...]}
  display_* is what the UI draws (see cad/view.py) — the UI
  must never pass mesh_or_shape directly to PyVista for STEP.
"""
from pathlib import Path


def load_cad(path: str | Path):
    """Load a CAD file and extract its selectable edges.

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

    from cad.edges import extract_edges_from_mesh

    mesh = trimesh.load(str(path), force="mesh")
    edges = extract_edges_from_mesh(mesh)
    return {"kind": "stl", "mesh_or_shape": mesh,
            "bounds": mesh.bounds.tolist(), "edges": edges,
            "vertices": mesh.vertices.tolist(),
            "display_vertices": mesh.vertices.tolist(),
            "display_faces": mesh.faces.tolist()}


def _load_step(path: Path) -> dict:
    try:
        from OCP.STEPControl import STEPControl_Reader  # conda: pythonocc-core
    except ImportError as exc:
        raise ImportError(
            "STEP support needs OCP. Install with pip: pip install cadquery-ocp, "
            "or with conda: conda install -c conda-forge pythonocc-core"
        ) from exc

    from cad.edges import extract_edges_from_step_shape
    from cad.view import step_shape_to_vertices_faces

    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != 1:
        raise ValueError(f"Could not read STEP file: {path}")
    reader.TransferRoots()
    shape = reader.OneShape()
    edges = extract_edges_from_step_shape(shape)
    vertices, faces = step_shape_to_vertices_faces(shape)
    return {"kind": "step", "mesh_or_shape": shape, "bounds": None,
            "edges": edges, "vertices": None,
            "display_vertices": vertices, "display_faces": faces}
