"""Tests verifying removal of camera, velocity, motion, and decorative slop presets."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from amx_cli import creative_tools, editing_tools, mcp_server, motion_gen, scene_ops


class PresetRemovalTests(unittest.TestCase):
    def test_removed_module_symbols_and_enums(self) -> None:
        for attr in (
            "CAMERA_MOVE_PRESETS",
            "CAMERA_CHOREOGRAPHIES",
            "build_camera_choreography_waypoints",
            "build_camera_sequence_waypoints",
            "build_velocity_rig",
        ):
            self.assertFalse(hasattr(motion_gen, attr), f"motion_gen still exposes {attr}")

        for attr in ("MOTION_PRESETS", "apply_motion_preset"):
            self.assertFalse(hasattr(scene_ops, attr), f"scene_ops still exposes {attr}")

        self.assertEqual(creative_tools.VECTOR_GEN_KINDS, ("waveform",))

    def test_camera3d_rig_defaults_and_custom_waypoints_only(self) -> None:
        rig = motion_gen.build_camera3d_rig(
            [(0.0, -80.0, 20.0, -40.0, -2.0, 1.0, -4.0, 44.0), (1.0, 90.0, -20.0, -240.0, 2.0, -1.0, 4.0, 42.0)],
            dur_sec=4.0,
        )
        self.assertEqual(rig["shakeMode"], "none")
        self.assertFalse(rig["hasFocusBlur"])
        self.assertNotIn("absent.swing", rig["xml"])
        self.assertNotIn("absent.oscillate", rig["xml"])
        self.assertNotIn("<focus-blur", rig["xml"])

        with self.assertRaises(ValueError):
            motion_gen.build_camera3d_rig(
                [(0.0, 0, 0, 0, 0), (1.0, 10, 0, -100, 0)],
                shake_mode="subtle",
            )
        with self.assertRaises(ValueError):
            motion_gen.build_camera3d_rig(
                [(0.0, 0, 0, 0, 0), (1.0, 10, 0, -100, 0)],
                shake_mode="handheld",
            )

    def test_batch_ops_reject_removed_presets_and_build_custom_rig(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sc = Path(td) / "scene.xml"
            with self.assertRaises(ValueError):
                scene_ops.apply_batch_ops(
                    sc, sc,
                    [{"action": "add-rig", "rig_type": "camera3d", "move": "dolly-in"}],
                    init=True,
                )
            with self.assertRaises(ValueError):
                scene_ops.apply_batch_ops(
                    sc, sc,
                    [{"action": "add-rig", "rig_type": "camera3d", "choreography": "orbit_thirds"}],
                    init=True,
                )
            with self.assertRaises(ValueError):
                scene_ops.apply_batch_ops(
                    sc, sc,
                    [{"action": "add-rig", "rig_type": "velocity", "beats_ms": [0, 500, 1000]}],
                    init=True,
                )
            with self.assertRaises(ValueError):
                scene_ops.apply_batch_ops(
                    sc, sc,
                    [{"action": "add-captions", "items": [{"start_ms": 0, "end_ms": 1000, "text": "HI", "motion": "pop-in"}]}],
                    init=True,
                )

            res = scene_ops.apply_batch_ops(
                sc, sc,
                [
                    {"action": "set-scene", "width": 1080, "height": 1080, "fps": 30, "dur": 4.0},
                    {
                        "action": "add-rig",
                        "rig_type": "camera3d",
                        "waypoints": [[0.0, -90, 15, -50, -2, 1, -3], [1.0, 80, -15, -260, 2, -1, 3]],
                        "save_as": "rig",
                    },
                ],
                init=True,
                validate=True,
            )
            self.assertEqual(res["opsExecuted"], 2)
            self.assertNotIn("motion", scene_ops.get_batch_schema()["actions"])

    def test_scene_init_empty_by_default_and_vector_gen_requires_audio(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_xml = Path(td) / "init.xml"
            editing_tools.generate_scene_xml(out_xml)
            root = ET.parse(out_xml).getroot()
            self.assertEqual(len(list(root)), 0)

            with self.assertRaises(ValueError):
                creative_tools.generate_vector_svg(kind="waveform", out_svg=Path(td) / "w.svg", audio_path=None)
            with self.assertRaises(ValueError):
                creative_tools.generate_vector_svg(kind="crop_marks", out_svg=Path(td) / "c.svg")

    def test_mcp_schemas_and_cli_help(self) -> None:
        tools = {t["name"]: t for t in mcp_server.TOOLS}
        rig_props = tools["amx_build_rig"]["inputSchema"]["properties"]
        self.assertNotIn("move", rig_props)
        self.assertNotIn("sequence", rig_props)
        self.assertNotIn("choreography", rig_props)
        self.assertEqual(rig_props["type"]["enum"], ["camera3d"])
        self.assertEqual(rig_props["shake_mode"]["enum"], ["none", "impact"])

        layer_actions = tools["amx_layer_ops"]["inputSchema"]["properties"]["action"]["enum"]
        self.assertNotIn("motion", layer_actions)

        vec_schema = tools["amx_vector_gen"]["inputSchema"]
        self.assertEqual(vec_schema["properties"]["kind"]["enum"], ["waveform"])
        self.assertEqual(vec_schema["required"], ["out", "audio"])

        proc = subprocess.run(
            [sys.executable, "-m", "amx_cli", "rig", "--help"],
            capture_output=True, text=True, check=True,
        )
        self.assertIn("--waypoints", proc.stdout)
        self.assertNotIn("--move", proc.stdout)
        self.assertNotIn("--choreography", proc.stdout)


if __name__ == "__main__":
    unittest.main()
