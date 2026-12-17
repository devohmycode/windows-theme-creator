"""Regression coverage for native previews with old PNG mappings."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/icon-creator/scripts"))
import folder_icons as fi
import paths
import prototype
import vector_art
import styles_drawn


class TestVectorArtwork(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr, paths, "_current", paths._current)
        self.root = paths.set_root(tmp.name)
        (self.root/"_source").mkdir()
        common = {"art_sources":{"test":{"dir":".","file":"{name}.svg"}},
                  "art":{"Brand":"test:mark","Invalid":"test:bad"}}
        imports = {s:{"icons":{"Brand":"missing.png"}} for s in styles_drawn.STYLES}
        imports["captivacolor"] = common
        (self.root/"_source/series.json").write_text(json.dumps({"imports":imports}))
        (self.root/"mark.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><circle r="4"/></svg>')
        (self.root/"bad.svg").write_text('<svg><image href="data:image/png;base64,AAAA"/></svg>')

    def test_only_vector_logos(self):
        for style in styles_drawn.STYLES:
            self.assertTrue(vector_art.select(style,"Brand","tile")[1].startswith("data:image/svg+xml;"))
            self.assertIsNone(vector_art.select(style,"Invalid","tile"))
            self.assertIsNone(vector_art.select(style,"Unknown","tile"))

    def test_legacy_mapping_ignored(self):
        jobs = [(s,"Brand",dict(emblem="text",color="#ff8800",shape="tile")) for s in styles_drawn.STYLES]
        with patch.object(prototype,"render",return_value={}) as render:
            prototype.render_icons(fi,self.root,jobs,[48])
        items = render.call_args.args[0]
        self.assertEqual(len(items),2)
        for _,_,svg in items:
            self.assertIn("data:image/svg+xml;",svg)
            self.assertNotIn(".png",svg)

    def test_preview_prepares_only_requested_sizes(self):
        jobs = [("flat", "Brand", dict(emblem="text", color="#ff8800", shape="tile"))]
        with patch.object(prototype, "render", return_value={}) as render, \
                patch.object(fi, "icon_svg", wraps=fi.icon_svg) as svg:
            prototype.render_icons(fi, self.root, jobs, [16, 45, 48, 512])
        self.assertEqual([call.args[0] for call in svg.call_args_list], [16, 48, 256])
        self.assertEqual([item[1] for item in render.call_args.args[0]], [16, 45, 48, 512])

    def test_project_emblems(self):
        for style in styles_drawn.STYLES:
            emb = fi.find_emblem(self.root,"text")
            with patch.object(vector_art,"emblem", wraps=vector_art.emblem) as draw:
                fi.icon_svg(48,style,"#4939da",emb,"folder","Custom")
                draw.assert_called_once()
