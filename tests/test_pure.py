import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sdcolab import installer as ins
from sdcolab.config import UIS, Config
from sdcolab.downloader import classify, parse_civitai, parse_entries, with_token
from sdcolab.util import CommandError, brief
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

    def test_extension_lines(self):
        urls, bad = ins.parse_extension_lines(
            "# c\n!git clone https://codeberg.org/a/b\ngit clone https://github.com/x/y.git\nhttps://h.co/z\nbasura\n")
        self.assertEqual(urls, ["https://codeberg.org/a/b", "https://github.com/x/y.git", "https://h.co/z"])
        self.assertEqual(bad, ["basura"])

    def test_detect_python_and_default_kind(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "modules"; f.mkdir()
            (f / "launch_utils.py").write_text("This program is tested with 3.12 Python and supports 3.11 to 3.14")
            self.assertEqual(ins.detect_python(Path(t)), "3.12")
            self.assertEqual(ins.detect_python(Path(t) / "nada"), "")
        self.assertEqual(parse_entries("123", "lora")[0].kind, "lora")
        self.assertEqual(parse_entries("vae::123", "lora")[0].kind, "vae")

    def test_brief(self):
        e = CommandError(["git", "clone", "u"], 128, "x\nfatal: repository not found\n")
        self.assertIn("fatal: repository not found", brief(e))
        self.assertIn("rc=128", brief(e))

    def test_reforge_defaults(self):
        self.assertEqual(UIS["reforge"].python, "3.12")
        from sdcolab.config import EXTENSIONS
        self.assertIn("codeberg.org", EXTENSIONS["reactor"].url)
        self.assertEqual(EXTENSIONS["latent_modifier"].only_for, ("reforge",))

    def test_ui_env(self):
        import os
        old = {k: os.environ.get(k) for k in ("MPLBACKEND", "PYTHONPATH", "UV_SYSTEM_PYTHON")}
        try:
            os.environ.update({"MPLBACKEND": "module://matplotlib_inline.backend_inline",
                               "PYTHONPATH": "/env/python", "UV_SYSTEM_PYTHON": "1"})
            env = ins.ui_env()
            self.assertEqual(env["MPLBACKEND"], "agg")
            self.assertNotIn("PYTHONPATH", env)
            self.assertNotIn("UV_SYSTEM_PYTHON", env)
        finally:
            for k, v in old.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def test_zrok_real_log_line(self):
        line = ('{"time":"2026-12-10T03:43:41Z","level":"INFO","msg":"access your zrok share at the following '
                'endpoints:\\n fsuwlczknrop.shares.zrok.io"}')
        self.assertEqual(extract_zrok_url(line), "https://fsuwlczknrop.shares.zrok.io")
        self.assertIsNone(extract_zrok_url('{"time":"x","level":"INFO","msg":"enabled"}'))

    def test_dedupe_args_and_regional(self):
        from sdcolab.config import EXTENSIONS
        cfg = Config(ui="reforge", extra_args="--enable-insecure-extension-access --theme dark --xformers")
        line = ins.build_commandline(UIS["reforge"], cfg)
        self.assertEqual(line.count("--enable-insecure-extension-access"), 1)
        self.assertIn("--theme dark", line)
        self.assertEqual(EXTENSIONS["regional_prompter"].only_for, ("a1111",))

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
