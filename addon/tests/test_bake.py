"""Bake tool tests against real Blender.

    uv run --no-project --python 3.13 --with bpy==5.3.1 addon/tests/test_bake.py
    blender -b --factory-startup --python-exit-code 1 --python addon/tests/test_bake.py
"""
import importlib.util
import json
import os
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest

import bpy
import numpy as np

ADDON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blender_mcp", "__init__.py")
spec = importlib.util.spec_from_file_location("blender_mcp", ADDON)
mcp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mcp)

RES = 128


def pixels(path):
    image = bpy.data.images.load(path)
    image.colorspace_settings.name = 'Non-Color'
    data = np.array(image.pixels[:]).reshape(image.size[1], image.size[0], 4)[:, :, :3]
    bpy.data.images.remove(image)
    return data


def tilted(path):
    """Share of baked texels whose tangent normal leans more than about 11 degrees."""
    data = pixels(path)
    baked = data.max(axis=2) > 0
    return float(((data * 2 - 1)[:, :, 2] < 0.98)[baked].mean())


class BakeTests(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.dir = tempfile.mkdtemp()
        bpy.ops.mesh.primitive_cube_add(size=2)
        self.high = bpy.context.active_object
        self.high.name = "Part_high"
        bpy.ops.mesh.primitive_cylinder_add(radius=0.5, depth=4, vertices=24)
        self.cutter = bpy.context.active_object
        self.cutter.name = "Cutter"
        self.cutter.hide_render = True
        hole = self.high.modifiers.new("Hole", 'BOOLEAN')
        hole.object = self.cutter
        hole.operation = 'DIFFERENCE'

    def call(self, command, **params):
        return mcp.dispatch_command({"type": command, "params": params})

    def ok(self, command, **params):
        result = self.call(command, **params)
        self.assertEqual(result["status"], "success", result)
        return result

    def low(self):
        return self.ok("prepare_low_poly", source_object="Part_high")

    def bake(self, **params):
        options = {"low_object": "Part_low", "output_dir": self.dir, "resolution": RES, "samples": 8, "maps": ["normal"]}
        return self.ok("bake_maps", **{**options, **params})

    def test_low_poly_keeps_source_modifiers(self):
        result = self.low()
        self.assertEqual(result["non_manifold_edges"], 0)
        self.assertEqual(len(self.high.modifiers), 1)
        self.assertEqual(len(self.high.data.polygons), 6)
        low = bpy.data.objects["Part_low"]
        self.assertGreater(len(low.data.polygons), 6)
        self.assertEqual(len(low.data.uv_layers), 1)
        self.assertEqual(len(low.material_slots), 1)

    def test_low_poly_dissolves_flat_detail(self):
        sub = self.high.modifiers.new("Dense", 'SUBSURF')
        sub.subdivision_type, sub.levels = 'SIMPLE', 2
        self.high.modifiers.move(1, 0)
        result = self.low()
        self.assertLess(result["triangles_after"], result["triangles_before"])

    def test_bevel_rounds_the_baked_edges(self):
        self.high.modifiers.clear()  # A plain box bakes flat except for texels exactly on an edge.
        self.low()
        result = self.bake()
        self.assertEqual(result["mode"], "high_to_low")
        before = tilted(result["files"]["normal"])
        self.assertLess(before, 0.04)
        self.ok("apply_bevel_shader", object_names=["Part_high"], width_mm=150, samples=16)
        after = tilted(self.bake()["files"]["normal"])
        self.assertGreater(after, before + 0.05, (before, after))

    def test_low_to_low_bake(self):
        self.low()
        bpy.data.objects.remove(self.high)
        flat = self.bake()
        self.assertEqual(flat["mode"], "low_to_low")
        before = tilted(flat["files"]["normal"])
        self.ok("apply_bevel_shader", object_names=["Part_low"], width_mm=150, samples=16)
        self.assertGreater(tilted(self.bake()["files"]["normal"]), before + 0.05)

    def test_directx_flips_green(self):
        self.low()
        self.ok("apply_bevel_shader", object_names=["Part_high"], width_mm=150)
        gl = pixels(self.bake()["files"]["normal"])[:, :, 1]
        dx = pixels(self.bake(normal_format="directx")["files"]["normal"])[:, :, 1]
        strong = abs(gl - 0.5) > 0.1
        self.assertGreater(strong.sum(), 50)
        self.assertLess(np.median(abs(gl + dx - 1)[strong]), 0.05)

    def test_mask_limits_the_bevel(self):
        self.low()
        mask = self.high.data.color_attributes.new("Edge", 'FLOAT_COLOR', 'POINT')
        mask.data.foreach_set("color", [0.0, 0.0, 0.0, 1.0] * len(mask.data))
        self.high.modifiers.clear()
        self.ok("apply_bevel_shader", object_names=["Part_high"], width_mm=150)
        full = tilted(self.bake()["files"]["normal"])
        self.ok("apply_bevel_shader", object_names=["Part_high"], width_mm=150, mask_attribute="Edge")
        self.assertLess(tilted(self.bake()["files"]["normal"]), full - 0.05)

    def test_channel_values_and_restoration(self):
        self.low()
        mat = bpy.data.materials.new("Paint")
        mcp._enable_nodes(mat)
        shader = mcp._principled_behind(mcp._surface_output(mat.node_tree))
        shader.inputs["Roughness"].default_value = 0.25
        shader.inputs["Metallic"].default_value = 1.0
        shader.inputs["Base Color"].default_value = (1.0, 0.0, 0.0, 1.0)
        self.high.data.materials.append(mat)
        nodes, links = len(mat.node_tree.nodes), len(mat.node_tree.links)
        bpy.context.scene.cycles.samples = 77
        engine = bpy.context.scene.render.engine
        bpy.context.view_layer.objects.active = self.cutter
        result = self.bake(maps=["ao", "curvature", "base_color", "roughness", "metallic", "material_id"])

        def typical(kind):
            # Unused texels are black, so take the median of the covered ones.
            data = pixels(result["files"][kind]).reshape(-1, 3)
            return np.median(data[covered], axis=0)
        covered = pixels(result["files"]["material_id"]).reshape(-1, 3).max(axis=1) > 0.1
        self.assertGreater(covered.mean(), 0.3)
        np.testing.assert_allclose(typical("roughness"), 0.25, atol=0.02)
        np.testing.assert_allclose(typical("metallic"), 1.0, atol=0.02)
        np.testing.assert_allclose(typical("base_color"), (1, 0, 0), atol=0.02)
        curvature = pixels(result["files"]["curvature"]).reshape(-1, 3)[covered][:, 0]
        self.assertAlmostEqual(float(np.median(curvature)), 0.5, delta=0.05)
        self.assertGreater(float(curvature.max()), 0.6)

        self.assertEqual((len(mat.node_tree.nodes), len(mat.node_tree.links)), (nodes, links))
        self.assertEqual(bpy.context.scene.cycles.samples, 77)
        self.assertEqual(bpy.context.scene.render.engine, engine)
        self.assertEqual(bpy.context.view_layer.objects.active, self.cutter)
        self.assertTrue(self.cutter.hide_render)
        self.assertFalse(self.high.hide_render)
        self.assertNotIn("MCP_Bake_Target", bpy.data.images)

    def test_normal_map_is_16_bit(self):
        self.low()
        with open(self.bake()["files"]["normal"], "rb") as f:
            self.assertEqual(struct.unpack(">IIB", f.read(25)[16:]), (RES, RES, 16))

    def test_rebake_only_when_changed(self):
        self.low()
        self.ok("apply_bevel_shader", object_names=["Part_high"], width_mm=50)
        path = self.bake(assign_material=True)["files"]["normal"]
        self.assertEqual(bpy.data.objects["Part_low"].material_slots[0].material.name, "Part_low_Baked")
        self.assertFalse(self.ok("rebake_maps", low_object="Part_low")["rebaked"])
        before = pixels(path)
        self.cutter.location.x = 0.3
        bpy.context.view_layer.update()
        self.assertTrue(self.ok("rebake_maps", low_object="Part_low")["rebaked"])
        self.assertGreater(float(abs(pixels(path) - before).max()), 0.1)
        self.assertFalse(self.ok("rebake_maps", low_object="Part_low")["rebaked"])
        self.ok("apply_bevel_shader", object_names=["Part_high"], width_mm=100)
        self.assertTrue(self.ok("rebake_maps", low_object="Part_low")["rebaked"])
        os.remove(path)
        self.assertTrue(self.ok("rebake_maps", low_object="Part_low")["rebaked"])

    def test_bevel_removal_and_shared_materials(self):
        mat = bpy.data.materials.new("Shared")
        tree = mcp._enable_nodes(mat)
        shader = mcp._principled_behind(mcp._surface_output(tree))
        bump = tree.nodes.new('ShaderNodeBump')
        tree.links.new(bump.outputs["Normal"], shader.inputs["Normal"])
        self.high.data.materials.append(mat)
        self.cutter.data.materials.append(mat)
        self.ok("apply_bevel_shader", object_names=["Part_high"])
        self.assertNotIn(mcp.BEVEL_NODE, tree.nodes)
        own = self.high.material_slots[0].material
        bevel = own.node_tree.nodes[mcp.BEVEL_NODE]
        self.assertEqual(bevel.inputs["Normal"].links[0].from_node.type, 'BUMP')
        self.ok("apply_bevel_shader", object_names=["Part_high"], remove=True)
        self.assertNotIn(mcp.BEVEL_NODE, own.node_tree.nodes)
        normal = mcp._principled_behind(mcp._surface_output(own.node_tree)).inputs["Normal"]
        self.assertEqual(normal.links[0].from_node.type, 'BUMP')

    def test_errors(self):
        self.low()
        bad = [
            ("bake_maps", {"low_object": "Nope", "output_dir": self.dir}, "not found"),
            ("bake_maps", {"low_object": "Part_low"}, "output_dir"),
            ("bake_maps", {"low_object": "Part_low", "output_dir": self.dir, "maps": ["shiny"]}, "Unknown maps"),
            ("bake_maps", {"low_object": "Part_low", "output_dir": self.dir, "resolution": 99999}, "resolution"),
            ("bake_maps", {"low_object": "Part_low", "output_dir": self.dir, "high_objects": ["Part_low"]}, "low poly"),
            ("rebake_maps", {"low_object": "Part_low"}, "no stored bake settings"),
            ("prepare_low_poly", {"source_object": "Part_high"}, "already exists"),
            ("apply_bevel_shader", {"object_names": ["Part_high"], "mask_attribute": "x"}, "no attribute"),
        ]
        for command, params, text in bad:
            result = self.call(command, **params)
            self.assertEqual(result["status"], "error", command)
            self.assertIn(text, result["message"])
        bpy.data.objects["Part_low"].data.uv_layers.remove(bpy.data.objects["Part_low"].data.uv_layers[0])
        self.assertIn("UV map", self.call("bake_maps", low_object="Part_low", output_dir=self.dir)["message"])

    def test_csg_default_solver(self):
        self.high.modifiers.clear()
        result = self.ok("apply_scene_csg", operation="difference", target_object="Part_high",
                         operand_object="Cutter", solver="FAST")
        self.assertGreater(result["polygons"], 6)

    def test_socket_requests_run_on_the_main_thread(self):
        self.low()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        mcp.start_server(port=port)
        seen, reply = [], {}
        original = mcp.MAIN_THREAD_COMMANDS["rebake_maps"]
        mcp.MAIN_THREAD_COMMANDS["rebake_maps"] = lambda p: seen.append(threading.current_thread()) or original(p)

        def client():
            with socket.create_connection(("127.0.0.1", port)) as c:
                c.sendall(json.dumps({"type": "rebake_maps", "params": {"low_object": "Part_low"}}).encode() + b"\n")
                reply.update(json.loads(c.makefile().readline()))
        try:
            thread = threading.Thread(target=client)
            thread.start()
            deadline = time.monotonic() + 10
            while thread.is_alive() and time.monotonic() < deadline:
                mcp.pump_main_queue()
                time.sleep(0.01)
            self.assertEqual(seen, [threading.main_thread()])
            self.assertIn("no stored bake settings", reply["message"])
        finally:
            mcp.MAIN_THREAD_COMMANDS["rebake_maps"] = original
            mcp.stop_server()


if __name__ == "__main__":
    outcome = unittest.main(argv=[sys.argv[0]], exit=False, verbosity=2).result
    sys.stdout.flush()
    sys.exit(0 if outcome.wasSuccessful() else 1)
