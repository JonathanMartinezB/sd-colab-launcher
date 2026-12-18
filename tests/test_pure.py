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


def _w(path, data):
    path.write_bytes(data)
    return path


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
        self.assertNotIn("latent_modifier", EXTENSIONS)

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

    def test_validate_download_and_ext(self):
        from sdcolab.downloader import validate_download, with_extension
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            html = t / "m.safetensors"; html.write_bytes(b"<!DOCTYPE html><html>login</html>" * 50)
            self.assertIn("HTML", validate_download(html))
            hdr = b'{"a":1}'
            good = t / "g.safetensors"; good.write_bytes(len(hdr).to_bytes(8, "little") + hdr + b"x" * 100)
            self.assertIsNone(validate_download(good))
            self.assertIn("incompleto", validate_download(good, expected_kb=10_000))
            trunc = t / "t.safetensors"; trunc.write_bytes((10**6).to_bytes(8, "little") + b"{" + b"x" * 20)
            self.assertIn("inválida", validate_download(trunc))
            pt = t / "e.pt"; pt.write_bytes(b"PK\x03\x04" + b"0" * 100)
            self.assertIsNone(validate_download(pt))
            self.assertIn("no parece", validate_download(_w(t / "x.ckpt", b"hola mundo")))
            self.assertIn("vacío", validate_download(_w(t / "z.pt", b"")))
        self.assertEqual(with_extension("model", "SafeTensor", "checkpoint"), "model.safetensors")
        self.assertEqual(with_extension("emb", "PickleTensor", "embedding"), "emb.pt")
        self.assertEqual(with_extension("a.safetensors", "PickleTensor", None), "a.safetensors")

    def test_check_builtin_latent(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            r = ins.check_builtin_latent(t, "reforge")
            self.assertFalse(r.ok)
            self.assertIn("Classic UNet Tweaks", r.detail)
            d = t / "extensions-builtin" / "forge_unet_tweaks"; d.mkdir(parents=True)
            self.assertTrue(ins.check_builtin_latent(t, "reforge").ok)
            self.assertFalse(ins.check_builtin_latent(t, "a1111").ok)

    def test_reactor_state_without_deps(self):
        st = ins._reactor_state(Path(sys.executable))
        self.assertFalse(ins._reactor_ok(st))
        self.assertTrue(ins._reactor_ok({"onnx": "1.16.1", "insightface": "0.7.3", "onnx_import": True}))
        self.assertFalse(ins._reactor_ok({"onnx": "1.23.2", "insightface": "2.1", "onnx_import": False}))

    def test_civitai_mirrors(self):
        from sdcolab.downloader import CIVITAI_HOSTS, is_civitai
        for u in ("https://civitai.red/api/download/models/777", "https://civitai.green/models/5?modelVersionId=9",
                  "https://www.civitai.com/models/1", "civitai.red/models/3"):
            self.assertTrue(is_civitai(u), u)
        self.assertFalse(is_civitai("https://huggingface.co/a/b.safetensors"))
        self.assertEqual(parse_civitai("https://civitai.red/api/download/models/777?type=Model"), (777, None))
        self.assertEqual(parse_civitai("https://civitai.red/models/123456/x?modelVersionId=789012"), (789012, 123456))
        self.assertIn("&token=K", with_token("https://civitai.red/api/download/models/1?type=Model", "K"))
        self.assertEqual(with_token("https://evil.example/civitai.red/x", "K"), "https://evil.example/civitai.red/x")
        self.assertIn("civitai.red", CIVITAI_HOSTS)

    def test_filename_guessing(self):
        from sdcolab.downloader import filename_from_disposition, filename_from_location
        self.assertEqual(filename_from_disposition('attachment; filename="modelo_v1.safetensors"'), "modelo_v1.safetensors")
        self.assertEqual(filename_from_disposition("attachment; filename*=UTF-8''mi%20lora.safetensors"), "mi lora.safetensors")
        loc = ("https://x.r2.cloudflarestorage.com/12345?response-content-disposition="
               "attachment%3B%20filename%3D%22dreamshaper.safetensors%22&X-Amz-Signature=abc")
        self.assertEqual(filename_from_location(loc), "dreamshaper.safetensors")
        self.assertIsNone(filename_from_location("https://h.co/12345"))

    def test_sniff_and_repair(self):
        from sdcolab.downloader import repair_names, sniff_extension
        hdr = b'{"a":1}'
        st = len(hdr).to_bytes(8, "little") + hdr + b"x" * 50
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            ck = t / "models/Stable-diffusion"; ck.mkdir(parents=True)
            em = t / "embeddings"; em.mkdir()
            _w(ck / "12345", st)                       # safetensors sin extensión
            _w(em / "999", b"PK\x03\x04" + b"0" * 40)  # embedding zip
            _w(ck / "666", b"<html>login</html>")      # basura
            _w(ck / "ok.safetensors", st)              # no se toca
            msgs = repair_names(t, online=False)
            self.assertTrue((ck / "12345.safetensors").is_file())
            self.assertTrue((em / "999.pt").is_file())
            self.assertTrue((ck / "666").is_file())
            self.assertTrue((ck / "ok.safetensors").is_file())
            self.assertEqual(len(msgs), 3)
            self.assertTrue(any("666" in m and "✘" in m for m in msgs))
            self.assertEqual(sniff_extension(ck / "ok.safetensors"), ".safetensors")
            self.assertEqual(sniff_extension(em / "999.pt", "checkpoint"), ".ckpt")

    def test_neo_links_text_encoder_and_adaptive(self):
        import importlib
        R = importlib.import_module("sdcolab.run")
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            ui, shared = root / "ui", root / "shared"
            ui.mkdir()
            ins.link_shared(ui, shared, "neo")
            self.assertTrue((ui / "models/text_encoder").is_symlink())
            self.assertTrue((ui / "models/embeddings").is_symlink())   # Neo: embeddings dentro de models
            self.assertTrue((ui / "embeddings").is_symlink())
            self.assertEqual((ui / "models/embeddings").resolve(), (shared / "embeddings").resolve())
            r = ins.install_adaptive_ui(ui)
            self.assertTrue(r.ok)
            self.assertTrue((ui / "extensions/colab-adaptive-ui/style.css").is_file())
            self.assertTrue((ui / "extensions/colab-adaptive-ui/javascript/adaptive_gallery.js").is_file())
        self.assertEqual(parse_entries("12", "text_encoder")[0].kind, "text_encoder")
        self.assertIn("text_encoder", UIS and __import__("sdcolab.config", fromlist=["x"]).SHARED_SUBDIRS)
        self.assertTrue(R._NEW_FAMILIES.search("krea2_turbo_fp8_scaled.safetensors"))
        self.assertTrue(R._NEW_FAMILIES.search("Moss-Image.safetensors"))
        self.assertTrue(R._NEW_FAMILIES.search("z_image_turbo_bf16.safetensors"))
        self.assertFalse(R._NEW_FAMILIES.search("dreamshaper_8.safetensors"))

    def test_outputs_sync_and_zip(self):
        import importlib, os, time as _t, zipfile
        R = importlib.import_module("sdcolab.run")
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            src, dst = t / "outputs", t / "drive"
            (src / "txt2img-images/2026-12-11").mkdir(parents=True)
            a = src / "txt2img-images/2026-12-11/00001.png"; a.write_bytes(b"A" * 10)
            self.assertEqual(R.sync_tree(src, dst), 1)
            self.assertEqual(R.sync_tree(src, dst), 0)                      # sin cambios no recopia
            a.write_bytes(b"B" * 20)
            self.assertEqual(R.sync_tree(src, dst), 1)                      # cambió el tamaño
            (src / "x.png").write_bytes(b"C")
            self.assertEqual(R.sync_tree(src, dst), 1)
            self.assertEqual((dst / "txt2img-images/2026-12-11/00001.png").read_bytes(), b"B" * 20)
            self.assertEqual(R.sync_tree(t / "no-existe", dst), 0)
            sy = R.OutputSync(src, t / "d2", every=0.05); sy.start(); _t.sleep(0.3); sy.stop()
            self.assertTrue((t / "d2/x.png").is_file())
            z = R.make_outputs_zip(src, t, "neo")
            self.assertIsNotNone(z)
            with zipfile.ZipFile(z) as zf:
                self.assertIn("x.png", zf.namelist())
            self.assertIsNone(R.make_outputs_zip(t / "vacio", t, "neo"))

    def test_gallery_settings_and_outputs(self):
        import json as _json
        from sdcolab.config import EXTENSIONS
        with tempfile.TemporaryDirectory() as t:
            ui = Path(t) / "ui"; ui.mkdir()
            self.assertTrue(ins.apply_gallery_settings(ui, "80vh").ok)
            self.assertEqual(_json.loads((ui / "config.json").read_text())["gallery_height"], "80vh")
            (ui / "config.json").write_text(_json.dumps({"gallery_height": "", "otro": 1}))
            ins.apply_gallery_settings(ui, "75vh")
            d = _json.loads((ui / "config.json").read_text())
            self.assertEqual((d["gallery_height"], d["otro"]), ("75vh", 1))
            self.assertIn("respeto", ins.apply_gallery_settings(ui, "10vh").detail)
            self.assertEqual(_json.loads((ui / "config.json").read_text())["gallery_height"], "75vh")
            (ui / "config.json").write_text("{roto")
            self.assertFalse(ins.apply_gallery_settings(ui, "80vh").ok)
            (ui / "outputs").mkdir(); (ui / "outputs" / "a.png").write_text("x")
            dest = Path(t) / "drive" / "reforge"
            self.assertTrue(ins.link_outputs(ui, dest).ok)
            self.assertTrue((dest / "a.png").is_file())
            self.assertTrue((ui / "outputs").is_symlink())
            self.assertTrue(ins.link_outputs(ui, dest).ok)  # idempotente
        self.assertIn("neo-infinite", "neo-infinite") 
        self.assertIn("Dusky-dev", EXTENSIONS["infinite_image_browsing"].url_for("neo"))
        self.assertIn("zanllp", EXTENSIONS["infinite_image_browsing"].url_for("reforge"))
        self.assertIn("sd-civitai-browser-neo", EXTENSIONS["civitai_browser"].url_for("neo"))
        self.assertIn("BlafKing", EXTENSIONS["civitai_browser"].url_for("a1111"))
        self.assertEqual(EXTENSIONS["lobe_theme_neo"].only_for, ("neo",))

    def test_adaptive_layout_modes_and_theme(self):
        import json as _json
        from sdcolab.config import EXTENSIONS
        with tempfile.TemporaryDirectory() as t:
            ui = Path(t) / "ui"; ui.mkdir()
            ins.install_adaptive_ui(ui, layout=True)
            css = (ui / "extensions/colab-adaptive-ui/style.css").read_text()
            self.assertNotIn("@layout", css)
            self.assertIn("cad-splitter", css)
            self.assertIn('"layout": true', (ui / "extensions/colab-adaptive-ui/javascript/cad_config.js").read_text())
            ins.install_adaptive_ui(ui, layout=False)
            css = (ui / "extensions/colab-adaptive-ui/style.css").read_text()
            self.assertNotIn("cad-splitter", css)           # sin divisor
            self.assertNotIn("min-height: 78vh", css)       # sin reglas de altura
            self.assertIn(".cad-toolbar", css)              # la barra de botones se conserva
            self.assertIn(".thumbnails", css)               # y la corrección de la tira
            self.assertIn('"layout": false', (ui / "extensions/colab-adaptive-ui/javascript/cad_config.js").read_text())
            self.assertTrue(ins.apply_theme_setting(ui, "gradio/soft").ok)
            self.assertEqual(_json.loads((ui / "config.json").read_text())["gradio_theme"], "gradio/soft")
        self.assertEqual(EXTENSIONS["forge_neo_theme"].only_for, ("neo",))

    def test_content_tags_and_wildcards(self):
        import json as _json, zipfile
        from sdcolab import content as C
        # nombre y validación del CSV
        self.assertEqual(C.safe_csv_name("", "https://files.catbox.moe/xx6vpd.csv"), "xx6vpd.csv")
        self.assertEqual(C.safe_csv_name("mis tags!", ""), "mis_tags.csv")
        self.assertEqual(C.safe_csv_name("danbooru.csv"), "mis_danbooru.csv")     # no pisar el que trae la extensión
        self.assertTrue(C.is_gdrive("https://drive.google.com/file/d/ABC/view?usp=drive_link"))
        self.assertFalse(C.is_gdrive("https://files.catbox.moe/x.csv"))
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); ui = t / "ui"
            tags = ui / "extensions" / C.TAGCOMPLETE_DIR / "tags"; tags.mkdir(parents=True)
            (tags / "colors.json").write_text(_json.dumps({"danbooru": {"0": ["blue", "navy"]}}))
            good = t / "g.csv"
            good.write_bytes("\ufeff1girl,0,4114588,\"1girls,sole_female\"\nsolo,0,3000000,\nsmile,0,2000000,\n".encode("utf-8"))
            r = C.install_tag_csv(ui, good, "", "https://files.catbox.moe/xx6vpd.csv")
            self.assertTrue(r.ok, r.detail)
            self.assertFalse((tags / "xx6vpd.csv").read_bytes().startswith(b"\xef\xbb\xbf"))   # BOM quitado
            self.assertEqual(_json.loads((ui / "config.json").read_text())["tac_tagFile"], "xx6vpd.csv")
            self.assertIn("xx6vpd", _json.loads((tags / "colors.json").read_text()))
            bad = t / "b.csv"; bad.write_text("<html>caducado</html>")
            self.assertFalse(C.install_tag_csv(ui, bad, "x", "").ok)
            odd = t / "o.csv"; odd.write_text("uno,dos,tres\ncuatro,cinco,seis\n")
            r2 = C.install_tag_csv(ui, odd, "odd", "")
            self.assertTrue(r2.ok); self.assertIn("avisos", r2.detail)
            self.assertFalse(C.install_tag_csv(t / "sin_ext", good, "", "").ok)           # TagComplete ausente
            # zip de wildcards: envoltorio 'wildcards/', basura, subcarpetas, rutas con backslash
            z = t / "w.zip"
            with zipfile.ZipFile(z, "w") as zf:
                zf.writestr("wildcards/colores.txt", "rojo\nazul\n")
                zf.writestr("wildcards/ropa/camisas.txt", "a\nb\n")
                zf.writestr("wildcards\\ropa\\pantalones.txt", "c\n")
                zf.writestr("wildcards/readme.md", "x")
                zf.writestr("__MACOSX/._colores.txt", "basura")
                zf.writestr("wildcards/.DS_Store", "basura")
            ext = ui / "extensions" / C.WILDCARDS_EXT_DIR; ext.mkdir(parents=True)
            r3 = C.install_wildcards_zip(ui, z)
            self.assertTrue(r3.ok, r3.detail)
            wc = ext / "wildcards"
            self.assertTrue((wc / "colores.txt").is_file())                    # aplanado: sin wildcards/wildcards
            self.assertTrue((wc / "ropa" / "camisas.txt").is_file())
            self.assertTrue((wc / "ropa" / "pantalones.txt").is_file())        # backslash normalizado
            self.assertFalse((wc / "wildcards").exists())
            self.assertFalse(any(p.name in (".DS_Store",) or "MACOSX" in str(p) for p in wc.rglob("*")))
            self.assertIn("3 archivos .txt", r3.detail)
            # zip-slip
            evil = t / "evil.zip"
            with zipfile.ZipFile(evil, "w") as zf:
                zf.writestr("../../fuera.txt", "x")
            r4 = C.install_wildcards_zip(ui, evil)
            self.assertFalse(r4.ok); self.assertIn("peligrosa", r4.detail)
            self.assertFalse((t / "fuera.txt").exists() or (ui / "fuera.txt").exists())
            # no es zip / sin .txt
            self.assertFalse(C.install_wildcards_zip(ui, bad).ok)
            empty = t / "e.zip"
            with zipfile.ZipFile(empty, "w") as zf:
                zf.writestr("a.png", "x")
            self.assertIn("no contiene", C.install_wildcards_zip(ui, empty).detail)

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
