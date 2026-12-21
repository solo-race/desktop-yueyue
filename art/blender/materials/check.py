"""Record shader nodes, socket values and named targets for garment checks."""
import math


def number(value):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("non-finite authored value")
    return round(value, 6) or 0.0  # normalize signed zero and float32 noise


def _value(v):
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return number(v)
    if isinstance(v, set):  # RNA enum-flag set
        return sorted(v)
    return tuple(_value(item) for item in v)  # RNA numeric arrays / matrices


def _id(v):
    if v is None:
        return None
    return {"type": v.bl_rna.identifier, "name": v.name_full}


def parameters(block, skip=()):
    """Scalar/array settings and named datablock targets, never memory addresses."""
    out = {}
    for p in block.bl_rna.properties:
        k = p.identifier
        if p.is_readonly or k in skip or k in {"name", "rna_type"}:
            continue
        if p.type in {"BOOLEAN", "INT", "FLOAT", "STRING", "ENUM"}:
            out[k] = _value(getattr(block, k))
        elif p.type == "POINTER":
            v = getattr(block, k)
            if v is not None and hasattr(v, "name_full"):
                out[k] = _id(v)
    return out


_NODE_UI = {"location", "location_absolute", "width", "height", "select", "show_options",
            "show_preview", "show_texture", "hide", "label", "color", "use_custom_color",
            "color_tag", "warning_propagation", "parent", "dimensions"}


def _defaults(sockets):
    result = {}
    for s in sockets:
        if not hasattr(s, "default_value"):
            continue
        v = s.default_value
        result[s.identifier] = _id(v) if hasattr(v, "name_full") else _value(v)
    return result


def material(mat):
    description = {"color": _value(mat.diffuse_color), "roughness": number(mat.roughness),
                   "metallic": number(mat.metallic), "nodes": {}, "links": []}
    tree = mat.node_tree
    if tree is None:
        return description
    for node in tree.nodes:
        state = {"type": node.bl_idname, "params": parameters(node, _NODE_UI),
                 "inputs": _defaults(node.inputs), "outputs": _defaults(node.outputs)}
        if hasattr(node, "color_ramp"):
            ramp = node.color_ramp
            state["ramp"] = {"interpolation": ramp.interpolation, "color_mode": ramp.color_mode,
                             "hue": ramp.hue_interpolation,
                             "stops": [(number(e.position), _value(e.color)) for e in ramp.elements]}
        description["nodes"][node.name] = state
    description["links"] = sorted((l.from_node.name, l.from_socket.identifier,
                                   l.to_node.name, l.to_socket.identifier, l.is_muted)
                                  for l in tree.links)
    return description
