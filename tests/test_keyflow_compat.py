"""Unit tests for Keyflow (.kf) <-> AbsentMotion (.xml / .absproj) compatibility fixes."""

from __future__ import annotations

import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from amx_cli.keyflow_compat import export_kf_project, import_kf_project


class KeyflowCompatRegressionTests(unittest.TestCase):
    def test_vector_export_centers_contours_and_expands_wide_paths(self) -> None:
        xml_content = """<scene title="vec_test" width="1080" height="1080" fps="30" totalTime="3000" bgcolor="#ff000000">
  <shape id="10" label="Wide_Sprocket" startTime="0" endTime="3000" fillType="color" s=".path" threeD="true">
    <transform>
      <location value="740.00,540.00,0.00"/>
    </transform>
    <fillColor value="#ffffffff"/>
    <path d="M -832 -7 L 832 -7 L 832 7 L -832 7 Z" closed="true"/>
  </shape>
  <shape id="11" label="Crescent" startTime="0" endTime="3000" fillType="color" s=".path">
    <transform>
      <location value="540.00,540.00,0.00"/>
    </transform>
    <fillColor value="#fff3f1ed"/>
    <path d="M 9.67 -99.53 A 100.0 100.0 0 1 0 87.33 48.72 A 84.0 84.0 0 0 1 9.67 -99.53 Z" closed="true"/>
  </shape>
</scene>"""
        with tempfile.TemporaryDirectory() as td:
            xml_path = Path(td) / "scene.xml"
            kf_path = Path(td) / "out.kf"
            xml_path.write_text(xml_content, encoding="utf-8")
            export_kf_project(xml_path, kf_path)

            with zipfile.ZipFile(kf_path) as zf:
                proj = json.loads(zf.read("project.json"))

            by_name = {ly["name"]: ly for ly in proj["layers"]}
            for name in ("Wide_Sprocket", "Crescent"):
                ly = by_name[name]
                self.assertEqual(ly["type"], "VECTOR")
                c = ly["content"]
                w, h = c["width"], c["height"]
                cs = c["contours"]
                self.assertTrue(cs)
                xs = [float(v) for ct in cs for v in ct["v"][0::6]]
                ys = [float(v) for ct in cs for v in ct["v"][1::6]]
                self.assertGreaterEqual(min(xs), 0.0)
                self.assertLessEqual(max(xs), float(w))
                self.assertGreaterEqual(min(ys), 0.0)
                self.assertLessEqual(max(ys), float(h))

            wide_id = by_name["Wide_Sprocket"]["id"]
            wide_w = by_name["Wide_Sprocket"]["content"]["width"]
            self.assertGreaterEqual(wide_w, 1696)
            tx = float(proj["transformX"][wide_id])
            # AM x=740 -> relative to canvas center 540 is +200; tx + width*0.5 == +200
            self.assertAlmostEqual(tx + wide_w * 0.5, 200.0, places=2)

    def test_vector_import_shifts_contour_v_to_origin_without_path_data(self) -> None:
        proj = {
            "width": 1080,
            "height": 1080,
            "fps": 30,
            "durationMs": 2000,
            "layers": [
                {
                    "id": "v1",
                    "name": "Box_Vector",
                    "type": "VECTOR",
                    "inPointMs": 0,
                    "outPointMs": 2000,
                    "content": {
                        "kind": "VECTOR",
                        "width": 200,
                        "height": 100,
                        "fillColor": 0xFFFFFFFF,
                        "contours": [
                            {
                                "closed": True,
                                "v": [
                                    50.0, 25.0, 0.0, 0.0, 0.0, 0.0,
                                    150.0, 25.0, 0.0, 0.0, 0.0, 0.0,
                                    150.0, 75.0, 0.0, 0.0, 0.0, 0.0,
                                    50.0, 75.0, 0.0, 0.0, 0.0, 0.0,
                                ],
                            }
                        ],
                    },
                }
            ],
            "transformX": {"v1": "-100"},
            "transformY": {"v1": "-50"},
            "anchorX": {"v1": "0.5"},
            "anchorY": {"v1": "0.5"},
        }
        with tempfile.TemporaryDirectory() as td:
            kf_path = Path(td) / "in.kf"
            xml_path = Path(td) / "out.xml"
            with zipfile.ZipFile(kf_path, "w") as zf:
                zf.writestr("project.json", json.dumps(proj))
            import_kf_project(kf_path, xml_path)

            root = ET.parse(xml_path).getroot()
            sh = root.find(".//shape")
            self.assertIsNotNone(sh)
            assert sh is not None
            p_el = sh.find("path")
            self.assertIsNotNone(p_el)
            assert p_el is not None
            # Must NOT emit both path/@d and <contour> children (AbsentMotion XORs duplicates)
            self.assertIsNone(p_el.attrib.get("d"))
            contours = p_el.findall("contour")
            self.assertEqual(len(contours), 1)
            d_attr = contours[0].attrib.get("d", "")
            self.assertIn("M -50.000 -25.000", d_attr)
            self.assertIn("L 50.000 25.000", d_attr)

    def test_swing_export_and_import_use_keyflow_speed_and_angle(self) -> None:
        xml_content = """<scene title="swing_test" width="1080" height="1080" fps="30" totalTime="3000" bgcolor="#ff000000">
  <nullobj id="10" label="Cam_Rig" startTime="0" endTime="3000">
    <transform><location value="540.00,540.00,0.00"/></transform>
    <effect id="absent.swing">
      <property name="freq" type="float" value="0.24"/>
      <property name="angle1" type="angle" value="-0.42"/>
      <property name="angle2" type="angle" value="0.42"/>
      <property name="phase" type="float" value="15.0"/>
    </effect>
  </nullobj>
  <camera id="11" label="Cam" startTime="0" endTime="3000" parent="10" type="perspective">
    <fov value="60.0"/>
    <transform><location value="0.00,0.00,-1150.00"/></transform>
  </camera>
</scene>"""
        with tempfile.TemporaryDirectory() as td:
            xml_in = Path(td) / "in.xml"
            kf_path = Path(td) / "swing.kf"
            xml_rt = Path(td) / "rt.xml"
            xml_in.write_text(xml_content, encoding="utf-8")
            export_kf_project(xml_in, kf_path)

            with zipfile.ZipFile(kf_path) as zf:
                proj = json.loads(zf.read("project.json"))

            fx_list = proj["fx"]["null_10"]
            self.assertEqual(len(fx_list), 1)
            sw_vals = fx_list[0]["values"]
            self.assertEqual(fx_list[0]["specId"], "swing")
            self.assertAlmostEqual(sw_vals["speed"], 0.24, places=4)
            self.assertAlmostEqual(sw_vals["angle"], 0.42, places=4)
            self.assertAlmostEqual(sw_vals["phase"], 15.0, places=4)
            self.assertAlmostEqual(sw_vals["decay"], 0.0, places=4)
            self.assertNotIn("angle1", sw_vals)
            self.assertNotIn("angle2", sw_vals)
            self.assertNotIn("freq", sw_vals)

            import_kf_project(kf_path, xml_rt)
            rt_root = ET.parse(xml_rt).getroot()
            null_el = rt_root.find(".//nullobj[@label='Cam_Rig']")
            self.assertIsNotNone(null_el)
            assert null_el is not None
            props = {p.attrib["name"]: float(p.attrib["value"]) for p in null_el.findall("./effect[@id='absent.swing']/property")}
            self.assertAlmostEqual(props["freq"], 0.24, places=3)
            self.assertAlmostEqual(props["angle1"], -0.42, places=3)
            self.assertAlmostEqual(props["angle2"], 0.42, places=3)
            self.assertAlmostEqual(props["phase"], 15.0, places=3)

    def test_flip_export_maps_to_kf_rotate_channels(self) -> None:
        xml_content = """<scene title="flip_test" width="1080" height="1080" fps="30" totalTime="2000" bgcolor="#ff000000">
  <shape id="20" label="Moon" startTime="0" endTime="2000" fillType="color" s=".circle" threeD="true">
    <transform><location value="540.00,540.00,0.00"/></transform>
    <fillColor value="#ffffffff"/>
    <property name="size" type="vec2" value="100,100"/>
    <effect id="absent.flip">
      <property name="rotX" type="angle" value="0.0"/>
      <property name="rotY" type="angle">
        <kf t="0.0" v="-78.0"/>
        <kf t="0.5" v="0.0" e="cubicBezier 0.25 0.1 0.25 1.0"/>
        <kf t="1.0" v="12.0" e="cubicBezier 0.25 0.1 0.25 1.0"/>
      </property>
      <property name="rotZ" type="angle" value="0.0"/>
    </effect>
  </shape>
</scene>"""
        with tempfile.TemporaryDirectory() as td:
            xml_path = Path(td) / "flip.xml"
            kf_path = Path(td) / "flip.kf"
            xml_path.write_text(xml_content, encoding="utf-8")
            export_kf_project(xml_path, kf_path)

            with zipfile.ZipFile(kf_path) as zf:
                proj = json.loads(zf.read("project.json"))

            self.assertIn("layer_20", proj["kfRotateY"])
            kry = proj["kfRotateY"]["layer_20"]
            self.assertEqual([k["v"] for k in kry], [-78.0, 0.0, 12.0])
            # Keyflow LNnFHqt->rj2oTU parses these 8 transform maps with Kotlin String.toIntOrNull(10)!!
            for mkey in ("transformX", "transformY", "transformZ", "scale", "scaleY", "rotate", "rotateX", "rotateY"):
                for lid, sval in (proj.get(mkey) or {}).items():
                    self.assertRegex(str(sval), r"^-?\d+$", f"{mkey}[{lid}]={sval!r} must be base-10 integer string")


if __name__ == "__main__":
    unittest.main()
