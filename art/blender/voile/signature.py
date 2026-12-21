"""The selected Voile v1 digest: mesh/empty transforms, topology, UVs and local nodes."""
import json
from hashlib import sha256
from struct import pack

from materials.check import _value, material, number, parameters

SCHEMA = "yueyue-model-semantics-v1"


def digest(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")
    return sha256(data).hexdigest()


def fingerprint(vertex_count, edges, faces):
    # Loose edges count. Endpoint orientation and edge-list order do not affect
    # vertex alignment. Faces retain index, loop start and winding: a match is
    # intentionally conservative so corner/UV indices can also be compared.
    edges = sorted(tuple(sorted(e)) for e in edges)
    h = sha256(b"Yueyue/indexed-topology/v1\0")
    h.update(pack("<II", vertex_count, len(edges)))
    for a, b in edges:
        h.update(pack("<II", a, b))
    face_count = 0
    for face in faces:
        face = tuple(face)
        h.update(pack(f"<{len(face) + 1}I", len(face), *face))
        face_count += 1
    h.update(pack("<I", face_count))
    return {"vertices": vertex_count, "edges": len(edges), "faces": face_count,
            "sha256": h.hexdigest()}


def topology(mesh):
    return fingerprint(len(mesh.vertices), (edge.vertices for edge in mesh.edges),
                       (polygon.vertices for polygon in mesh.polygons))


def measure(points):
    positions = [tuple(number(v) for v in point) for point in points]
    axes = list(zip(*positions))
    return {"positions": positions, "sha256": digest(positions),
            "bounds": [[min(axis) for axis in axes], [max(axis) for axis in axes]]
            if positions else None}


def weights(obj):
    names = [g.name for g in obj.vertex_groups]
    per_group = {name: [] for name in names}
    for v in obj.data.vertices:
        for entry in v.groups:
            per_group[names[entry.group]].append((v.index, number(entry.weight)))
    return {"order": names,
            "groups": {name: {"members": len(entries), "sha256": digest(entries)}
                       for name, entries in per_group.items()}}


def shading(obj):
    mesh = obj.data
    return {"slots": [(s.link, s.material.name_full if s.material else None)
                      for s in obj.material_slots],
            "face_material_sha256": digest([p.material_index for p in mesh.polygons]),
            "uv": {layer.name: {"loops": len(layer.uv),
                                "sha256": digest([_value(uv.vector) for uv in layer.uv]),
                                "active_render": layer.active_render}
                   for layer in mesh.uv_layers},
            "active_uv": mesh.uv_layers.active.name if mesh.uv_layers.active else None}


def modifiers(obj):
    return [{"name": mod.name, "type": mod.type,
             "params": parameters(mod, {"show_expanded", "is_active"})}
            for mod in obj.modifiers]


def _identity(obj):
    tag = obj.get("yueyue_id")
    if tag is None:
        return "name:" + obj.name_full
    if not isinstance(tag, str) or not tag.strip():
        raise ValueError(f"{obj.name_full}: yueyue_id must be a non-empty string")
    return "id:" + tag


def _matrix(value):
    return [tuple(map(number, row)) for row in value]


def capture(scene):
    """Detach a snapshot from RNA so it can survive opening another mainfile."""
    objects, shaders = {}, {}
    for obj in scene.objects:
        key = _identity(obj)
        if key in objects:
            raise ValueError(f"ambiguous object identity: {key}")
        record = {"object": {"name": obj.name_full, "type": obj.type,
                             "parent": _identity(obj.parent) if obj.parent else None,
                             "parent_type": obj.parent_type, "parent_bone": obj.parent_bone,
                             "matrix_basis": _matrix(obj.matrix_basis),
                             "matrix_world": _matrix(obj.matrix_world),
                             "hide_render": obj.hide_render, "hide_viewport": obj.hide_viewport,
                             "visible_in_view_layer": {layer.name: obj.visible_get(view_layer=layer)
                                                       for layer in scene.view_layers},
                             "collections": sorted(c.name_full for c in obj.users_collection)},
                  "modifiers": modifiers(obj)}
        if obj.type == "MESH":
            mesh = obj.data
            record["mesh"] = {"topology": topology(mesh),
                              "geometry": measure(v.co for v in mesh.vertices),
                              "shading": shading(obj), "weights": weights(obj)}
            for slot in obj.material_slots:
                mat = slot.material
                if mat is not None and mat.name_full not in shaders:
                    shaders[mat.name_full] = material(mat)
        assert obj.type in {"MESH", "EMPTY"}, obj.name
        objects[key] = record
    return {"objects": objects, "materials": shaders}


def _object_summary(record):
    result = {**record["object"],
              "modifiers": [{"name": m["name"], "type": m["type"],
                             "params_sha256": digest(m["params"])} for m in record["modifiers"]]}
    if "mesh" in record:
        mesh = record["mesh"]
        result["mesh"] = {"topology": mesh["topology"],
                          "bounds": mesh["geometry"]["bounds"],
                          "positions_sha256": mesh["geometry"]["sha256"],
                          **mesh["shading"], "groups": mesh["weights"]["order"],
                          "weights_sha256": digest(mesh["weights"])}
    return result


def _material_summary(material):
    return {"nodes": len(material["nodes"]), "links": len(material["links"]),
            "sha256": digest(material)}


def summarize(snapshot):
    """Compact, JSON-compatible inspect output; indexed positions never leave memory."""
    return {"schema": SCHEMA,
            "objects": {k: _object_summary(v) for k, v in sorted(snapshot["objects"].items())},
            "materials": {k: _material_summary(v) for k, v in sorted(snapshot["materials"].items())}}


def semantic_hash(scene):
    return digest(summarize(capture(scene)))
