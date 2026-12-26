"""Programmatic editors for TreeGen recipes (branches, paint, shader graphs).

These helpers build ordinary TreeGen recipe sections so Python/AI scripts can
author the same data as the Studio editors without a browser. They are pure
Python (stdlib only); the headless runtime validates and bakes the result.
"""

from __future__ import annotations

import base64
import copy
import math
import zlib
from typing import Any, Iterable

PAINT_SIZE = 1024
PAINT_PIXELS = PAINT_SIZE * PAINT_SIZE
PAINT_LIMIT = 16
PAINT_BLENDS = ["Normal", "Multiply", "Screen", "Overlay"]

BRANCH_LIMIT = 96
POINT_LIMIT = 32


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _raw_deflate(data: bytes) -> bytes:
    compressor = zlib.compressobj(level=3, wbits=-15)
    return compressor.compress(data) + compressor.flush()


def _raw_inflate(data: bytes) -> bytes:
    return zlib.decompress(data, -15)


def _color_rgba(color: Any, alpha: int = 255) -> tuple[int, int, int, int]:
    if isinstance(color, str):
        text = color.strip().lstrip("#")
        if len(text) == 3:
            text = "".join(ch * 2 for ch in text)
        if len(text) == 6:
            try:
                return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16), alpha)
            except ValueError:
                pass
    if isinstance(color, (tuple, list)) and len(color) >= 3:
        values = [int(round(float(v))) for v in color[:3]]
        a = int(round(float(color[3]))) if len(color) > 3 else alpha
        return (max(0, min(255, values[0])), max(0, min(255, values[1])), max(0, min(255, values[2])), max(0, min(255, a)))
    return (0, 0, 0, alpha)


class BranchSketch:
    """Build/edit a TreeGen `branchSketch` (trunk and branch strokes)."""

    def __init__(self, sketch: dict[str, Any] | None = None):
        self._sketch: dict[str, Any] = {"branches": []}
        if sketch:
            self._load(sketch)

    @classmethod
    def from_recipe(cls, recipe: dict[str, Any] | None) -> "BranchSketch":
        data = (recipe or {}).get("branchSketch") if isinstance(recipe, dict) else None
        return cls(data if isinstance(data, dict) else None)

    def _load(self, sketch: dict[str, Any]) -> None:
        if not isinstance(sketch, dict):
            raise ValueError("Invalid branch sketch")
        clean: dict[str, Any] = {"branches": []}
        if sketch.get("trunk"):
            clean["trunk"] = self._stroke(sketch["trunk"], trunk=True)
        for row in sketch.get("branches") or []:
            branches = clean["branches"]
            if len(branches) >= BRANCH_LIMIT:
                raise ValueError("Invalid branch sketch: branch count")
            item = dict(row)
            item["path"] = list(item.get("path") or [])
            item["t"] = float(item.get("t", 1.0))
            branches.append(self._stroke(item, trunk=False, extra=item))
        self._sketch = clean

    @staticmethod
    def _stroke(row: dict[str, Any], *, trunk: bool, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        points = row.get("points")
        if not isinstance(points, (list, tuple)) or not (1 <= len(points) <= POINT_LIMIT):
            raise ValueError("Invalid branch sketch: point count")
        clean_points: list[list[float]] = []
        previous = [0.0, 0.0, 0.0]
        length = 0.0
        for point in points:
            if not isinstance(point, (list, tuple)) or len(point) != 3:
                raise ValueError("Invalid branch sketch: point")
            xyz = []
            for value in point:
                number = float(value)
                if not math.isfinite(number) or number < -4 or number > 4:
                    raise ValueError("Invalid branch sketch: coordinate")
                xyz.append(number)
            distance = math.dist(xyz, previous)
            if distance < 0.00001:
                continue
            length += distance
            previous = xyz
            clean_points.append(xyz)
        if not (0.002 <= length <= 10):
            raise ValueError("Invalid branch sketch: length")
        if trunk and not (clean_points and clean_points[0][1] > 0 and any(p[1] > 0.025 for p in clean_points)):
            raise ValueError("Invalid branch sketch: draw the trunk upwards")

        def number(key: str, default: float, low: float, high: float, *, whole: bool = False) -> float | int:
            value = row.get(key, default)
            number_value = float(value)
            if not math.isfinite(number_value) or number_value < low or number_value > high:
                raise ValueError(f"Invalid branch sketch: {key}")
            if whole:
                if int(number_value) != number_value:
                    raise ValueError(f"Invalid branch sketch: {key}")
                return int(number_value)
            return number_value

        result: dict[str, Any] = {
            "points": clean_points,
            "width": number("width", 1.0, 0.2, 3.0),
            "taper": number("taper", 0.06, 0.01, 0.8),
            "shoots": number("shoots", 0 if trunk else 6, 0.0, 16.0, whole=True),
            "reach": number("reach", 1.0, 0.2, 2.0),
            "foliage": number("foliage", 0 if trunk else 1.0, 0.0, 2.0),
            "variation": number("variation", 0, 0.0, 1000000.0, whole=True),
        }
        if extra is not None:
            branch_id = extra.get("id")
            parent = extra.get("parent", 0)
            path = extra.get("path") or []
            t_value = float(extra.get("t", 1.0))
            if not isinstance(branch_id, int) or isinstance(branch_id, bool) or branch_id < 1:
                raise ValueError("Invalid branch sketch: id")
            if not isinstance(parent, int) or isinstance(parent, bool) or parent < 0:
                raise ValueError("Invalid branch sketch: parent")
            if not isinstance(path, list) or len(path) > 12 or any(
                not isinstance(part, int) or isinstance(part, bool) or part < 0 or part > 65535 for part in path
            ):
                raise ValueError("Invalid branch sketch: attachment")
            if not math.isfinite(t_value) or t_value < 0 or t_value > 1:
                raise ValueError("Invalid branch sketch: attachment")
            result = {"id": branch_id, "parent": parent, "path": path, "t": t_value, **result}
        return result

    def trunk(
        self,
        points: Iterable[Iterable[float]],
        *,
        width: float = 1.0,
        taper: float = 0.025,
        shoots: int = 0,
        reach: float = 1.0,
        foliage: float = 0.0,
        variation: int = 0,
    ) -> "BranchSketch":
        row = {
            "points": [[float(c) for c in point] for point in points],
            "width": width,
            "taper": taper,
            "shoots": shoots,
            "reach": reach,
            "foliage": foliage,
            "variation": variation,
        }
        self._sketch["trunk"] = self._stroke(row, trunk=True)
        self._validate_links()
        return self

    def branch(
        self,
        *,
        parent: int = 0,
        t: float = 0.5,
        path: Iterable[int] = (),
        points: Iterable[Iterable[float]],
        id: int | None = None,
        width: float = 1.0,
        taper: float = 0.06,
        shoots: int = 6,
        reach: float = 1.0,
        foliage: float = 1.0,
        variation: int = 0,
    ) -> int:
        existing = self._sketch["branches"]
        if len(existing) >= BRANCH_LIMIT:
            raise ValueError("Invalid branch sketch: branch count")
        used = {0} | {int(row["id"]) for row in existing}
        if id is None:
            id = max(used) + 1
        if id in used:
            raise ValueError("Invalid branch sketch: duplicate id")
        if parent not in used:
            raise ValueError("Invalid branch sketch: missing parent")
        row = {
            "id": int(id),
            "parent": int(parent),
            "path": [int(part) for part in path],
            "t": float(t),
            "points": [[float(c) for c in point] for point in points],
            "width": width,
            "taper": taper,
            "shoots": shoots,
            "reach": reach,
            "foliage": foliage,
            "variation": variation,
        }
        existing.append(self._stroke(row, trunk=False, extra=row))
        return int(id)

    def update(self, branch_id: int, **changes: Any) -> "BranchSketch":
        if branch_id == 0:
            row = dict(self._sketch.get("trunk") or {})
            if not row:
                raise ValueError("Branch sketch has no trunk")
            row.update(changes)
            self._sketch["trunk"] = self._stroke(row, trunk=True)
            return self
        for index, row in enumerate(self._sketch["branches"]):
            if int(row.get("id")) == branch_id:
                merged = dict(row)
                merged.update(changes)
                self._sketch["branches"][index] = self._stroke(merged, trunk=False, extra=merged)
                return self
        raise ValueError(f"Branch not found: {branch_id}")

    def remove(self, branch_id: int) -> "BranchSketch":
        if branch_id == 0:
            self._sketch.pop("trunk", None)
            return self
        removed = {int(branch_id)}
        kept = []
        changed = True
        for row in self._sketch["branches"]:
            if int(row["id"]) in removed:
                changed = True
                continue
            if int(row.get("parent", 0)) in removed:
                removed.add(int(row["id"]))
                changed = True
                continue
            kept.append(row)
        if not changed and not kept:  # keep empty input valid
            pass
        self._sketch["branches"] = kept
        return self

    def _validate_links(self) -> None:
        ids = {0}
        for row in self._sketch["branches"]:
            if row["id"] in ids or row["parent"] not in ids:
                raise ValueError("Invalid branch sketch: missing parent, cycle or duplicate id")
            ids.add(row["id"])

    def to_dict(self) -> dict[str, Any]:
        return copy.deepcopy(self._sketch)

    def to_recipe(self) -> dict[str, Any]:
        if not self._sketch.get("trunk") and not self._sketch.get("branches"):
            return {}
        self._validate_links()
        return {"branchSketch": self.to_dict()}

    @property
    def trunk_stroke(self) -> dict[str, Any] | None:
        return self._sketch.get("trunk")

    @property
    def branches(self) -> list[dict[str, Any]]:
        return self._sketch["branches"]


class PaintLayer:
    """One 1024×1024 RGBA paint layer (2D texture or projected 3D layer)."""

    def __init__(
        self,
        target: str,
        name: str,
        *,
        visible: bool = True,
        opacity: float = 1.0,
        blend: int | str = 0,
        relief: float = 1.0,
    ):
        if target not in ("bark", "leaf"):
            raise ValueError("Paint target must be 'bark' or 'leaf'")
        if len(str(name)) > 64:
            raise ValueError("Paint layer name is too long")
        if isinstance(blend, str):
            if blend not in PAINT_BLENDS:
                raise ValueError(f"Unknown blend mode: {blend}")
            blend = PAINT_BLENDS.index(blend)
        if not (0 <= int(blend) <= 3):
            raise ValueError("Invalid blend mode")
        self.target = target
        self.name = str(name)
        self.visible = bool(visible)
        self.opacity = float(opacity)
        self.blend = int(blend)
        self.relief = float(relief)
        self.ink = bytearray(PAINT_PIXELS * 4)
        self.depth: bytes | None = None
        self.matrix: list[float] | None = None
        self.bias: float | None = None
        self.view: list[float] | None = None

    def _index(self, x: int, y: int) -> int:
        return ((int(y) % PAINT_SIZE) * PAINT_SIZE + (int(x) % PAINT_SIZE)) * 4

    def fill(self, color: Any, *, alpha: int = 255) -> "PaintLayer":
        rgba = _color_rgba(color, alpha)
        pixel = bytes(rgba)
        self.ink[:] = pixel * PAINT_PIXELS
        return self

    def clear(self) -> "PaintLayer":
        self.ink[:] = b"\x00" * len(self.ink)
        return self

    def rect(self, x: int, y: int, width: int, height: int, color: Any, *, alpha: int = 255) -> "PaintLayer":
        rgba = _color_rgba(color, alpha)
        r, g, b, a = rgba
        x0 = max(0, int(x))
        y0 = max(0, int(y))
        x1 = min(PAINT_SIZE, int(x + width))
        y1 = min(PAINT_SIZE, int(y + height))
        for yy in range(y0, y1):
            row = yy * PAINT_SIZE * 4
            for xx in range(x0, x1):
                idx = row + xx * 4
                self._blend_pixel(idx, r, g, b, a / 255.0)
        return self

    def _blend_pixel(self, index: int, red: int, green: int, blue: int, alpha: float) -> None:
        ink = self.ink
        existing = ink[index + 3] / 255.0
        out_a = alpha + existing * (1.0 - alpha)
        if out_a <= 0:
            return
        for offset, value in enumerate((red, green, blue)):
            base = ink[index + offset] / 255.0
            ink[index + offset] = int(round(255 * ((value / 255.0 * alpha + base * existing * (1.0 - alpha)) / out_a)))
        ink[index + 3] = int(round(out_a * 255))

    def dot(self, x: float, y: float, radius: float, color: Any, *, alpha: float = 1.0, hardness: float = 0.8) -> "PaintLayer":
        rgba = _color_rgba(color)
        r = max(0.5, float(radius))
        x0 = max(0, int(math.floor(x - r)))
        x1 = min(PAINT_SIZE, int(math.ceil(x + r)) + 1)
        y0 = max(0, int(math.floor(y - r)))
        y1 = min(PAINT_SIZE, int(math.ceil(y + r)) + 1)
        edge = _clamp(float(hardness), 0.0, 1.0)
        for yy in range(y0, y1):
            dy = yy + 0.5 - y
            for xx in range(x0, x1):
                dx = xx + 0.5 - x
                d = math.hypot(dx, dy) / r
                if d >= 1:
                    continue
                if d <= edge:
                    falloff = 1.0
                else:
                    t = (1.0 - d) / max(0.0001, 1.0 - edge)
                    falloff = t * t * (3.0 - 2.0 * t)
                a = _clamp(alpha * falloff) * (rgba[3] / 255.0)
                if a <= 0:
                    continue
                idx = (yy * PAINT_SIZE + xx) * 4
                self._blend_pixel(idx, rgba[0], rgba[1], rgba[2], a)
        return self

    def brush(
        self,
        points: Iterable[Iterable[float]],
        color: Any,
        *,
        radius: float = 28.0,
        alpha: float = 1.0,
        hardness: float = 0.8,
        step: float | None = None,
    ) -> "PaintLayer":
        path = [(float(p[0]), float(p[1])) for p in points]
        if not path:
            return self
        if len(path) == 1:
            return self.dot(path[0][0], path[0][1], radius, color, alpha=alpha, hardness=hardness)
        distance = max(1.0, float(step or max(1.0, radius * 0.28)))
        for (x0, y0), (x1, y1) in zip(path, path[1:]):
            length = math.hypot(x1 - x0, y1 - y0)
            count = max(1, int(math.ceil(length / distance)))
            for index in range(count + 1):
                t = index / count
                self.dot(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, radius, color, alpha=alpha, hardness=hardness)
        return self

    def erase(self, points: Iterable[Iterable[float]], *, radius: float = 28.0, alpha: float = 1.0) -> "PaintLayer":
        path = [(float(p[0]), float(p[1])) for p in points]
        if not path:
            return self
        distance = max(1.0, radius * 0.28)
        for (x0, y0), (x1, y1) in zip(path, path[1:] or path):
            if len(path) == 1:
                x1, y1 = x0, y0
            length = math.hypot(x1 - x0, y1 - y0)
            count = max(1, int(math.ceil(length / distance)))
            for step_index in range(count + 1):
                t = step_index / count if count else 0
                cx = x0 + (x1 - x0) * t
                cy = y0 + (y1 - y0) * t
                r = max(0.5, radius)
                for yy in range(max(0, int(cy - r)), min(PAINT_SIZE, int(cy + r) + 1)):
                    for xx in range(max(0, int(cx - r)), min(PAINT_SIZE, int(cx + r) + 1)):
                        if math.hypot(xx + 0.5 - cx, yy + 0.5 - cy) <= r:
                            idx = (yy * PAINT_SIZE + xx) * 4
                            self.ink[idx + 3] = max(0, int(self.ink[idx + 3] * (1.0 - _clamp(alpha))))
        return self

    def _pack(self) -> str:
        raw = bytes(self.ink)
        if self.depth is not None:
            raw += bytes(self.depth)
        return base64.b64encode(_raw_deflate(raw)).decode("ascii")

    def to_dict(self, *, texture: bool = True) -> dict[str, Any]:
        if not (0.0 <= self.opacity <= 1.0):
            raise ValueError("Paint opacity must be between 0 and 1")
        if not (0.0 <= self.relief <= 2.0):
            raise ValueError("Paint relief must be between 0 and 2")
        data = self._pack()
        if texture:
            return {
                "name": self.name,
                "target": self.target,
                "visible": self.visible,
                "opacity": self.opacity,
                "blend": self.blend,
                "relief": self.relief,
                "data": data,
            }
        if self.matrix is None or len(self.matrix) != 16 or self.bias is None:
            raise ValueError("Projection paint layer needs matrix (16 floats) and bias")
        if not (1 <= self.bias <= 128):
            raise ValueError("Projection paint bias must be between 1 and 128")
        layer = {
            "name": self.name,
            "target": self.target,
            "visible": self.visible,
            "opacity": self.opacity,
            "blend": self.blend,
            "matrix": [float(v) for v in self.matrix],
            "bias": float(self.bias),
            "data": data,
        }
        if self.view is not None:
            if len(self.view) != 6:
                raise ValueError("Projection view must contain 6 numbers")
            layer["view"] = [float(v) for v in self.view]
        return layer


class PaintSet:
    """Build/edit a TreeGen `paint` recipe section."""

    def __init__(self, paint: dict[str, Any] | None = None):
        self.textures: list[PaintLayer] = []
        self.layers: list[PaintLayer] = []
        self.optimized = False
        self.card_atlas: int | None = None
        if paint:
            self._load(paint)

    @classmethod
    def from_recipe(cls, recipe: dict[str, Any] | None) -> "PaintSet":
        data = (recipe or {}).get("paint") if isinstance(recipe, dict) else None
        return cls(data if isinstance(data, dict) else None)

    def _load(self, paint: dict[str, Any]) -> None:
        if not isinstance(paint, dict):
            raise ValueError("Invalid paint")
        if paint.get("version") != 1:
            raise ValueError("Invalid paint version")
        self.optimized = bool(paint.get("optimized"))
        if "cardAtlas" in paint:
            self.card_atlas = int(paint["cardAtlas"])
        for kind, rows in (("textures", paint.get("textures") or []), ("layers", paint.get("layers") or [])):
            if len(rows) > PAINT_LIMIT:
                raise ValueError("Invalid paint: too many layers")
            for row in rows:
                layer = PaintLayer(
                    str(row.get("target", "")),
                    str(row.get("name", "")),
                    visible=bool(row.get("visible", True)),
                    opacity=float(row.get("opacity", 1)),
                    blend=row.get("blend", 0),
                    relief=float(row.get("relief", 1)),
                )
                data = row.get("data")
                if isinstance(data, str):
                    try:
                        raw = _raw_inflate(base64.b64decode(data))
                    except Exception as exc:
                        raise ValueError("Invalid paint data") from exc
                    expected = (4 if kind == "textures" else 6) * PAINT_PIXELS
                    if len(raw) != expected:
                        raise ValueError("Invalid paint data length")
                    layer.ink[:] = raw[: PAINT_PIXELS * 4]
                    if kind == "layers":
                        layer.depth = raw[PAINT_PIXELS * 4 :]
                        layer.matrix = list(row.get("matrix") or [])
                        layer.bias = float(row.get("bias", 1))
                        layer.view = list(row["view"]) if row.get("view") else None
                if kind == "textures":
                    self.textures.append(layer)
                else:
                    self.layers.append(layer)

    def texture(
        self,
        target: str,
        name: str,
        *,
        fill: Any | None = None,
        color: Any | None = None,
        brush: Iterable[Iterable[float]] | None = None,
        brush_color: Any | None = None,
        radius: float = 28.0,
        alpha: float = 1.0,
        opacity: float = 1.0,
        visible: bool = True,
        blend: int | str = 0,
        relief: float = 1.0,
    ) -> PaintLayer:
        if len(self.textures) >= PAINT_LIMIT:
            raise ValueError("Paint supports at most 16 texture layers")
        layer = PaintLayer(target, name, visible=visible, opacity=opacity, blend=blend, relief=relief)
        base = fill if fill is not None else color
        if base is not None:
            layer.fill(base)
        if brush:
            layer.brush(brush, brush_color if brush_color is not None else fill or "#ffffff", radius=radius, alpha=alpha)
        self.textures.append(layer)
        return layer

    def projection(
        self,
        target: str,
        name: str,
        *,
        matrix: Iterable[float],
        bias: float,
        view: Iterable[float] | None = None,
        depth: bytes | bytearray | None = None,
        fill: Any | None = None,
        opacity: float = 1.0,
        visible: bool = True,
        blend: int | str = 0,
    ) -> PaintLayer:
        if len(self.layers) >= PAINT_LIMIT:
            raise ValueError("Paint supports at most 16 projected layers")
        layer = PaintLayer(target, name, visible=visible, opacity=opacity, blend=blend)
        layer.matrix = [float(v) for v in matrix]
        layer.bias = float(bias)
        layer.view = [float(v) for v in view] if view is not None else None
        layer.depth = bytes(depth) if depth is not None else b"\x00" * (PAINT_PIXELS * 2)
        if len(layer.depth) != PAINT_PIXELS * 2:
            raise ValueError("Projection depth must contain 2 bytes per pixel")
        if fill is not None:
            layer.fill(fill)
        self.layers.append(layer)
        return layer

    def remove(self, name: str) -> "PaintSet":
        self.textures = [layer for layer in self.textures if layer.name != name]
        self.layers = [layer for layer in self.layers if layer.name != name]
        return self

    def to_dict(self) -> dict[str, Any]:
        if not self.textures and not self.layers:
            return {}
        result: dict[str, Any] = {
            "version": 1,
            "optimized": self.optimized,
            "layers": [layer.to_dict(texture=False) for layer in self.layers],
        }
        if any(layer.target == "leaf" for layer in self.textures):
            result["cardAtlas"] = self.card_atlas or 2
        if self.textures:
            result["textures"] = [layer.to_dict(texture=True) for layer in self.textures]
        return result

    def to_recipe(self) -> dict[str, Any]:
        data = self.to_dict()
        return {"paint": data} if data else {}


class ShaderGraph:
    """Build/edit a TreeGen shader graph (`recipe.shader`)."""

    def __init__(self, graph: dict[str, Any] | str | None = None):
        self._graph: dict[str, Any] = {
            "version": 1,
            "name": "Untitled",
            "leaf": [{"id": "out", "type": "surface"}],
            "bark": [{"id": "out", "type": "surface"}],
            "vertex": [{"id": "out", "type": "vertex"}],
        }
        if isinstance(graph, str):
            preset = self.presets().get(graph)
            if preset is None:
                raise ValueError(f"Unknown shader preset: {graph}")
            self._graph = copy.deepcopy(preset)
        elif isinstance(graph, dict):
            self._graph = copy.deepcopy(graph)
            for stage in ("leaf", "bark", "vertex"):
                self._graph.setdefault(stage, [],)

    @staticmethod
    def schema() -> dict[str, Any]:
        from .vegetation import schema as get_schema

        return get_schema()

    @classmethod
    def presets(cls) -> dict[str, Any]:
        shader = cls.schema().get("shader") or {}
        presets = shader.get("presets") if isinstance(shader, dict) else {}
        return dict(presets) if isinstance(presets, dict) else {}

    @classmethod
    def nodes(cls) -> dict[str, Any]:
        shader = cls.schema().get("shader") or {}
        nodes = shader.get("nodes") if isinstance(shader, dict) else {}
        return dict(nodes) if isinstance(nodes, dict) else {}

    @classmethod
    def preset(cls, name: str) -> "ShaderGraph":
        return cls(name)

    def stage_nodes(self, stage: str) -> list[dict[str, Any]]:
        if stage not in ("leaf", "bark", "vertex"):
            raise ValueError("stage must be leaf, bark or vertex")
        return self._graph.setdefault(stage, [])

    def _find(self, stage: str, node_id: str) -> dict[str, Any] | None:
        return next((node for node in self.stage_nodes(stage) if node.get("id") == node_id), None)

    def add_node(
        self,
        stage: str,
        type: str,
        *,
        id: str | None = None,
        inputs: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        label: str | None = None,
    ) -> dict[str, Any]:
        nodes = self.stage_nodes(stage)
        if len(nodes) >= 40:
            raise ValueError("Maximum 40 nodes per stage")
        identifier = id or type
        if self._find(stage, identifier):
            raise ValueError(f"Duplicate node id: {identifier}")
        node: dict[str, Any] = {"id": identifier, "type": type}
        if inputs:
            node["inputs"] = dict(inputs)
        if params:
            node["params"] = dict(params)
        if label:
            node["label"] = label
        nodes.append(node)
        return node

    def connect(self, stage: str, node_id: str, port: str, source: str) -> "ShaderGraph":
        node = self._find(stage, node_id)
        if node is None:
            raise ValueError(f"Node not found: {node_id}")
        node.setdefault("inputs", {})[port] = source
        return self

    def disconnect(self, stage: str, node_id: str, port: str) -> "ShaderGraph":
        node = self._find(stage, node_id)
        if node is not None:
            inputs = node.get("inputs")
            if isinstance(inputs, dict):
                inputs.pop(port, None)
        return self

    def remove_node(self, stage: str, node_id: str) -> "ShaderGraph":
        self._graph[stage] = [node for node in self.stage_nodes(stage) if node.get("id") != node_id]
        return self

    def set_output(self, **values: Any) -> "ShaderGraph":
        output = dict(self._graph.get("output") or {})
        output.update(values)
        self._graph["output"] = output
        return self

    def set_name(self, name: str) -> "ShaderGraph":
        self._graph["name"] = name
        return self

    def to_dict(self) -> dict[str, Any]:
        return copy.deepcopy(self._graph)

    def to_recipe(self) -> dict[str, Any]:
        return {"shader": self.to_dict()}
