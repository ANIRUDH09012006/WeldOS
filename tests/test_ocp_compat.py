"""Tests for the naming variants used by OpenCascade Python bindings."""
import pytest

from cad.ocp_compat import cast_shape


def test_cast_shape_uses_cadquery_ocp_suffix_name():
    class TopoDS:
        @staticmethod
        def Edge_s(shape):
            return ("edge", shape)

    assert cast_shape(TopoDS, "shape", "Edge") == ("edge", "shape")


def test_cast_shape_falls_back_to_pythonocc_name():
    class TopoDS:
        @staticmethod
        def Face(shape):
            return ("face", shape)

    assert cast_shape(TopoDS, "shape", "Face") == ("face", "shape")


def test_cast_shape_rejects_unknown_kind():
    with pytest.raises(ValueError, match="Unsupported TopoDS kind"):
        cast_shape(object(), "shape", "Wire")
