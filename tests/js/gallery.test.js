// Maqueta del DOM de Gradio 4.40. Ejecutar: cd tests/js && npm i jsdom && node gallery.test.js
const { JSDOM } = require("jsdom");
const fs = require("fs");
const src = fs.readFileSync(require("path").join(__dirname, "../../sdcolab/assets/colab-adaptive-ui/javascript/adaptive_gallery.js"), "utf8");

const html = `<body>
<div id="txt2img_results">
  <button id="txt2img_interrupt" hidden>Interrupt</button>
  <div id="txt2img_gallery"><div class="gallery-container"></div></div>
</div></body>`;
const dom = new JSDOM(html, { runScripts: "outside-only", url: "http://localhost:7860/", pretendToBeVisual: true });
const w = dom.window, d = w.document;
// jsdom no calcula layout: offsetParent = visible salvo atributo hidden
Object.defineProperty(w.HTMLElement.prototype, "offsetParent", { get() { return this.hidden ? null : this.parentElement; } });
let urls = ["/file=/o/a1.png", "/file=/o/a2.png", "/file=/o/a3.png"];
const gal = d.getElementById("txt2img_gallery");

function renderPreview(sel) {
  gal.innerHTML = `<div class="preview"><button class="media-button"><div class="image-container"><img id="main" src="${urls[sel]}"></div></button>
    <div class="thumbnails">${urls.map((u, i) => `<button class="thumbnail-item thumbnail-small${i === sel ? " selected" : ""}"><img src="${u}"></button>`).join("")}</div></div>`;
  gal.querySelectorAll(".thumbnails .thumbnail-item").forEach((b, i) => b.addEventListener("click", () => renderPreview(i)));
}
function renderGrid() {
  gal.innerHTML = `<div class="grid-wrap"><div class="grid-container">${urls.map(u => `<button class="thumbnail-item thumbnail-lg"><img src="${u}"></button>`).join("")}</div></div>`;
  gal.querySelectorAll(".grid-container .thumbnail-item").forEach((b, i) => b.addEventListener("click", () => renderPreview(i)));
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ok = (c, m) => { console.log((c ? "OK   " : "FALLA"), m); if (!c) process.exitCode = 1; };

(async () => {
  w.eval(src);
  renderGrid();                       // lote recién generado: rejilla (sin selección)
  await sleep(1700);                  // intervalo de 1.5 s crea barra + observador
  const bar = d.querySelector(".cad-toolbar");
  ok(!!bar && bar.nextElementSibling === gal, "barra de botones creada justo antes de la galería");
  ok(bar && Array.from(bar.querySelectorAll("button")).map(b => b.textContent).join("|").includes("⬇ Descargar"), "botones: " + Array.from(bar.querySelectorAll("button")).map(b => b.textContent).join(" "));
  ok(!!gal.querySelector(".preview"), "el sondeo abrió el primer lote como UNA imagen grande");
  urls = ["/file=/o/c1.png", "/file=/o/c2.png", "/file=/o/c3.png"];   // segundo lote
  renderGrid();                       // dispara el observador
  await sleep(1200);
  ok(!!gal.querySelector(".preview"), "auto-abre la vista previa (una imagen grande) tras el lote");
  ok(gal.querySelector(".thumbnails .thumbnail-item.selected img").src.endsWith("c1.png"), "primera imagen seleccionada");

  // flechas con el cursor sobre la galería
  gal.querySelector(".media-button").dispatchEvent(new w.MouseEvent("mouseover", { bubbles: true }));
  d.dispatchEvent(new w.KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true }));
  ok(gal.querySelector("#main").src.endsWith("c2.png"), "→ muestra la imagen 2");
  d.dispatchEvent(new w.KeyboardEvent("keydown", { key: "ArrowLeft", bubbles: true }));
  d.dispatchEvent(new w.KeyboardEvent("keydown", { key: "ArrowLeft", bubbles: true }));
  ok(gal.querySelector("#main").src.endsWith("c3.png"), "← desde la 1 vuelve a la última (bucle)");

  // botones ◀ ▶
  const [prev, next] = Array.from(bar.querySelectorAll("button"));
  next.click();
  ok(gal.querySelector("#main").src.endsWith("c1.png"), "botón ▶ avanza en bucle");

  // no auto-abrir mientras se genera
  urls = ["/file=/o/b1.png", "/file=/o/b2.png", "/file=/o/b3.png"];   // nueva generación = nombres nuevos
  d.getElementById("txt2img_interrupt").hidden = false;
  renderGrid();
  await sleep(1200);
  ok(!gal.querySelector(".preview"), "no abre la vista previa mientras se está generando");
  d.getElementById("txt2img_interrupt").hidden = true;                 // termina SIN más cambios en el DOM
  await sleep(1700);
  ok(!!gal.querySelector(".preview") && gal.querySelector("#main").src.endsWith("b1.png"), "abre al terminar de generar (sondeo)");

  // la descarga usa la imagen principal, no una miniatura
  let saved = null;
  w.fetch = async (u) => { saved = u; return { ok: true, blob: async () => new w.Blob(["x"], { type: "image/png" }) }; };
  w.URL.createObjectURL = () => "blob:x"; w.URL.revokeObjectURL = () => {};
  w.HTMLAnchorElement.prototype.click = function () { saved += " -> " + this.download; };
  Array.from(bar.querySelectorAll("button")).find(b => b.textContent.includes("Descargar") && !b.textContent.includes("Todas")).click();
  await sleep(100);
  ok(saved && saved.includes("/file=/o/b1.png") && saved.endsWith("b1.png"), "⬇ Descargar baja la imagen principal: " + saved);
  process.exit(process.exitCode || 0);
})();
