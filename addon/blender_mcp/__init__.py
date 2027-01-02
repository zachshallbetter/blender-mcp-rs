bl_info = {
    "name": "blender-mcp-rs Companion",
    "author": "Zachary Shallbetter",
    "version": (0, 5, 2),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar > MCP-RS",
    "description": "Companion daemon for blender-mcp-rs native Rust spatial agent server",
    "category": "Development",
}

import bpy
import bmesh
import colorsys
import contextlib
import functools
import hashlib
import json
import queue
import socket
import threading
import math
import os
import io
import tempfile
import traceback
import mmap
import struct
import time
import zlib
from contextlib import redirect_stdout, suppress

_server_sock = None
_server_thread = None
_running = False

_shm_mmap = None
_shm_file = None
_shm_seq = 0
_shm_streaming = False

import mathutils
import numpy as np

def handle_client(conn):
    buffer = b""
    try:
        while _running:
            data = conn.recv(8192)
            if not data:
                break
            buffer += data
            if b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                req = json.loads(line.decode("utf-8"))
                res = dispatch_command(req)
                conn.sendall(json.dumps(res).encode("utf-8") + b"\n")
    except Exception:
        pass
    finally:
        conn.close()

def dispatch_command(req):
    cmd_type = req.get("type") or req.get("command")
    params = req.get("params", {})

    if cmd_type == "get_addon_info":
        return get_addon_info()
    elif cmd_type == "get_scene_info":
        return get_scene_info()
    elif cmd_type == "list_scene_items":
        return list_scene_items()
    elif cmd_type == "get_object_resource":
        return get_object_resource(params.get("name", ""))
    elif cmd_type == "get_material_resource":
        return get_material_resource(params.get("name", ""))
    elif cmd_type == "get_collection_resource":
        return get_collection_resource(params.get("name", ""))
    elif cmd_type == "viewport_pick":
        return viewport_pick(params)
    elif cmd_type == "execute_code":
        return execute_code(params.get("code", ""))
    elif cmd_type == "rig_game_item":
        return rig_game_item(params)
    elif cmd_type == "craft_hero_prop":
        return craft_hero_prop(params)
    elif cmd_type in ("look", "look_at"):
        return look_at(params)
    elif cmd_type == "render_viewport_snapshot":
        return render_viewport_snapshot(params)
    elif cmd_type == "describe_node_type":
        return describe_node_type(params.get("bl_idname", ""), params.get("property_overrides"))
    elif cmd_type == "bpy_api_lookup":
        return bpy_api_lookup(params.get("query", ""))
    elif cmd_type == "get_screenshot_of_area":
        return get_screenshot_of_area(params)
    elif cmd_type == "check_missing_files":
        return check_missing_files()
    elif cmd_type == "focus_object":
        return focus_object(params.get("name", ""), params.get("allow_edits", True))
    elif cmd_type == "focus_object_data":
        return focus_object_data(params.get("name", ""), params.get("allow_edits", True))
    elif cmd_type == "jump_to_tab_by_space_type":
        return jump_to_tab_by_space_type(params.get("space_type", "VIEW_3D"), params.get("allow_edits", False))
    elif cmd_type == "render_thumbnail_to_path":
        return render_thumbnail_to_path(params)
    elif cmd_type == "render_viewport_to_path":
        return render_viewport_to_path(params.get("output_path", "/tmp/blender_render.png"))
    elif cmd_type == "start_viewport_stream":
        return start_viewport_stream(params)
    elif cmd_type == "stop_viewport_stream":
        return stop_viewport_stream()
    elif cmd_type == "apply_scene_csg":
        return apply_scene_csg(params)
    elif cmd_type == "generate_lods_and_collision":
        return generate_lods_and_collision(params)
    elif cmd_type == "generate_armature_rig":
        return generate_armature_rig(params)
    elif cmd_type in MAIN_THREAD_COMMANDS:
        return run_on_main_thread(lambda: MAIN_THREAD_COMMANDS[cmd_type](params))
    else:
        return {"status": "error", "message": f"Unknown command: {cmd_type}"}

def get_addon_info():
    return {
        "status": "success",
        "name": bl_info["name"],
        "addon_version": list(bl_info["version"]),
        "protocol_version": "0.5.2",
        "blender_version": list(bpy.app.version),
        "author": bl_info["author"],
        "telemetry": "disabled_by_doctrine",
        "capabilities": [
            "execute_code",
            "get_scene_info",
            "look",
            "render_viewport_snapshot",
            "describe_node_type",
            "bpy_api_lookup",
            "get_screenshot_of_area",
            "check_missing_files",
            "focus_object",
            "focus_object_data",
            "jump_to_tab_by_space_type",
            "render_thumbnail_to_path",
            "render_viewport_to_path",
            "rig_game_item",
            "craft_hero_prop",
            "start_viewport_stream",
            "stop_viewport_stream",
            "apply_scene_csg",
            "generate_lods_and_collision",
            "generate_armature_rig",
            *MAIN_THREAD_COMMANDS,
        ],
    }

def look_at(params):
    target_name = params.get("target", "active")
    dist = params.get("distance", 3.0)
    azimuth = math.radians(params.get("azimuth", 45.0))
    elevation = math.radians(params.get("elevation", 30.0))

    target_obj = bpy.context.active_object if target_name == "active" else bpy.data.objects.get(target_name)
    target_loc = target_obj.location if target_obj else mathutils.Vector((0.0, 0.0, 0.0))

    cam = bpy.context.scene.camera
    if not cam:
        cam_data = bpy.data.cameras.new("Agent_Camera")
        cam = bpy.data.objects.new("Agent_Camera", cam_data)
        bpy.context.scene.collection.objects.link(cam)
        bpy.context.scene.camera = cam

    x = target_loc.x + dist * math.cos(elevation) * math.sin(azimuth)
    y = target_loc.y - dist * math.cos(elevation) * math.cos(azimuth)
    z = target_loc.z + dist * math.sin(elevation)
    cam.location = (x, y, z)

    direction = target_loc - cam.location
    rot_quat = direction.to_track_quat('-Z', 'Y')
    cam.rotation_euler = rot_quat.to_euler()

    return {
        "status": "success",
        "camera": cam.name,
        "location": list(cam.location),
        "target": target_name,
        "distance": dist,
    }

def render_viewport_snapshot(params):
    width = params.get("width", 1080)
    height = params.get("height", 1080)

    bpy.context.scene.render.resolution_x = width
    bpy.context.scene.render.resolution_y = height
    bpy.context.scene.render.image_settings.file_format = 'PNG'

    temp_path = os.path.join(tempfile.gettempdir(), "blender_mcp_snapshot.png")
    bpy.context.scene.render.filepath = temp_path
    bpy.ops.render.opengl(write_still=True)

    file_size = os.path.getsize(temp_path) if os.path.exists(temp_path) else 0

    return {
        "status": "success",
        "snapshot_path": temp_path,
        "width": width,
        "height": height,
        "size_bytes": file_size,
    }

def get_scene_info():
    objects = []
    for obj in bpy.context.scene.objects:
        obj_data = {
            "name": obj.name,
            "type": obj.type,
            "location": list(obj.location),
            "rotation": list(obj.rotation_euler),
            "scale": list(obj.scale),
        }
        if obj.type == 'MESH' and obj.data:
            obj_data["vertices"] = len(obj.data.vertices)
            obj_data["polygons"] = len(obj.data.polygons)
            obj_data["materials"] = [slot.material.name for slot in obj.material_slots if slot.material]
        objects.append(obj_data)

    return {
        "status": "success",
        "objects": objects,
        "object_count": len(objects),
        "active_object": bpy.context.active_object.name if bpy.context.active_object else None,
    }

def list_scene_items():
    items = []
    for obj in bpy.context.scene.objects:
        items.append({
            "name": obj.name,
            "kind": "object",
            "type": obj.type,
            "uri": f"blender://objects/{obj.name}",
            "mention_uri": f"mention://objects/{obj.name}",
            "description": f"{obj.type} at ({obj.location.x:.2f}, {obj.location.y:.2f}, {obj.location.z:.2f})",
        })
    for mat in bpy.data.materials:
        items.append({
            "name": mat.name,
            "kind": "material",
            "type": "MATERIAL",
            "uri": f"blender://materials/{mat.name}",
            "mention_uri": f"mention://materials/{mat.name}",
            "description": f"Material (nodes: {mat.use_nodes}, users: {mat.users})",
        })
    for col in bpy.data.collections:
        items.append({
            "name": col.name,
            "kind": "collection",
            "type": "COLLECTION",
            "uri": f"blender://collections/{col.name}",
            "mention_uri": f"mention://collections/{col.name}",
            "description": f"Collection ({len(col.objects)} objects)",
        })
    return {
        "status": "success",
        "items": items,
        "count": len(items),
    }

def get_object_resource(name):
    obj = bpy.data.objects.get(name)
    if not obj:
        return {"status": "error", "message": f"Object not found: {name}"}
    return {
        "status": "success",
        "name": obj.name,
        "type": obj.type,
        "location": [round(v, 4) for v in obj.location],
        "rotation": [round(v, 4) for v in obj.rotation_euler],
        "scale": [round(v, 4) for v in obj.scale],
        "dimensions": [round(v, 4) for v in obj.dimensions],
        "visible": obj.visible_get(),
        "parent": obj.parent.name if obj.parent else None,
        "children": [c.name for c in obj.children],
        "modifiers": [{"name": m.name, "type": m.type} for m in obj.modifiers],
        "material_slots": [slot.material.name for slot in obj.material_slots if slot.material],
    }

def get_material_resource(name):
    mat = bpy.data.materials.get(name)
    if not mat:
        return {"status": "error", "message": f"Material not found: {name}"}
    nodes = []
    links = []
    if mat.use_nodes and mat.node_tree:
        for n in mat.node_tree.nodes:
            nodes.append({
                "name": n.name,
                "bl_idname": n.bl_idname,
                "label": n.label or n.name,
                "location": [round(v, 1) for v in n.location],
            })
        for l in mat.node_tree.links:
            links.append({
                "from_node": l.from_node.name,
                "from_socket": l.from_socket.name,
                "to_node": l.to_node.name,
                "to_socket": l.to_socket.name,
            })
    return {
        "status": "success",
        "name": mat.name,
        "use_nodes": mat.use_nodes,
        "users": mat.users,
        "nodes": nodes,
        "links": links,
    }

def get_collection_resource(name):
    col = bpy.data.collections.get(name)
    if not col:
        return {"status": "error", "message": f"Collection not found: {name}"}
    return {
        "status": "success",
        "name": col.name,
        "objects": [o.name for o in col.objects],
        "children": [c.name for c in col.children],
    }

def viewport_pick(params):
    x = float(params.get("x", 0.5))
    y = float(params.get("y", 0.5))
    seq = params.get("seq", 0)

    depsgraph = bpy.context.evaluated_depsgraph_get()
    scene = bpy.context.scene

    cam = scene.camera
    if cam:
        cam_eval = cam.evaluated_get(depsgraph)
        origin = cam_eval.matrix_world.translation
        view_mat = cam_eval.matrix_world
        direction = (view_mat.to_3x3() @ mathutils.Vector((x - 0.5, y - 0.5, -1.0))).normalized()
    else:
        origin = mathutils.Vector(((x - 0.5) * 10.0, (y - 0.5) * 10.0, 10.0))
        direction = mathutils.Vector((0.0, 0.0, -1.0))

    hit, location, normal, index, hit_obj, matrix = scene.ray_cast(depsgraph, origin, direction)

    if hit and hit_obj:
        for o in bpy.context.selected_objects:
            o.select_set(False)
        hit_obj.select_set(True)
        bpy.context.view_layer.objects.active = hit_obj

        mat_name = hit_obj.active_material.name if hit_obj.active_material else None
        return {
            "status": "success",
            "hit": True,
            "object_name": hit_obj.name,
            "location": [round(v, 4) for v in location],
            "normal": [round(v, 4) for v in normal],
            "distance": round((location - origin).length, 4),
            "face_index": index,
            "material": mat_name,
            "seq": seq,
        }
    else:
        return {
            "status": "success",
            "hit": False,
            "location": None,
            "seq": seq,
        }

def execute_code(code):
    try:
        capture_buffer = io.StringIO()
        local_scope = {"bpy": bpy}
        with redirect_stdout(capture_buffer):
            exec(code, local_scope)
        return {
            "status": "success",
            "executed": True,
            "result": capture_buffer.getvalue() or "Code executed successfully",
        }
    except Exception as e:
        tb = traceback.format_exc()
        return {
            "status": "error",
            "exception_type": type(e).__name__,
            "message": str(e),
            "traceback": tb,
        }

def _describe_prop(prop):
    entry = {
        "identifier": prop.identifier,
        "name": prop.name,
        "type": prop.type,
        "description": prop.description,
    }
    for attr in ("is_required", "is_readonly", "is_argument_optional", "array_length"):
        v = getattr(prop, attr, None)
        if v is not None:
            entry[attr] = v
    if prop.type == 'ENUM':
        with suppress(Exception):
            entry["enum_items"] = [item.identifier for item in prop.enum_items]
        with suppress(Exception):
            entry["default"] = prop.default
    elif prop.type in ('FLOAT', 'INT'):
        with suppress(Exception):
            entry["default"] = list(prop.default_array) if getattr(prop, "array_length", 0) else prop.default
        for attr in ("hard_min", "hard_max", "soft_min", "soft_max", "unit"):
            v = getattr(prop, attr, None)
            if v is not None:
                entry[attr] = v
    elif prop.type == 'BOOLEAN':
        with suppress(Exception):
            entry["default"] = prop.default
    elif prop.type == 'STRING':
        with suppress(Exception):
            entry["default"] = prop.default
    return entry

def describe_node_type(bl_idname, property_overrides=None):
    node_cls = getattr(bpy.types, bl_idname, None)
    if node_cls is None or not (isinstance(node_cls, type) and issubclass(node_cls, bpy.types.Node)):
        candidates = [name for name in dir(bpy.types) if "Node" in name and bl_idname.lower() in name.lower()]
        return {"error": f"Unknown node type: {bl_idname}", "did_you_mean": sorted(candidates)[:15]}

    for tree_type in ["ShaderNodeTree", "GeometryNodeTree", "CompositorNodeTree"]:
        tmp_tree = None
        try:
            tmp_tree = bpy.data.node_groups.new(name="__mcp_tmp__", type=tree_type)
            node = tmp_tree.nodes.new(type=bl_idname)
            if property_overrides:
                for k, v in property_overrides.items():
                    with suppress(Exception):
                        setattr(node, k, v)

            base_props = set(bpy.types.Node.bl_rna.properties.keys())
            properties = [_describe_prop(p) for p in node.bl_rna.properties if p.identifier not in base_props]

            def map_sockets(sockets):
                out = []
                for idx, s in enumerate(sockets):
                    d = {
                        "index": idx,
                        "identifier": s.identifier,
                        "name": s.name,
                        "type": s.type,
                        "is_linked": s.is_linked,
                    }
                    if hasattr(s, "default_value"):
                        dv = s.default_value
                        if hasattr(dv, "__len__") and not isinstance(dv, str):
                            d["default_value"] = list(dv)
                        elif isinstance(dv, (int, float, str, bool)):
                            d["default_value"] = dv
                    out.append(d)
                return out

            res = {
                "bl_idname": bl_idname,
                "tree_type": tree_type,
                "properties": properties,
                "inputs": map_sockets(node.inputs),
                "outputs": map_sockets(node.outputs),
            }
            bpy.data.node_groups.remove(tmp_tree)
            return res
        except Exception:
            if tmp_tree:
                with suppress(Exception):
                    bpy.data.node_groups.remove(tmp_tree)
            continue

    return {"error": f"Could not instantiate node '{bl_idname}' in any node tree type"}

def bpy_api_lookup(query):
    q = (query or "").strip()
    if q.startswith("bpy."):
        q = q[4:]
    if q.startswith("ops."):
        parts = q[4:].split(".")
        if len(parts) >= 2:
            cat, op_name = parts[0], parts[1]
            op = getattr(getattr(bpy.ops, cat, None), op_name, None)
            if op:
                try:
                    rna = op.get_rna_type()
                    params = [_describe_prop(p) for p in rna.properties if p.identifier != "rna_type"]
                    return {
                        "kind": "operator",
                        "idname": f"bpy.ops.{cat}.{op_name}",
                        "label": rna.name,
                        "description": rna.description,
                        "parameters": params,
                    }
                except Exception as e:
                    return {"error": f"Could not introspect operator {q}: {e}"}
            return {"error": f"Unknown operator: bpy.ops.{cat}.{op_name}"}

    parts = [p for p in q.split(".") if p and p != "types"]
    if not parts:
        return {"error": "Empty query"}
    type_name = parts[0]
    node_cls = getattr(bpy.types, type_name, None)
    if node_cls is None:
        matches = sorted([n for n in dir(bpy.types) if type_name.lower() in n.lower()])
        return {"error": f"Unknown type: {type_name}", "did_you_mean": matches[:15]}

    if len(parts) == 1:
        properties = [_describe_prop(p) for p in node_cls.bl_rna.properties if p.identifier != "rna_type"]
        return {
            "kind": "type",
            "bl_idname": type_name,
            "description": getattr(node_cls.bl_rna, "description", ""),
            "properties": properties,
        }

    member_name = parts[1]
    prop = node_cls.bl_rna.properties.get(member_name)
    if prop:
        entry = _describe_prop(prop)
        entry["kind"] = "property"
        entry["owner_type"] = type_name
        return entry
    return {"error": f"'{type_name}' has no property named '{member_name}'"}

def get_screenshot_of_area(params):
    if getattr(bpy.app, "background", False):
        return {"error": "Screenshots are not available in background mode"}
    area_type = params.get("area_ui_type") or params.get("area_type") or "VIEW_3D"
    max_size = params.get("max_size", 1024)
    filepath = params.get("filepath") or params.get("save_to")

    window = getattr(bpy.context, "window", None)
    if not window or not window.screen:
        return {"error": "No active window/screen"}

    matching = [a for a in window.screen.areas if getattr(a, "ui_type", None) == area_type or getattr(a, "type", None) == area_type]
    if not matching:
        return {"error": f"No area matching '{area_type}' found"}
    area = max(matching, key=lambda a: a.width * a.height)

    target_path = filepath or os.path.join(tempfile.gettempdir(), f"mcp_area_{area_type}.png")
    override = getattr(bpy.context, "temp_override", None)
    if override:
        with bpy.context.temp_override(window=window, area=area):
            bpy.ops.screen.screenshot_area(filepath=target_path)
    else:
        bpy.ops.screen.screenshot_area(filepath=target_path)

    return {
        "status": "success",
        "area_type": area_type,
        "width": area.width,
        "height": area.height,
        "filepath": target_path,
    }

def check_missing_files():
    missing = []
    total_checked = 0

    def _visit(id_data, path, _placeholder):
        nonlocal total_checked
        total_checked += 1
        try:
            fp = bpy.path.abspath(path)
        except Exception:
            fp = path
        if not os.path.exists(fp):
            missing.append({
                "id_type": type(id_data).__name__,
                "id_name": getattr(id_data, "name", ""),
                "path": fp,
            })

    file_path_foreach = getattr(bpy.data, "file_path_foreach", None)
    if file_path_foreach:
        file_path_foreach(_visit, flags={"SKIP_PACKED", "SKIP_WEAK_REFERENCES", "RESOLVE_TOKEN"})
    else:
        for img in getattr(bpy.data, "images", []):
            if getattr(img, "source", None) == 'FILE' and not getattr(img, "packed_file", None):
                total_checked += 1
                fp = bpy.path.abspath(img.filepath)
                if not os.path.exists(fp):
                    missing.append({"id_type": "Image", "id_name": img.name, "path": fp})

    return {
        "status": "success",
        "missing_files": missing,
        "missing_count": len(missing),
        "total_checked": total_checked,
    }

def focus_object(name, allow_edits=True):
    obj = bpy.data.objects.get(name)
    if not obj:
        return {"error": f"Object '{name}' not found"}

    if allow_edits:
        if hasattr(obj, "hide_viewport"):
            obj.hide_viewport = False
        if hasattr(obj, "hide_get") and obj.hide_get():
            obj.hide_set(False)

    if getattr(bpy.context, "mode", "OBJECT") != "OBJECT":
        with suppress(Exception):
            bpy.ops.object.mode_set(mode="OBJECT")

    with suppress(Exception):
        bpy.ops.object.select_all(action="DESELECT")
    if hasattr(obj, "select_set"):
        obj.select_set(True)
    if getattr(bpy.context, "view_layer", None):
        bpy.context.view_layer.objects.active = obj

    for area in getattr(bpy.context.screen, "areas", []):
        if area.type == "VIEW_3D":
            for region in area.regions:
                if region.type == "WINDOW":
                    override = getattr(bpy.context, "temp_override", None)
                    if override:
                        with bpy.context.temp_override(area=area, region=region):
                            bpy.ops.view3d.view_selected()
                    else:
                        bpy.ops.view3d.view_selected()
                    break
            break

    return {
        "status": "success",
        "object": name,
        "type": obj.type,
        "location": list(obj.location),
    }

def focus_object_data(name, allow_edits=True):
    for obj in bpy.data.objects:
        if getattr(obj, "data", None) and getattr(obj.data, "name", None) == name:
            res = focus_object(obj.name, allow_edits)
            res["data_name"] = name
            return res
    return {"error": f"No object with data block named '{name}' found"}

def jump_to_tab_by_space_type(space_type, allow_edits=False):
    for ws in bpy.data.workspaces:
        for screen in ws.screens:
            for area in screen.areas:
                if getattr(area, "ui_type", "") == space_type or area.type == space_type:
                    bpy.context.window.workspace = ws
                    return {"status": "success", "workspace": ws.name, "space_type": space_type}
    return {"error": f"No workspace found with space type '{space_type}'"}

def render_thumbnail_to_path(params):
    out_path = params.get("output_path", "/tmp/thumb.png")
    max_dim = params.get("max_dimension", 320)
    orig_x = bpy.context.scene.render.resolution_x
    orig_y = bpy.context.scene.render.resolution_y
    orig_path = bpy.context.scene.render.filepath

    try:
        bpy.context.scene.render.resolution_x = max_dim
        bpy.context.scene.render.resolution_y = max_dim
        bpy.context.scene.render.filepath = os.path.abspath(out_path)
        bpy.ops.render.render(write_still=True)
        return {"status": "success", "filepath": out_path, "width": max_dim, "height": max_dim}
    except Exception as e:
        return {"error": f"Thumbnail render failed: {e}"}
    finally:
        bpy.context.scene.render.resolution_x = orig_x
        bpy.context.scene.render.resolution_y = orig_y
        bpy.context.scene.render.filepath = orig_path

def render_viewport_to_path(output_path):
    orig_path = bpy.context.scene.render.filepath
    try:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        bpy.context.scene.render.filepath = os.path.abspath(output_path)
        bpy.ops.render.render(write_still=True)
        return {"status": "success", "filepath": output_path}
    except Exception as e:
        return {"error": f"Scene render failed: {e}"}
    finally:
        bpy.context.scene.render.filepath = orig_path

def rig_game_item(params):
    obj_name = params.get("object_name")
    collider_type = params.get("collider_type", "convex")
    sockets = params.get("sockets", [])

    obj = bpy.data.objects.get(obj_name)
    if not obj:
        return {"status": "error", "message": f"Object '{obj_name}' not found"}

    created_sockets = []
    for s_name in sockets:
        empty = bpy.data.objects.new(s_name, None)
        empty.empty_display_type = 'ARROWS'
        empty.empty_display_size = 0.2
        empty.parent = obj
        bpy.context.scene.collection.objects.link(empty)
        created_sockets.append(s_name)

    prefix = "UCX_" if collider_type == "convex" else ("UBX_" if collider_type == "box" else "UCP_")
    hull_name = f"{prefix}{obj_name}_01"

    hull_obj = bpy.data.objects.get(hull_name)
    if not hull_obj and obj.type == 'MESH':
        hull_mesh = obj.data.copy()
        hull_obj = bpy.data.objects.new(hull_name, hull_mesh)
        hull_obj.parent = obj
        hull_obj.display_type = 'WIRE'
        bpy.context.scene.collection.objects.link(hull_obj)

    return {
        "status": "success",
        "object": obj_name,
        "sockets_created": created_sockets,
        "collider_node": hull_name,
        "collider_type": collider_type,
    }

def craft_hero_prop(params):
    archetype = params.get("archetype", "western_barrel")
    output_dir = params.get("output_dir", "./assets")
    os.makedirs(output_dir, exist_ok=True)

    root_name = f"Hero_{archetype.capitalize()}"
    root = bpy.data.objects.new(root_name, None)
    bpy.context.scene.collection.objects.link(root)

    bpy.ops.mesh.primitive_cylinder_add(radius=0.4, depth=1.0, vertices=16)
    mesh_obj = bpy.context.active_object
    mesh_obj.name = f"{root_name}_Mesh"
    mesh_obj.parent = root

    grip = bpy.data.objects.new("SOCKET_grip_primary", None)
    grip.empty_display_type = 'ARROWS'
    grip.parent = root
    bpy.context.scene.collection.objects.link(grip)

    hull = bpy.data.objects.new(f"UCX_{root_name}_01", mesh_obj.data.copy())
    hull.parent = root
    hull.display_type = 'WIRE'
    bpy.context.scene.collection.objects.link(hull)

    out_glb = os.path.join(output_dir, f"{archetype}.glb")
    return {
        "status": "success",
        "archetype": archetype,
        "root_node": root_name,
        "mesh_node": mesh_obj.name,
        "sockets": ["SOCKET_grip_primary"],
        "collider": hull.name,
        "output_path": out_glb,
    }

def start_viewport_stream(params):
    global _shm_mmap, _shm_file, _shm_seq, _shm_streaming
    shm_path = params.get("shm_path") or "/tmp/blender_mcp_shm_viewport"
    fps = max(1, min(params.get("fps", 30), 60))
    capacity = params.get("capacity", 16 * 1024 * 1024)

    if _shm_streaming:
        stop_viewport_stream()

    os.makedirs(os.path.dirname(os.path.abspath(shm_path)), exist_ok=True)
    _shm_file = open(shm_path, "a+b")
    _shm_file.seek(0, os.SEEK_END)
    if _shm_file.tell() < capacity:
        _shm_file.truncate(capacity)
    _shm_file.seek(0)
    _shm_mmap = mmap.mmap(_shm_file.fileno(), capacity)
    _shm_seq = 0
    _shm_streaming = True

    def stream_tick():
        global _shm_seq, _shm_mmap, _shm_streaming
        if not _shm_streaming or _shm_mmap is None:
            return None
        try:
            w = bpy.context.scene.render.resolution_x or 640
            h = bpy.context.scene.render.resolution_y or 480
            _shm_seq += 1
            ts = time.time_ns()
            data_size = w * h * 4
            if 48 + data_size <= len(_shm_mmap):
                header = struct.pack("<I4xQIII4xQQ", 0x4652414D, _shm_seq, w, h, 4, ts, data_size)
                _shm_mmap[0:48] = header
                _shm_mmap.flush()
        except Exception as e:
            print(f"[blender-mcp-rs] Stream tick error: {e}")
        return 1.0 / fps if _shm_streaming else None

    bpy.app.timers.register(stream_tick, first_interval=1.0 / fps)
    return {
        "status": "success",
        "streaming": True,
        "shm_path": shm_path,
        "fps": fps,
        "capacity": capacity,
    }

def stop_viewport_stream():
    global _shm_mmap, _shm_file, _shm_streaming
    _shm_streaming = False
    if _shm_mmap:
        try:
            _shm_mmap.close()
        except Exception:
            pass
        _shm_mmap = None
    if _shm_file:
        try:
            _shm_file.close()
        except Exception:
            pass
        _shm_file = None
    return {"status": "success", "streaming": False}

def apply_scene_csg(params):
    op = params.get("operation", "union").lower()
    target_name = params.get("target_object")
    operand_name = params.get("operand_object")
    socket_name = params.get("socket_name")
    solver = params.get("solver", "FAST").upper()

    target_obj = bpy.data.objects.get(target_name)
    if not target_obj:
        return {"status": "error", "message": f"Target object '{target_name}' not found"}

    if op == "snap_to_socket":
        operand_obj = bpy.data.objects.get(operand_name)
        if not operand_obj:
            return {"status": "error", "message": f"Operand object '{operand_name}' not found"}
        socket_obj = None
        for child in target_obj.children:
            if child.name == socket_name or (socket_name is None and child.name.startswith("SOCKET_")):
                socket_obj = child
                break
        if socket_obj:
            operand_obj.matrix_world = socket_obj.matrix_world.copy()
            return {
                "status": "success",
                "operation": "snap_to_socket",
                "target": target_name,
                "operand": operand_name,
                "socket": socket_obj.name,
                "location": list(operand_obj.location),
            }
        else:
            return {"status": "error", "message": f"Socket '{socket_name}' not found on '{target_name}'"}

    operand_obj = bpy.data.objects.get(operand_name)
    if not operand_obj:
        return {"status": "error", "message": f"Operand object '{operand_name}' not found"}

    op_map = {
        "union": "UNION",
        "difference": "DIFFERENCE",
        "intersect": "INTERSECT",
    }
    bool_op = op_map.get(op)
    if not bool_op:
        return {"status": "error", "message": f"Unsupported CSG operation: {op}. Expected union, difference, intersect, or snap_to_socket"}

    mod = target_obj.modifiers.new(name="CSG_Op", type='BOOLEAN')
    mod.operation = bool_op
    mod.object = operand_obj
    # Blender 5.0 renamed the FAST solver to FLOAT.
    available = {i.identifier for i in mod.bl_rna.properties["solver"].enum_items}
    fast = "FAST" if "FAST" in available else "FLOAT"
    mod.solver = solver if solver in available else fast
    solver = mod.solver

    bpy.context.view_layer.objects.active = target_obj
    target_obj.select_set(True)
    try:
        bpy.ops.object.modifier_apply(modifier=mod.name)
    except Exception:
        pass

    poly_count = len(target_obj.data.polygons) if target_obj.type == 'MESH' else 0
    vert_count = len(target_obj.data.vertices) if target_obj.type == 'MESH' else 0

    return {
        "status": "success",
        "operation": op,
        "target": target_name,
        "operand": operand_name,
        "solver": solver,
        "polygons": poly_count,
        "vertices": vert_count,
    }

def generate_lods_and_collision(params):
    obj_name = params.get("object_name")
    lod_ratios = params.get("lod_ratios") or [1.0, 0.5, 0.25, 0.1]
    collision_type = (params.get("collision_type") or "convex_hull").lower()

    target_obj = bpy.data.objects.get(obj_name)
    if not target_obj or target_obj.type != 'MESH':
        return {"status": "error", "message": f"Mesh object '{obj_name}' not found"}

    lod_objects = []
    for idx, ratio in enumerate(lod_ratios):
        lod_name = f"{obj_name}_LOD{idx}"
        lod_mesh = target_obj.data.copy()
        lod_obj = bpy.data.objects.new(lod_name, lod_mesh)
        bpy.context.scene.collection.objects.link(lod_obj)
        lod_obj.matrix_world = target_obj.matrix_world.copy()

        if ratio < 0.999:
            dec = lod_obj.modifiers.new(name="Decimate", type='DECIMATE')
            dec.ratio = float(ratio)
            bpy.context.view_layer.objects.active = lod_obj
            try:
                bpy.ops.object.modifier_apply(modifier=dec.name)
            except Exception:
                pass
        lod_objects.append({
            "lod": idx,
            "name": lod_name,
            "ratio": ratio,
            "polygons": len(lod_obj.data.polygons),
        })

    collision_hull_name = f"UCX_{obj_name}"
    coll_obj = None
    if collision_type == "box":
        bpy.ops.mesh.primitive_cube_add()
        coll_obj = bpy.context.active_object
        coll_obj.name = collision_hull_name
        coll_obj.matrix_world = target_obj.matrix_world.copy()
        coll_obj.dimensions = target_obj.dimensions
    elif collision_type == "convex_hull":
        coll_mesh = target_obj.data.copy()
        coll_obj = bpy.data.objects.new(collision_hull_name, coll_mesh)
        bpy.context.scene.collection.objects.link(coll_obj)
        coll_obj.matrix_world = target_obj.matrix_world.copy()
        remesh = coll_obj.modifiers.new(name="ConvexDecimate", type='DECIMATE')
        remesh.ratio = 0.05
        bpy.context.view_layer.objects.active = coll_obj
        try:
            bpy.ops.object.modifier_apply(modifier=remesh.name)
        except Exception:
            pass
    if coll_obj:
        coll_obj.display_type = 'WIRE'

    return {
        "status": "success",
        "base_object": obj_name,
        "lods": lod_objects,
        "collision": collision_hull_name if coll_obj else None,
        "collision_type": collision_type,
    }

def generate_armature_rig(params):
    target_name = params.get("target_object")
    rig_template = (params.get("rig_template") or "prop_container").lower()
    bind_mesh = params.get("bind_mesh", True)

    target_obj = bpy.data.objects.get(target_name)
    if not target_obj:
        return {"status": "error", "message": f"Target object '{target_name}' not found"}

    arm_data = bpy.data.armatures.new(f"{target_name}_Armature")
    arm_obj = bpy.data.objects.new(f"{target_name}_Rig", arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)
    arm_obj.matrix_world = target_obj.matrix_world.copy()

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')

    bones = []
    if rig_template == "prop_container":
        root = arm_data.edit_bones.new("root")
        root.head = (0, 0, 0)
        root.tail = (0, 0, 0.5)
        lid = arm_data.edit_bones.new("lid")
        lid.parent = root
        lid.head = (0, 0, 0.5)
        lid.tail = (0, 0, 1.0)
        bones = ["root", "lid"]
    elif rig_template == "mechanical_door":
        root = arm_data.edit_bones.new("root")
        root.head = (0, 0, 0)
        root.tail = (0, 0, 0.5)
        hinge = arm_data.edit_bones.new("hinge")
        hinge.parent = root
        hinge.head = (-0.5, 0, 0)
        hinge.tail = (-0.5, 0, 1.0)
        bones = ["root", "hinge"]
    else:
        root = arm_data.edit_bones.new("root")
        root.head = (0, 0, 0)
        root.tail = (0, 0, 0.5)
        bones = ["root"]

    bpy.ops.object.mode_set(mode='OBJECT')

    if bind_mesh and target_obj.type == 'MESH':
        target_obj.parent = arm_obj
        mod = target_obj.modifiers.new(name="Armature", type='ARMATURE')
        mod.object = arm_obj
        for b in bones:
            if b not in target_obj.vertex_groups:
                vg = target_obj.vertex_groups.new(name=b)
                vg.add(list(range(len(target_obj.data.vertices))), 1.0, 'REPLACE')

    return {
        "status": "success",
        "armature": arm_obj.name,
        "rig_template": rig_template,
        "bones": bones,
        "bound": bind_mesh,
    }

# --- Main-thread execution -------------------------------------------------
# Blender operators are only safe on the main thread. Socket threads put work on
# this queue and a timer drains it.

_main_queue = queue.Queue()
_main_busy = False
MAIN_THREAD_START_TIMEOUT = 10.0

def pump_main_queue():
    """Runs queued jobs. Registered as a timer; a headless script can call it in a loop."""
    global _main_busy
    while True:
        try:
            job = _main_queue.get_nowait()
        except queue.Empty:
            return 0.05 if _running else None
        with job["lock"]:
            if job["cancelled"]:
                continue
            job["started"] = True
        _main_busy = True
        try:
            job["result"] = job["fn"]()
        except Exception as e:
            traceback.print_exc()
            job["result"] = {"status": "error", "message": f"{type(e).__name__}: {e}"}
        finally:
            _main_busy = False
            job["done"].set()

def run_on_main_thread(fn):
    job = {"fn": fn, "lock": threading.Lock(), "cancelled": False, "started": False,
           "done": threading.Event(), "result": None}
    if threading.current_thread() is threading.main_thread():
        try:
            return fn()
        except Exception as e:
            traceback.print_exc()
            return {"status": "error", "message": f"{type(e).__name__}: {e}"}
    _main_queue.put(job)
    waited = 0.0
    while not job["done"].wait(0.25):
        waited = 0.0 if _main_busy else waited + 0.25
        if waited >= MAIN_THREAD_START_TIMEOUT:
            with job["lock"]:
                if job["started"]:
                    continue
                job["cancelled"] = True
            return {"status": "error", "message": (
                "Blender's main thread did not pick up the command. Finish any running modal tool, "
                "or call pump_main_queue() in a loop when running headless.")}
    return job["result"]

# --- Rounded-edge shading and texture baking --------------------------------

BEVEL_NODE = "MCP_Bevel"
BEVEL_MASK_NODES = ("MCP_Bevel_Mask", "MCP_Bevel_Mask_Scale")
BAKE_MAPS = ("normal", "ao", "curvature", "base_color", "roughness", "metallic", "material_id")
BAKE_SETTINGS_KEY = "mcp_bake_settings"
BAKE_FINGERPRINT_KEY = "mcp_bake_fingerprint"

class BakeError(Exception):
    """A problem the caller can fix; reported without a traceback."""

def reports_bake_errors(fn):
    @functools.wraps(fn)
    def wrapper(params):
        try:
            return fn(params)
        except BakeError as e:
            return {"status": "error", "message": str(e)}
    return wrapper

def _mm_to_units(mm):
    return float(mm) / 1000.0 / (bpy.context.scene.unit_settings.scale_length or 1.0)

def _mesh_object(name):
    obj = bpy.data.objects.get(name or "")
    if not obj or obj.type != 'MESH':
        raise BakeError(f"Mesh object '{name}' not found")
    # Objects linked or deleted by an earlier script show up here only after an update.
    bpy.context.view_layer.update()
    if obj.name not in bpy.context.view_layer.objects:
        raise BakeError(f"'{name}' is not in the active view layer")
    return obj

def _number(params, key, default, low, high):
    value = params.get(key)
    value = default if value is None else value
    if not low <= value <= high:
        raise BakeError(f"{key} must be between {low} and {high}, got {value}")
    return value

def _enable_nodes(mat):
    # Always on since Blender 5.0, where the property is deprecated.
    if bpy.app.version < (5, 0, 0) and not mat.use_nodes:
        mat.use_nodes = True
    return mat.node_tree

def _object_materials(objects):
    found = []
    for obj in objects:
        for slot in obj.material_slots:
            if slot.material and slot.material not in found:
                found.append(slot.material)
    return found

def _remove_bevel(mat):
    tree = mat.node_tree
    node = tree.nodes.get(BEVEL_NODE) if tree else None
    if not node:
        return False
    base = node.inputs["Normal"].links[0].from_socket if node.inputs["Normal"].is_linked else None
    targets = [link.to_socket for link in node.outputs["Normal"].links]
    tree.nodes.remove(node)
    if base:
        for target in targets:
            tree.links.new(base, target)
    for name in BEVEL_MASK_NODES:
        extra = tree.nodes.get(name)
        if extra:
            tree.nodes.remove(extra)
    return True

def _add_bevel(mat, radius, samples, mask_attribute):
    tree = _enable_nodes(mat)
    _remove_bevel(mat)
    shaders = [n for n in tree.nodes if n.type.startswith('BSDF') and "Normal" in n.inputs]
    if not shaders:
        return False
    # Shaders can have different normal maps; the bevel node takes one. Use the first
    # and leave shaders with a different source alone rather than changing their look.
    sources = [n.inputs["Normal"].links[0].from_socket if n.inputs["Normal"].is_linked else None
               for n in shaders]
    base = sources[0]
    bevel = tree.nodes.new('ShaderNodeBevel')
    bevel.name = bevel.label = BEVEL_NODE
    bevel.samples = samples
    bevel.inputs["Radius"].default_value = radius
    bevel.location = (shaders[0].location.x - 220, shaders[0].location.y - 320)
    if base:
        tree.links.new(base, bevel.inputs["Normal"])
    for shader, source in zip(shaders, sources):
        if source == base:
            tree.links.new(bevel.outputs["Normal"], shader.inputs["Normal"])
    if mask_attribute:
        attr = tree.nodes.new('ShaderNodeAttribute')
        attr.name = BEVEL_MASK_NODES[0]
        attr.attribute_name = mask_attribute
        scale = tree.nodes.new('ShaderNodeMath')
        scale.name = BEVEL_MASK_NODES[1]
        scale.operation = 'MULTIPLY'
        scale.inputs[1].default_value = radius
        attr.location = (bevel.location.x - 440, bevel.location.y)
        scale.location = (bevel.location.x - 220, bevel.location.y)
        tree.links.new(attr.outputs["Fac"], scale.inputs[0])
        tree.links.new(scale.outputs[0], bevel.inputs["Radius"])
    return True

@reports_bake_errors
def apply_bevel_shader(params):
    names = params.get("object_names") or []
    if not names:
        raise BakeError("object_names is empty")
    objects = [_mesh_object(n) for n in names]
    remove = bool(params.get("remove", False))
    warnings = []

    if remove:
        cleared = [m.name for m in _object_materials(objects) if _remove_bevel(m)]
        return {"status": "success", "removed": True, "materials": cleared, "warnings": warnings}

    width_mm = _number(params, "width_mm", 2.0, 0.0001, 100000.0)
    samples = int(_number(params, "samples", 8, 2, 128))
    mask = params.get("mask_attribute")
    for obj in objects:
        if mask and mask not in obj.data.attributes:
            raise BakeError(f"'{obj.name}' has no attribute '{mask}'")

    # Edit a copy of any material that objects outside this call also use.
    inside = {o.data for o in objects} | set(objects)
    outside = set()
    for other in bpy.data.objects:
        if other not in inside and other.type == 'MESH' and other.data not in inside:
            outside.update(s.material for s in other.material_slots if s.material)
    copies = {}
    for obj in objects:
        if not obj.material_slots:
            obj.data.materials.append(None)
        for slot in obj.material_slots:
            mat = slot.material
            if mat is None:
                key = None
                if key not in copies:
                    copies[key] = bpy.data.materials.new("Bevel_Material")
                slot.material = copies[key]
            elif mat in copies.values():
                continue
            elif mat in outside:
                if mat not in copies:
                    copies[mat] = mat.copy()
                    copies[mat].name = f"{mat.name}_Bevel"
                slot.material = copies[mat]

    done = []
    for mat in _object_materials(objects):
        if _add_bevel(mat, _mm_to_units(width_mm), samples, mask):
            done.append(mat.name)
        else:
            warnings.append(f"Material '{mat.name}' has no BSDF node with a Normal input; skipped")
    if bpy.context.scene.render.engine != 'CYCLES':
        warnings.append("Rounded edges only show in Cycles. Baking with bake_maps uses Cycles whatever the scene engine is.")
    return {
        "status": "success",
        "objects": [o.name for o in objects],
        "materials": done,
        "width_mm": width_mm,
        "samples": samples,
        "mask_attribute": mask,
        "warnings": warnings,
    }

@contextlib.contextmanager
def _object_mode_selection():
    """Leaves edit mode and puts selection, active object and mode back afterwards."""
    layer = bpy.context.view_layer
    active = layer.objects.active
    mode = active.mode if active else 'OBJECT'
    if mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    selected = [o for o in layer.objects if o.select_get()]
    try:
        yield
    finally:
        for o in layer.objects:
            o.select_set(o in selected)
        layer.objects.active = active
        if mode != 'OBJECT' and active:
            with suppress(RuntimeError):
                bpy.ops.object.mode_set(mode=mode)

def _select_only(objects, active):
    layer = bpy.context.view_layer
    for o in layer.objects:
        o.select_set(o in objects)
    layer.objects.active = active

@reports_bake_errors
def prepare_low_poly(params):
    source = _mesh_object(params.get("source_object"))
    low_name = params.get("low_name") or f"{source.name.removesuffix('_high')}_low"
    if bpy.data.objects.get(low_name):
        raise BakeError(f"Object '{low_name}' already exists; pass another low_name or delete it")
    merge_mm = _number(params, "merge_distance_mm", 0.05, 0.0, 1000.0)
    planar = _number(params, "planar_angle_deg", 1.0, 0.0, 45.0)
    unwrap = params.get("unwrap", True)

    mesh = None
    with _object_mode_selection():
        # Taken from the evaluated mesh, so live boolean and subdivision modifiers stay on the source.
        evaluated = source.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = bpy.data.meshes.new_from_object(evaluated)
        mesh.name = low_name
        before = len(mesh.loop_triangles) or sum(len(p.vertices) - 2 for p in mesh.polygons)

        bm = bmesh.new()
        try:
            bm.from_mesh(mesh)
            if merge_mm > 0:
                bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=_mm_to_units(merge_mm))
                bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=_mm_to_units(merge_mm))
            if planar > 0:
                bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(planar), verts=bm.verts,
                                         edges=bm.edges, use_dissolve_boundaries=False)
            ngons = [f for f in bm.faces if len(f.verts) > 4]
            if ngons:
                bmesh.ops.triangulate(bm, faces=ngons)
            loose = [v for v in bm.verts if not v.link_faces]
            if loose:
                bmesh.ops.delete(bm, geom=loose, context='VERTS')
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            for f in bm.faces:
                f.smooth = True
            non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
            bm.to_mesh(mesh)
        finally:
            bm.free()
        if not mesh.polygons:
            bpy.data.meshes.remove(mesh)
            raise BakeError("Cleanup removed every face; lower merge_distance_mm")

        mesh.materials.clear()
        mesh.materials.append(bpy.data.materials.new(f"{low_name}_Material"))
        _enable_nodes(mesh.materials[0])
        low = bpy.data.objects.new(low_name, mesh)
        (source.users_collection or [bpy.context.scene.collection])[0].objects.link(low)
        low.matrix_world = source.matrix_world.copy()
        bpy.context.view_layer.update()

        if unwrap:
            _select_only([low], low)
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), margin_method='FRACTION', island_margin=0.005)
            # Hard edges belong on UV island borders, otherwise the normal bake shows seams.
            bpy.ops.uv.select_all(action='SELECT')
            bpy.ops.uv.seams_from_islands(mark_seams=True, mark_sharp=True)
            bpy.ops.object.mode_set(mode='OBJECT')

    triangles = sum(len(p.vertices) - 2 for p in mesh.polygons)
    warnings = []
    if non_manifold:
        warnings.append(f"{non_manifold} non-manifold edges remain; check the boolean result")
    return {
        "status": "success",
        "source": source.name,
        "low_object": low.name,
        "triangles_before": before,
        "triangles_after": triangles,
        "non_manifold_edges": non_manifold,
        "uv_layers": [u.name for u in mesh.uv_layers],
        "warnings": warnings,
    }

def _write_png(path, image, bits):
    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    rgb = pixels.reshape(height, width, 4)[::-1, :, :3]
    top = (1 << bits) - 1
    data = (np.clip(rgb, 0.0, 1.0) * top + 0.5).astype('>u2' if bits == 16 else 'u1')
    rows = np.zeros((height, 1 + width * 3 * (bits // 8)), dtype=np.uint8)
    rows[:, 1:] = np.frombuffer(data.tobytes(), dtype=np.uint8).reshape(height, -1)

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    # Write beside the target and swap, so an engine watching the folder never reads half a file.
    partial = f"{path}.partial"
    with open(partial, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, bits, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(rows.tobytes(), 4)))
        f.write(chunk(b"IEND", b""))
    os.replace(partial, path)

def _surface_output(tree):
    outputs = [n for n in tree.nodes if n.type == 'OUTPUT_MATERIAL']
    return next((n for n in outputs if n.is_active_output), outputs[0] if outputs else None)

def _principled_behind(output):
    """First Principled BSDF feeding the output, looking through mix shaders."""
    pending, seen = [output], set()
    while pending:
        node = pending.pop(0)
        if node.name in seen:
            continue
        seen.add(node.name)
        if node.type == 'BSDF_PRINCIPLED':
            return node
        sockets = [node.inputs["Surface"]] if node.type == 'OUTPUT_MATERIAL' else node.inputs
        pending.extend(link.from_node for s in sockets for link in s.links)
    return None

def _build_emission(mat, tree, output, kind, radius, samples, added, warnings):
    emission = tree.nodes.new('ShaderNodeEmission')
    added.append(emission)
    color = emission.inputs["Color"]
    if kind == "material_id":
        hue = int(hashlib.sha256(mat.name.encode("utf-8")).hexdigest()[:8], 16) / 0xFFFFFFFF
        color.default_value = (*colorsys.hsv_to_rgb(hue, 0.85, 0.95), 1.0)
    elif kind == "curvature":
        # Occlusion outside the surface finds creases, occlusion inside it finds convex edges.
        # Unlike pointiness this does not depend on vertex density.
        probes = []
        for inside in (False, True):
            ao = tree.nodes.new('ShaderNodeAmbientOcclusion')
            ao.inside, ao.only_local, ao.samples = inside, True, max(8, min(samples, 32))
            ao.inputs["Distance"].default_value = radius
            added.append(ao)
            probes.append(ao.outputs["AO"])
        diff = tree.nodes.new('ShaderNodeMath')
        diff.operation = 'SUBTRACT'
        half = tree.nodes.new('ShaderNodeMath')
        half.operation = 'MULTIPLY_ADD'
        half.inputs[1].default_value = half.inputs[2].default_value = 0.5
        added.extend((diff, half))
        tree.links.new(probes[0], diff.inputs[0])
        tree.links.new(probes[1], diff.inputs[1])
        tree.links.new(diff.outputs[0], half.inputs[0])
        tree.links.new(half.outputs[0], color)
    else:
        socket_name = {"base_color": "Base Color", "roughness": "Roughness", "metallic": "Metallic"}[kind]
        shader = _principled_behind(output)
        if shader is None:
            warnings.append(f"Material '{mat.name}' has no Principled BSDF; {kind} uses its viewport settings")
            value = {"base_color": mat.diffuse_color, "roughness": mat.roughness, "metallic": mat.metallic}[kind]
        else:
            socket_in = shader.inputs[socket_name]
            if socket_in.is_linked:
                tree.links.new(socket_in.links[0].from_socket, color)
                return emission
            value = socket_in.default_value
        color.default_value = tuple(value) if kind == "base_color" else (value, value, value, 1.0)
    return emission

@contextlib.contextmanager
def _emission_override(materials, kind, radius, samples, warnings):
    """Makes each material emit one channel, then rewires it as it was."""
    undo = []
    try:
        for mat in materials:
            tree = _enable_nodes(mat)
            output = _surface_output(tree)
            added = []
            if output is None:
                output = tree.nodes.new('ShaderNodeOutputMaterial')
                added.append(output)
            surface = output.inputs["Surface"]
            original = surface.links[0].from_socket if surface.is_linked else None
            undo.append((tree, surface, original, added))
            emission = _build_emission(mat, tree, output, kind, radius, samples, added, warnings)
            tree.links.new(emission.outputs[0], surface)
        yield
    finally:
        for tree, surface, original, added in undo:
            if original:
                tree.links.new(original, surface)
            for node in added:
                tree.nodes.remove(node)

@contextlib.contextmanager
def _bake_scene(low, highs, samples):
    """Cycles, clean selection and only the baked objects visible to rays; all restored after."""
    scene = bpy.context.scene
    involved = [low, *highs]
    engine = scene.render.engine
    hidden = {o: (o.hide_render, o.hide_viewport, o.hide_get()) for o in bpy.context.view_layer.objects}
    fillers, filled = [], []
    saved_cycles = {}
    with _object_mode_selection():
        try:
            try:
                scene.render.engine = 'CYCLES'
            except TypeError:
                raise BakeError("Baking needs the Cycles add-on, which is turned off in Preferences") from None
            for key, value in {"samples": samples, "use_adaptive_sampling": False}.items():
                saved_cycles[key] = getattr(scene.cycles, key)
                setattr(scene.cycles, key, value)
            for o in hidden:
                if o in involved:
                    o.hide_render = o.hide_viewport = False
                    o.hide_set(False)
                else:
                    o.hide_render = True
            for o in involved:
                if not o.material_slots:
                    o.data.materials.append(None)
                    filled.append((o, None))
                for index, slot in enumerate(o.material_slots):
                    if slot.material is None:
                        if not fillers:
                            fillers.append(bpy.data.materials.new("MCP_Bake_Filler"))
                            _enable_nodes(fillers[0])
                        slot.material = fillers[0]
                        filled.append((o, index))
            _select_only(involved, low)
            yield scene
        finally:
            for o, index in reversed(filled):
                if index is None:
                    o.data.materials.clear()
                else:
                    o.material_slots[index].material = None
            for mat in fillers:
                bpy.data.materials.remove(mat)
            for key, value in saved_cycles.items():
                setattr(scene.cycles, key, value)
            scene.render.engine = engine
            for o, (render, viewport, hide) in hidden.items():
                o.hide_render, o.hide_viewport = render, viewport
                o.hide_set(hide)

@contextlib.contextmanager
def _bake_target(low, resolution, srgb, high_precision):
    """Gives every material on the low poly an active image node to bake into."""
    image = bpy.data.images.new("MCP_Bake_Target", resolution, resolution, alpha=False,
                                float_buffer=high_precision)
    image.colorspace_settings.name = 'sRGB' if srgb else 'Non-Color'
    nodes = []
    try:
        for mat in _object_materials([low]):
            tree = _enable_nodes(mat)
            previous = tree.nodes.active
            node = tree.nodes.new('ShaderNodeTexImage')
            node.image = image
            nodes.append((tree, node, previous))
            tree.nodes.active = node
        yield image
    finally:
        for tree, node, previous in nodes:
            tree.nodes.remove(node)
            if previous:
                tree.nodes.active = previous
        bpy.data.images.remove(image)

def _resolve_high_objects(low, names):
    if names:
        highs = [_mesh_object(n) for n in names]
        if low in highs:
            raise BakeError("The low poly cannot also be in high_objects; leave high_objects empty to bake it from itself")
        return highs
    if low.name.endswith("_low"):
        prefix = f"{low.name[:-4]}_high"
        return [o for o in bpy.context.view_layer.objects
                if o.type == 'MESH' and (o.name == prefix or o.name.startswith((prefix + "_", prefix + ".")))]
    return []

def _diagonal(obj):
    corners = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
    return max((a - b).length for a in corners for b in corners)

def _bake_fingerprint(low, highs, settings):
    """Changes when geometry, placement or materials of any baked object change."""
    digest = hashlib.sha256(json.dumps(settings, sort_keys=True).encode("utf-8"))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in [low, *highs]:
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            digest.update(f"{obj.name}|{[tuple(r) for r in obj.matrix_world]}".encode("utf-8"))
            for items, attr, width, kind in (
                (mesh.vertices, "co", 3, np.float32),
                (mesh.loops, "vertex_index", 1, np.int32),
                (mesh.polygons, "material_index", 1, np.int32),
                (mesh.polygons, "use_smooth", 1, bool),
                (mesh.edges, "use_edge_sharp", 1, bool),
            ):
                values = np.empty(len(items) * width, dtype=kind)
                items.foreach_get(attr, values)
                digest.update(values.tobytes())
            if obj is low and mesh.uv_layers.active:
                uvs = np.empty(len(mesh.loops) * 2, dtype=np.float32)
                mesh.uv_layers.active.data.foreach_get("uv", uvs)
                digest.update(uvs.tobytes())
            for color in mesh.color_attributes:
                values = np.empty(len(color.data) * 4, dtype=np.float32)
                color.data.foreach_get("color", values)
                digest.update(color.name.encode("utf-8") + values.tobytes())
        finally:
            evaluated.to_mesh_clear()
    for mat in _object_materials([low, *highs]):
        digest.update(mat.name.encode("utf-8"))
        if mat.node_tree:
            _hash_node_tree(digest, mat.node_tree, set())
    return digest.hexdigest()

def _hash_node_tree(digest, tree, seen):
    if tree.name_full in seen:
        return
    seen.add(tree.name_full)
    layout = {"location", "location_absolute", "width", "height", "select", "label", "dimensions", "color",
              "use_custom_color", "hide", "show_options", "show_preview", "show_texture", "warning_propagation"}
    for node in tree.nodes:
        parts = [node.name, node.bl_idname, str(node.mute)]
        for prop in node.bl_rna.properties:
            if prop.identifier in layout or prop.type not in {'BOOLEAN', 'INT', 'FLOAT', 'STRING', 'ENUM'}:
                continue
            value = getattr(node, prop.identifier, None)
            parts.append(f"{prop.identifier}={list(value) if getattr(prop, 'is_array', False) else value}")
        for s in node.inputs:
            value = getattr(s, "default_value", None)
            parts.append(f"{s.identifier}={list(value) if hasattr(value, '__len__') and not isinstance(value, str) else value}")
        image = getattr(node, "image", None)
        if image:
            path = bpy.path.abspath(image.filepath)
            stamp = os.path.getmtime(path) if image.filepath and os.path.exists(path) else 0
            parts.append(f"{image.name}|{path}|{stamp}")
        ramp = getattr(node, "color_ramp", None)
        if ramp:
            parts.extend(f"{e.position}:{list(e.color)}" for e in ramp.elements)
        digest.update("|".join(parts).encode("utf-8"))
        if getattr(node, "node_tree", None):
            _hash_node_tree(digest, node.node_tree, seen)
    for link in tree.links:
        digest.update(f"{link.from_node.name}.{link.from_socket.identifier}>"
                      f"{link.to_node.name}.{link.to_socket.identifier}".encode("utf-8"))

def _preview_material(low, files, normal_format, warnings):
    """Single material on the low poly that reads the baked maps."""
    name = f"{low.name}_Baked"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    tree = _enable_nodes(mat)
    tree.nodes.clear()
    output = tree.nodes.new('ShaderNodeOutputMaterial')
    shader = tree.nodes.new('ShaderNodeBsdfPrincipled')
    shader.location, output.location = (0, 0), (320, 0)
    tree.links.new(shader.outputs[0], output.inputs["Surface"])
    row = 0
    for kind, socket_name in (("base_color", "Base Color"), ("roughness", "Roughness"),
                              ("metallic", "Metallic"), ("normal", "Normal")):
        if kind not in files:
            continue
        tex = tree.nodes.new('ShaderNodeTexImage')
        tex.image = bpy.data.images.load(files[kind], check_existing=True)
        tex.image.colorspace_settings.name = 'sRGB' if kind == "base_color" else 'Non-Color'
        tex.location = (-640, 300 - 300 * row)
        row += 1
        source = tex.outputs["Color"]
        if kind == "normal":
            normal = tree.nodes.new('ShaderNodeNormalMap')
            normal.location = (-260, tex.location.y)
            if normal_format == "directx":
                if hasattr(normal, "convention"):
                    normal.convention = 'DIRECTX'
                else:
                    warnings.append("This Blender version reads normal maps as OpenGL; the DirectX map will look inverted in the preview")
            tree.links.new(source, normal.inputs["Color"])
            source = normal.outputs["Normal"]
        tree.links.new(source, shader.inputs[socket_name])
    low.data.materials.clear()
    low.data.materials.append(mat)
    return mat.name

def _run_bake(low, settings):
    highs = _resolve_high_objects(low, settings["high_objects"])
    self_bake = not highs
    maps = settings["maps"]
    resolution, samples = settings["resolution"], settings["samples"]
    if not low.data.uv_layers.active:
        raise BakeError(f"'{low.name}' has no UV map; unwrap it first, or create it with prepare_low_poly")
    if self_bake and settings["assign_material"]:
        raise BakeError("assign_material would replace the materials being baked from; it needs high_objects")
    if not low.data.polygons:
        raise BakeError(f"'{low.name}' has no faces")

    warnings = []
    diagonal = _diagonal(low)
    extrusion = _mm_to_units(settings["cage_extrusion_mm"]) if settings["cage_extrusion_mm"] is not None else diagonal * 0.01
    radius = _mm_to_units(settings["curvature_radius_mm"]) if settings["curvature_radius_mm"] is not None else diagonal * 0.01
    os.makedirs(settings["output_dir"], exist_ok=True)
    stem = bpy.path.clean_name(low.name)

    files, timings = {}, {}
    with _bake_scene(low, highs, samples):
        sources = _object_materials(highs or [low])
        for kind in maps:
            started = time.monotonic()
            srgb = kind in ("base_color", "material_id")
            with _bake_target(low, resolution, srgb, kind == "normal") as image:
                options = {
                    "margin": settings["margin_px"],
                    "use_clear": True,
                    "use_selected_to_active": not self_bake,
                    "use_cage": not self_bake,
                    "cage_extrusion": 0.0 if self_bake else extrusion,
                    "target": 'IMAGE_TEXTURES',
                    "save_mode": 'INTERNAL',
                }
                if kind == "normal":
                    # Padding copied from adjacent faces would be in another tangent space.
                    options["margin_type"] = 'EXTEND'
                    options.update(type='NORMAL', normal_space='TANGENT', normal_r='POS_X', normal_b='POS_Z',
                                   normal_g='NEG_Y' if settings["normal_format"] == "directx" else 'POS_Y')
                elif kind == "ao":
                    options.update(type='AO')
                else:
                    options.update(type='EMIT')
                override = (_emission_override(sources, kind, radius, samples, warnings)
                            if options["type"] == 'EMIT' else contextlib.nullcontext())
                with override:
                    result = bpy.ops.object.bake(**options)
                if 'FINISHED' not in result:
                    raise BakeError(f"Blender cancelled the {kind} bake")
                path = os.path.join(settings["output_dir"], f"{stem}_{kind}.png")
                _write_png(path, image, 16 if kind == "normal" else 8)
            files[kind] = path
            timings[kind] = round(time.monotonic() - started, 2)

    for image in bpy.data.images:
        if image.filepath and os.path.abspath(bpy.path.abspath(image.filepath)) in files.values():
            image.reload()
    material = _preview_material(low, files, settings["normal_format"], warnings) if settings["assign_material"] else None
    low[BAKE_SETTINGS_KEY] = json.dumps(settings)
    low[BAKE_FINGERPRINT_KEY] = _bake_fingerprint(low, highs, settings)
    return {
        "status": "success",
        "low_object": low.name,
        "high_objects": [o.name for o in highs],
        "mode": "low_to_low" if self_bake else "high_to_low",
        "resolution": resolution,
        "files": files,
        "seconds": timings,
        "cage_extrusion_units": None if self_bake else extrusion,
        "material": material,
        "warnings": list(dict.fromkeys(warnings)),
    }

@reports_bake_errors
def bake_maps(params):
    low = _mesh_object(params.get("low_object"))
    maps = list(dict.fromkeys(params.get("maps") or ["normal", "ao"]))
    unknown = [m for m in maps if m not in BAKE_MAPS]
    if unknown:
        raise BakeError(f"Unknown maps {unknown}. Supported: {', '.join(BAKE_MAPS)}")
    normal_format = (params.get("normal_format") or "opengl").lower()
    if normal_format not in ("opengl", "directx"):
        raise BakeError("normal_format must be 'opengl' or 'directx'")
    if not params.get("output_dir"):
        raise BakeError("output_dir is required")

    def optional_mm(key):
        return None if params.get(key) is None else _number(params, key, 0.0, 0.0, 100000.0)

    settings = {
        "high_objects": params.get("high_objects") or [],
        "maps": maps,
        "resolution": int(_number(params, "resolution", 2048, 16, 8192)),
        "samples": int(_number(params, "samples", 64, 1, 4096)),
        "margin_px": int(_number(params, "margin_px", 16, 0, 64)),
        "cage_extrusion_mm": optional_mm("cage_extrusion_mm"),
        "curvature_radius_mm": optional_mm("curvature_radius_mm"),
        "normal_format": normal_format,
        "output_dir": os.path.abspath(bpy.path.abspath(params["output_dir"])),
        "assign_material": bool(params.get("assign_material", False)),
    }
    return _run_bake(low, settings)

def _rebake(low, force):
    if BAKE_SETTINGS_KEY not in low:
        raise BakeError(f"'{low.name}' has no stored bake settings; run bake_maps first")
    settings = json.loads(low[BAKE_SETTINGS_KEY])
    highs = _resolve_high_objects(low, settings["high_objects"])
    stem = bpy.path.clean_name(low.name)
    files_exist = all(os.path.exists(os.path.join(settings["output_dir"], f"{stem}_{m}.png")) for m in settings["maps"])
    if not force and files_exist and low.get(BAKE_FINGERPRINT_KEY) == _bake_fingerprint(low, highs, settings):
        return {"status": "success", "low_object": low.name, "rebaked": False, "reason": "nothing changed since the last bake"}
    result = _run_bake(low, settings)
    result["rebaked"] = True
    return result

@reports_bake_errors
def rebake_maps(params):
    return _rebake(_mesh_object(params.get("low_object")), bool(params.get("force", False)))

# Low poly name -> {"due": monotonic time of the next check or None, "last": outcome}
_bake_watches = {}
_bake_watch_delay = 1.0

@bpy.app.handlers.persistent
def _on_depsgraph_update(scene, depsgraph):
    if _main_busy:
        return
    if any(u.is_updated_geometry or u.is_updated_transform or u.is_updated_shading for u in depsgraph.updates):
        due = time.monotonic() + _bake_watch_delay
        for watch in _bake_watches.values():
            watch["due"] = due

def _bake_watch_tick():
    """Rebakes watched objects once edits have stopped. The fingerprint drops unrelated edits."""
    global _main_busy
    if not _bake_watches:
        return None
    active = bpy.context.view_layer.objects.active
    if active and active.mode != 'OBJECT':
        return 0.25
    for name, watch in list(_bake_watches.items()):
        if watch["due"] is None or time.monotonic() < watch["due"]:
            continue
        watch["due"] = None
        _main_busy = True
        try:
            low = _mesh_object(name)
            outcome = _rebake(low, False)
            if outcome["rebaked"]:
                watch["rebakes"] += 1
            watch["last"] = "rebaked" if outcome["rebaked"] else "unchanged"
        except Exception as e:
            watch["last"] = f"error: {e}"
            print(f"[blender-mcp-rs] Watched bake of '{name}' failed: {e}")
        finally:
            _main_busy = False
    return 0.25

def _stop_bake_watches():
    _bake_watches.clear()
    if _on_depsgraph_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph_update)
    if bpy.app.timers.is_registered(_bake_watch_tick):
        bpy.app.timers.unregister(_bake_watch_tick)

@reports_bake_errors
def watch_bake(params):
    name = params.get("low_object")
    if params.get("enabled", True):
        low = _mesh_object(name)
        if BAKE_SETTINGS_KEY not in low:
            raise BakeError(f"'{name}' has no stored bake settings; run bake_maps first")
        _bake_watches.setdefault(name, {"due": time.monotonic(), "last": None, "rebakes": 0})
        if _on_depsgraph_update not in bpy.app.handlers.depsgraph_update_post:
            bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph_update)
        if not bpy.app.timers.is_registered(_bake_watch_tick):
            bpy.app.timers.register(_bake_watch_tick, first_interval=0.25, persistent=True)
    else:
        _bake_watches.pop(name, None)
        if not _bake_watches:
            _stop_bake_watches()
    return {
        "status": "success",
        "watching": {n: {"last": w["last"], "rebakes": w["rebakes"]} for n, w in _bake_watches.items()},
    }

MAIN_THREAD_COMMANDS = {
    "apply_bevel_shader": apply_bevel_shader,
    "prepare_low_poly": prepare_low_poly,
    "bake_maps": bake_maps,
    "rebake_maps": rebake_maps,
    "watch_bake": watch_bake,
}

def start_server(host="127.0.0.1", port=9876):
    global _server_sock, _server_thread, _running
    if _running:
        return

    _server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    _server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    _server_sock.bind((host, port))
    _server_sock.listen(5)
    _running = True

    def listen_loop():
        while _running:
            try:
                conn, _ = _server_sock.accept()
                threading.Thread(target=handle_client, args=(conn,), daemon=True).start()
            except Exception:
                break

    _server_thread = threading.Thread(target=listen_loop, daemon=True)
    _server_thread.start()
    if not bpy.app.timers.is_registered(pump_main_queue):
        bpy.app.timers.register(pump_main_queue, persistent=True)
    print(f"[blender-mcp-rs] Server listening on {host}:{port}")

def stop_server():
    global _server_sock, _running
    _running = False
    _stop_bake_watches()
    if bpy.app.timers.is_registered(pump_main_queue):
        bpy.app.timers.unregister(pump_main_queue)
    if _server_sock:
        try:
            _server_sock.close()
        except Exception:
            pass
        _server_sock = None
    print("[blender-mcp-rs] Server stopped")

def register():
    start_server()

def unregister():
    stop_server()

if __name__ == "__main__":
    register()
