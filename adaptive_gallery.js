// colab-adaptive-ui: barra de botones bajo cada galería (descargar, descargar todas, pantalla completa, abrir)
// y apertura automática de la vista previa grande al terminar de generar.
// Defensivo: si los selectores de Gradio no existen en tu build, no hace nada y no lanza errores.
(function () {
  const TABS = ["txt2img", "img2img", "extras"];
  const lastSeen = {};

  const app = () => (typeof gradioApp === "function" ? gradioApp() : document);

  function currentImg(root) {
    return root.querySelector(".preview img") ||
           root.querySelector("button.thumbnail-item img, .thumbnail-item img") ||
           root.querySelector("img");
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

  setInterval(function () { ensureToolbars(); watchGalleries(); }, 1500);
})();
