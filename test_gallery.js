// npm i jsdom && node tests/js/test_gallery.js
const { JSDOM } = require("jsdom");
const fs = require("fs");
const code = fs.readFileSync(require("path").join(__dirname, "..", "..", "sdcolab", "assets", "colab-adaptive-ui", "javascript", "adaptive_gallery.js"), "utf8");
let pass = 0, fail = 0;
const ok = (c, m) => { c ? pass++ : (fail++, console.log("FALLO:", m)); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function make(html) {
  const dom = new JSDOM(`<!DOCTYPE html><body>${html}</body>`, { runScripts: "outside-only", pretendToBeVisual: true, url: "http://x.test/" });
  const w = dom.window;
  Object.defineProperty(w.HTMLElement.prototype, "offsetWidth", { get() { return this.closest("[data-hidden]") ? 0 : 100; } });
  w.Element.prototype.getBoundingClientRect = function () { const n = +(this.getAttribute("data-w") || 0); return { width: n, height: n, top: 0, left: 0, right: n, bottom: n }; };
  w.innerWidth = 1000; w.innerHeight = 800;
  w.__dl = []; w.__fetch = [];
  w.HTMLAnchorElement.prototype.click = function () { w.__dl.push(this.download); };
  w.fetch = async (src) => { w.__fetch.push(src); return { ok: true, blob: async () => new w.Blob(["x"], { type: "image/png" }) }; };
  w.URL.createObjectURL = () => "blob:fake"; w.URL.revokeObjectURL = () => {};
  w.onUiLoaded = (f) => f(); w.gradioApp = () => w.document;
  return w;
}
const gal = `<div id="txt2img_gallery"><div class="preview"><img src="/file=/o/00001.png" data-w="600"></div>
  <div class="thumbnails"><button class="thumbnail-item"><img src="/file=/o/00001.png" data-w="40"></button>
  <button class="thumbnail-item"><img src="/file=/o/00002.png" data-w="40"></button>
  <button class="thumbnail-item"><img src="/file=/o/00003.png" data-w="40"></button></div></div>`;

(async () => {
  // --- 1. barra y descarga ---
  let w = make(gal); w.eval(code);
  const root = w.document.getElementById("txt2img_gallery");
  const bar = root.querySelector(".cau-bar");
  ok(bar && bar.style.display === "flex", "la barra existe y se ve con imágenes");
  const [bDl, bZoom, bAll] = bar.querySelectorAll("button");
  bDl.click(); await sleep(30);
  ok(w.__fetch[0] === "http://x.test/file=/o/00001.png", "descarga la imagen grande visible: " + w.__fetch[0]);
  ok(w.__dl[0] === "00001.png", "nombre de archivo = " + w.__dl[0]);

  // --- 2. visor ---
  bZoom.click();
  const lb = w.document.getElementById("cau-lb");
  ok(lb && lb.classList.contains("open"), "el visor se abre");
  ok(lb.querySelector("img").src.endsWith("00001.png"), "empieza en la imagen actual");
  ok(w.document.body.style.overflow === "hidden", "bloquea el scroll");
  const img = lb.querySelector("img");
  lb.dispatchEvent(new w.WheelEvent("wheel", { deltaY: -400, clientX: 700, clientY: 300, bubbles: true, cancelable: true }));
  const sc = +/scale\(([\d.]+)\)/.exec(img.style.transform)[1];
  ok(sc > 1, "la rueda acerca: scale=" + sc);
  const tm = /translate\(calc\(-50% ([+-]) ([\d.]+)px\)/.exec(img.style.transform); const tx = tm ? (tm[1] === "-" ? -1 : 1) * +tm[2] : NaN;
  ok(tx < 0, "zoom hacia el cursor (derecha del centro) desplaza a la izquierda: x=" + tx);
  const key = (k) => w.document.dispatchEvent(new w.KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true }));
  key("ArrowRight");
  ok(img.src.endsWith("00002.png"), "→ siguiente imagen");
  ok(/scale\(1\)/.test(img.style.transform), "al cambiar de imagen se reinicia el zoom");
  ok(lb.querySelector(".cau-count").textContent === "2 / 3", "contador: " + lb.querySelector(".cau-count").textContent);
  key("ArrowLeft"); key("ArrowLeft");
  ok(img.src.endsWith("00003.png"), "← da la vuelta al principio");
  key("+"); key("0");
  ok(/scale\(1\)/.test(img.style.transform), "0 restablece");
  w.__dl.length = 0; key("d"); await sleep(30);
  ok(w.__dl[0] === "00003.png", "D descarga la imagen del visor: " + w.__dl[0]);
  img.dispatchEvent(new w.MouseEvent("dblclick", { clientX: 500, clientY: 400, bubbles: true }));
  ok(+/scale\(([\d.]+)\)/.exec(img.style.transform)[1] === 2.5, "doble clic = 2.5x");
  img.dispatchEvent(new w.MouseEvent("dblclick", { bubbles: true }));
  ok(/scale\(1\)/.test(img.style.transform), "doble clic de nuevo = ajustar");
  key("Escape");
  ok(!lb.classList.contains("open") && w.document.body.style.overflow === "", "Esc cierra y restaura el scroll");

  // --- 3. descargar todas ---
  w.__dl.length = 0; bAll.click(); await sleep(1500);
  ok(JSON.stringify(w.__dl) === JSON.stringify(["00001.png", "00002.png", "00003.png"]), "descarga todas: " + w.__dl);

  // --- 4. doble clic en la galería abre el visor en esa imagen ---
  root.querySelectorAll("img")[2].dispatchEvent(new w.MouseEvent("dblclick", { bubbles: true }));
  ok(lb.classList.contains("open") && lb.querySelector("img").src.endsWith("00002.png"), "dblclick en miniatura abre ESA imagen");

  // --- 5. galería vacía: barra oculta; y aparece al llegar imágenes (MutationObserver) ---
  w = make(`<div id="txt2img_gallery"></div>`); w.eval(code);
  const r2 = w.document.getElementById("txt2img_gallery");
  ok(r2.querySelector(".cau-bar").style.display === "none", "sin imágenes la barra se oculta");
  const im = w.document.createElement("img"); im.src = "/file=/o/9.png"; im.setAttribute("data-w", "300"); r2.appendChild(im);
  await sleep(400);
  ok(r2.querySelector(".cau-bar").style.display === "flex", "al llegar una imagen la barra aparece");
  // --- 6. data: URL sin nombre ---
  w.document.querySelector("img").remove();
  const d = w.document.createElement("img"); d.src = "data:image/png;base64,AAAA"; d.setAttribute("data-w", "300"); r2.appendChild(d);
  await sleep(300); w.__dl.length = 0;
  r2.querySelector(".cau-bar button").click(); await sleep(30);
  ok(w.__dl[0] === "imagen-01.png", "data: URL recibe nombre: " + w.__dl[0]);
  // --- 7. no se rompe si no hay galerías ---
  w = make(`<div></div>`); w.eval(code); ok(true, "sin galerías no falla");

  console.log(`\n${pass} OK, ${fail} fallos`);
  process.exit(fail ? 1 : 0);
})();
