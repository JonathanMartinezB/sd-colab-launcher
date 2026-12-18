// Divisor arrastrable. Ejecutar: cd tests/js && npm i jsdom && node splitter.test.js
const { JSDOM } = require("jsdom");
const fs = require("fs"), path = require("path");
const src = fs.readFileSync(path.join(__dirname, "../../sdcolab/assets/colab-adaptive-ui/javascript/adaptive_gallery.js"), "utf8");
const ok = (c, m) => { console.log((c ? "OK   " : "FALLA"), m); if (!c) process.exitCode = 1; };
const sleep = ms => new Promise(r => setTimeout(r, ms));

function make(layoutCfg, sameParent = true) {
  const html = sameParent
    ? `<body><div id="row"><div id="txt2img_settings"></div><div id="txt2img_results"><div id="txt2img_gallery"></div></div></div></body>`
    : `<body><div><div id="txt2img_settings"></div></div><div><div id="txt2img_results"><div id="txt2img_gallery"></div></div></div></body>`;
  const dom = new JSDOM(html, { runScripts: "outside-only", url: "http://localhost:7860/", pretendToBeVisual: true });
  const w = dom.window;
  if (layoutCfg !== undefined) w.eval(`window.CAD_CONFIG = ${JSON.stringify(layoutCfg)};`);
  w.eval(src);
  return w;
}
const ev = (w, type, x) => { const e = new w.MouseEvent(type, { bubbles: true, clientX: x }); return e; };

(async () => {
  let w = make({ layout: true });
  const row = w.document.getElementById("row");
  row.getBoundingClientRect = () => ({ left: 100, width: 1000, top: 0, height: 800, right: 1100, bottom: 800 });
  await sleep(1700);
  const bar = w.document.querySelector(".cad-splitter");
  ok(!!bar && bar.nextElementSibling.id === "txt2img_results", "divisor creado entre ajustes y resultados");
  ok(row.dataset.cadSplit === "1", "la fila queda marcada para las reglas CSS");
  bar.dispatchEvent(ev(w, "pointerdown", 480));
  w.document.dispatchEvent(ev(w, "pointermove", 600));
  ok(row.style.getPropertyValue("--cad-left") === "500px", "arrastrar a x=600 -> ajustes = 500px (" + row.style.getPropertyValue("--cad-left") + ")");
  w.document.dispatchEvent(ev(w, "pointermove", 110));
  ok(row.style.getPropertyValue("--cad-left") === "280px", "mínimo 280px");
  w.document.dispatchEvent(ev(w, "pointermove", 5000));
  ok(row.style.getPropertyValue("--cad-left") === "680px", "máximo ancho-320 = 680px");
  w.document.dispatchEvent(ev(w, "pointerup", 5000));
  ok(w.localStorage.getItem("cadLeft_txt2img") === "680px", "preferencia guardada");
  w.document.dispatchEvent(ev(w, "pointermove", 300));
  ok(row.style.getPropertyValue("--cad-left") === "680px", "tras soltar, mover no cambia nada");
  bar.dispatchEvent(new w.MouseEvent("dblclick", { bubbles: true }));
  ok(row.style.getPropertyValue("--cad-left") === "" && w.localStorage.getItem("cadLeft_txt2img") === null, "doble clic restablece");

  w = make({ layout: false });
  await sleep(1700);
  ok(!w.document.querySelector(".cad-splitter"), "con layout:false no hay divisor");
  ok(!!w.document.querySelector(".cad-toolbar"), "con layout:false la barra de botones sí está");

  w = make({ layout: true }, false);
  await sleep(1700);
  ok(!w.document.querySelector(".cad-splitter"), "si ajustes y resultados no son hermanos, no toca el DOM");
  process.exit(process.exitCode || 0);
})();
