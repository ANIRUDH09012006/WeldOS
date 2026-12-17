"""Compatibility helpers for OpenCascade Python binding name variants."""


def cast_shape(topo_ds, shape, kind: str):
    """Cast a TopoDS_Shape to an edge or face across OCP bindings.

    cadquery-ocp exposes static casts as ``Edge_s`` / ``Face_s`` while some
    pythonocc builds expose ``Edge`` / ``Face``. Keep the compatibility
    choice in one place so STL-only use remains independent of OCP.
    """
    if kind not in {"Edge", "Face"}:
        raise ValueError(f"Unsupported TopoDS kind: {kind!r}")
    caster = getattr(topo_ds, f"{kind}_s", None)
    if caster is None:
        caster = getattr(topo_ds, kind, None)
    if caster is None:
        raise AttributeError(f"OCP TopoDS has no {kind}_s or {kind} cast")
    return caster(shape)
