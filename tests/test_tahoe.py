"""Native style publication must use only the approved preview."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/icon-creator/scripts"))
import vector_series as vs


class TestNativePublish(unittest.TestCase):
    def test_reject_change_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"icons").mkdir()
            (root/"NOTICE.txt").write_bytes(b"notice")
            (root/"icons/Test.ico").write_bytes(b"changed")
            series = {"icons":{"Test":{}},"sizes":[48]}
            manifest = dict(series,style="tahoe",hashes={"Test":vs.digest(b"original")},notice=vs.digest(b"notice"))
            (root/"manifest.json").write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):
                vs.publish(root,"tahoe",series,root,False)
            self.assertFalse((root/"tahoe").exists())

    def test_no_raster_in_emblem(self):
        for raw in ['<svg><image href="x.png"/></svg>', '<svg><use href="remote.svg"/></svg>',
                    '<svg><script/></svg>', '<svg><style>path {fill:url(data:image/png;base64,abc)}</style></svg>']:
            self.assertFalse(vs.vector_art.vector_only(raw))
