// colab-adaptive-ui: barra de botones bajo cada galería (descargar, descargar todas, pantalla completa, abrir)
// y apertura automática de la vista previa grande al terminar de generar.
// Defensivo: si los selectores de Gradio no existen en tu build, no hace nada y no lanza errores.
(function () {
  const TABS = ["txt2img", "img2img", "extras"];
  const lastSeen = {};

  const app = () => (typeof gradioApp === "function" ? gradioApp() : document);
  // cad_config.js (lo escribe el lanzador) define window.CAD_CONFIG = {layout: true|false}
  const layoutOn = () => (window.CAD_CONFIG || {}).layout !== false;

  function currentImg(root) {
    return root.querySelector(".preview .media-button img, .preview .image-container img") ||
           root.querySelector(".preview img") ||
           root.querySelector("button.thumbnail-item img, .thumbnail-item img") ||
           root.querySelector("img");
  }

  // Miniaturas de la tira (modo vista previa) o de la rejilla
  function thumbs(root) {
    const strip = root.querySelectorAll(".preview .thumbnails .thumbnail-item, .preview .thumbnails button");
    return Array.from(strip.length ? strip : root.querySelectorAll(".grid-container .thumbnail-item, .grid-container button"));
  }

  // Muestra la imagen anterior (-1) o siguiente (+1) del lote, en bucle
  function step(root, dir) {
    const list = thumbs(root);
    if (list.length < 2) return false;
    let cur = list.findIndex(function (t) { return t.classList.contains("selected"); });
    if (cur < 0) {
      const src = (currentImg(root) || {}).src;
      cur = list.findIndex(function (t) { const i = t.querySelector("img"); return i && i.src === src; });
    }
    list[(Math.max(cur, 0) + dir + list.length) % list.length].click();
    return true;
  }

  function allImgs(root) {
    const t = root.querySelectorAll(".thumbnails img, button.thumbnail-item img, .thumbnail-item img");
    if (t.length) return Array.from(t);
    const c = currentImg(root);
    return c ? [c] : [];
  }

  function fileName(url, mime, i) {
    let n = "";
    try { n = decodeURIComponent(new URL(url, location.href).pathname.split("/").pop() || ""); } catch (e) { /* ignorar */ }
    if (!/\.(png|jpe?g|webp|avif|gif|jxl|heic|heif)$/i.test(n)) {
      const ext = ((mime || "image/png").split("/")[1] || "png").split("+")[0];
      n = (n || ("imagen_" + Date.now() + "_" + i)) + "." + ext;
    }
    return n;
  }

  async function saveUrl(url, i) {
    const r = await fetch(url, { credentials: "same-origin" });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const b = await r.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(b);
    a.download = fileName(url, b.type, i);
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 10000);
  }

  function makeBar(tab, root) {
    const bar = document.createElement("div");
    bar.className = "cad-toolbar";
    const msg = document.createElement("span");
    msg.className = "cad-msg";
    const say = function (t) { msg.textContent = t || ""; };

    function btn(label, title, fn) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = label;
      b.title = title;
      b.addEventListener("click", async function () {
        try { await fn(); } catch (e) { say("Error: " + e.message); }
      });
      bar.appendChild(b);
    }

    btn("◀", "Imagen anterior (también con la flecha izquierda)", async function () { step(root, -1); });
    btn("▶", "Imagen siguiente (también con la flecha derecha)", async function () { step(root, 1); });
    btn("⬇ Descargar", "Descarga la imagen mostrada", async function () {
      const img = currentImg(root);
      if (!img || !img.src) { say("No hay imagen todavía."); return; }
      say("Descargando…");
      await saveUrl(img.src, 0);
      say("Listo.");
    });
    btn("⬇ Todas", "Descarga todas las imágenes del lote, una a una", async function () {
      const imgs = allImgs(root);
      if (!imgs.length) { say("No hay imágenes todavía."); return; }
      for (let i = 0; i < imgs.length; i++) {
        say("Descargando " + (i + 1) + "/" + imgs.length + "…");
        await saveUrl(imgs[i].src, i);
        await new Promise(function (r) { setTimeout(r, 400); });
      }
      say("Listo (" + imgs.length + "). Si el navegador pide permiso para varias descargas, acéptalo.");
    });
    btn("⛶ Pantalla completa", "Galería a pantalla completa", async function () {
      if (document.fullscreenElement) { await document.exitFullscreen(); return; }
      if (root.requestFullscreen) await root.requestFullscreen(); else say("Tu navegador no lo permite.");
    });
    btn("↗ Abrir", "Abre la imagen en otra pestaña (en móvil: mantén pulsado para guardar)", async function () {
      const img = currentImg(root);
      if (!img || !img.src) { say("No hay imagen todavía."); return; }
      window.open(img.src, "_blank");
    });
    bar.appendChild(msg);
    return bar;
  }

  function ensureToolbars() {
    const scope = app();
    TABS.forEach(function (tab) {
      const root = scope.querySelector("#" + tab + "_gallery");
      if (!root || root.dataset.cadBar === "1" || !root.parentElement) return;
      root.dataset.cadBar = "1";
      root.parentElement.insertBefore(makeBar(tab, root), root);
    });
  }

  // Divisor arrastrable entre #<tab>_settings y #<tab>_results. Solo si son hermanos en la misma fila.
  function pref(key, val) {
    try {
      if (val === undefined) return localStorage.getItem(key);
      if (val === null) localStorage.removeItem(key); else localStorage.setItem(key, val);
    } catch (e) { /* almacenamiento bloqueado */ }
    return null;
  }

  function ensureSplitters() {
    if (!layoutOn()) return;
    const scope = app();
    ["txt2img", "img2img"].forEach(function (tab) {
      const left = scope.querySelector("#" + tab + "_settings");
      const right = scope.querySelector("#" + tab + "_results");
      if (!left || !right || left.dataset.cadSplit === "1" || left.parentElement !== right.parentElement) return;
      const row = left.parentElement;
      left.dataset.cadSplit = "1";
      row.dataset.cadSplit = "1";
      const bar = document.createElement("div");
      bar.className = "cad-splitter";
      bar.title = "Arrastra para cambiar el ancho (doble clic: restablecer)";
      row.insertBefore(bar, right);
      const key = "cadLeft_" + tab;
      const saved = pref(key);
      if (saved) row.style.setProperty("--cad-left", saved);
      let dragging = false;
      bar.addEventListener("pointerdown", function (e) {
        dragging = true; bar.classList.add("cad-drag");
        if (bar.setPointerCapture && e.pointerId !== undefined) { try { bar.setPointerCapture(e.pointerId); } catch (x) { /* ignorar */ } }
        e.preventDefault();
      });
      document.addEventListener("pointermove", function (e) {
        if (!dragging) return;
        const r = row.getBoundingClientRect();
        const px = Math.min(Math.max(e.clientX - r.left, 280), Math.max(r.width - 320, 280));
        row.style.setProperty("--cad-left", Math.round(px) + "px");
      });
      document.addEventListener("pointerup", function () {
        if (!dragging) return;
        dragging = false; bar.classList.remove("cad-drag");
        pref(key, row.style.getPropertyValue("--cad-left"));
      });
      bar.addEventListener("dblclick", function () { row.style.removeProperty("--cad-left"); pref(key, null); });
    });
  }

  function generating(tab) {
    const b = app().querySelector("#" + tab + "_interrupt");
    return !!(b && b.offsetParent !== null);  // visible = generando
  }

  function openFirst(tab, root) {
    if (generating(tab)) return;
    const thumbs = root.querySelectorAll("button.thumbnail-item, .thumbnail-item");
    if (!thumbs.length) return;
    const preview = root.querySelector(".preview");
    if (preview && preview.offsetParent !== null) return;  // ya hay una seleccionada
    const img = thumbs[0].querySelector("img");
    const sig = img ? img.src : "";
    if (!sig || lastSeen[tab] === sig) return;
    lastSeen[tab] = sig;
    thumbs[0].click();
  }

  function watchGalleries() {
    const scope = app();
    TABS.forEach(function (tab) {
      const root = scope.querySelector("#" + tab + "_gallery");
      if (!root || root.dataset.cadWatch === "1") return;
      root.dataset.cadWatch = "1";
      let t = null;
      new MutationObserver(function () {
        clearTimeout(t);
        t = setTimeout(function () { openFirst(tab, root); }, 700);
      }).observe(root, { childList: true, subtree: true });
    });
  }

  // Flechas ← → cambian de imagen cuando el cursor está sobre la galería (y no se escribe en un campo)
  let hover = null;
  document.addEventListener("mouseover", function (e) {
    const g = e.target && e.target.closest ? e.target.closest("#txt2img_gallery, #img2img_gallery, #extras_gallery") : null;
    hover = g || null;
  });
  document.addEventListener("keydown", function (e) {
    if (!hover || (e.key !== "ArrowLeft" && e.key !== "ArrowRight")) return;
    const tag = (document.activeElement && document.activeElement.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select") return;
    if (step(hover, e.key === "ArrowRight" ? 1 : -1)) e.preventDefault();
  });

  // Además del observador, un sondeo ligero: cubre el caso en que el lote termina SIN más cambios en el DOM
  // (el botón "Interrupt" se oculta después de la última mutación).
  function pollOpen() {
    const scope = app();
    TABS.forEach(function (tab) {
      const root = scope.querySelector("#" + tab + "_gallery");
      if (root) openFirst(tab, root);
    });
  }

  setInterval(function () { ensureToolbars(); ensureSplitters(); watchGalleries(); pollOpen(); }, 1500);
})();
