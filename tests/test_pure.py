import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sdcolab import installer as ins
from sdcolab.config import UIS, Config
from sdcolab.downloader import classify, parse_civitai, parse_entries, with_token
from sdcolab.tunnel import extract_zrok_url, pick_asset


class Pure(unittest.TestCase):
    def test_parse_civitai(self):
        self.assertEqual(parse_civitai("9208"), (9208, None))
        self.assertEqual(parse_civitai("https://civitai.com/api/download/models/94057?type=Model"), (94057, None))
        self.assertEqual(parse_civitai("https://civitai.com/models/7808?modelVersionId=9208"), (9208, 7808))
        self.assertEqual(parse_civitai("https://civitai.com/models/7808/easynegative"), (None, 7808))
        self.assertEqual(parse_civitai("https://huggingface.co/x/y.safetensors"), (None, None))

    def test_with_token(self):
        self.assertEqual(with_token("https://civitai.com/api/download/models/1", "K"),
                         "https://civitai.com/api/download/models/1?token=K")
        self.assertIn("&token=K", with_token("https://civitai.com/api/download/models/1?type=Model", "K"))
        self.assertEqual(with_token("https://huggingface.co/a", "K"), "https://huggingface.co/a")
        self.assertEqual(with_token("https://civitai.com/x", ""), "https://civitai.com/x")

    def test_entries(self):
        es = parse_entries("# c\n\nlora::12345\nhttps://h.co/a.safetensors|mi.safetensors\nvae::https://h.co/v.pt\n")
        self.assertEqual([(e.kind, e.ref, e.filename) for e in es],
                         [("lora", "12345", None), (None, "https://h.co/a.safetensors", "mi.safetensors"),
                          ("vae", "https://h.co/v.pt", None)])

    def test_classify(self):
        self.assertEqual(classify("LORA"), "lora")
        self.assertIsNone(classify("Poses"))

    def test_zrok(self):
        self.assertEqual(extract_zrok_url("access your zrok share at: https://abc123.share.zrok.io"),
                         "https://abc123.share.zrok.io")
        self.assertIsNone(extract_zrok_url("nothing here"))
        self.assertEqual(pick_asset(["zrok_1.0.0_linux_arm64.tar.gz", "zrok_1.0.0_linux_amd64.tar.gz"]),
                         "zrok_1.0.0_linux_amd64.tar.gz")

    def test_cmdline_and_misc(self):
        cfg = Config(ui="neo", gradio_auth="u:p q", extra_args="--foo")
        cfg.validate()
        line = ins.build_commandline(UIS["neo"], cfg)
        self.assertIn("--port 7860", line)
        self.assertIn("'u:p q'", line)
        self.assertTrue(line.endswith("--foo"))
        self.assertTrue(ins.is_sha("a1b2c3d"))
        self.assertFalse(ins.is_sha("main"))
        self.assertEqual(ins.repo_name("https://github.com/a/b.git"), "b")
        with self.assertRaises(ValueError):
            Config(ui="nope").validate()

    def test_link_shared(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            ui, shared = root / "ui", root / "shared"
            (ui / "models/Lora").mkdir(parents=True)
            (ui / "models/Lora/a.safetensors").write_text("x")
            ins.link_shared(ui, shared)
            ins.link_shared(ui, shared)  # idempotente
            self.assertTrue((ui / "models/Lora").is_symlink())
            self.assertTrue((shared / "models/Lora/a.safetensors").is_file())
            self.assertTrue((ui / "embeddings").is_symlink())


if __name__ == "__main__":
    unittest.main()
