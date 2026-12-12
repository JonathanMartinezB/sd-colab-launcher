// colab-adaptive-ui: al terminar una generación, abre la vista previa grande de la primera imagen
// (si no hay ya una seleccionada). Defensivo: si los selectores no existen, no hace nada.
(function () {
  const IDS = ["txt2img_gallery", "img2img_gallery", "extras_gallery"];
  const lastSeen = {};

  function generating(id) {
    const btn = gradioApp().getElementById(id.replace("_gallery", "_interrupt"));
    return !!(btn && btn.offsetParent !== null);  // visible = generando
  }

  function openFirst(id, root) {
    if (generating(id)) return;
    const thumbs = root.querySelectorAll("button.thumbnail-item, .thumbnail-item");
    if (!thumbs.length) return;
    const preview = root.querySelector(".preview");
    if (preview && preview.offsetParent !== null) return;  // ya hay una seleccionada
    const img = thumbs[0].querySelector("img");
    const sig = img ? img.src : "";
    if (!sig || lastSeen[id] === sig) return;
    lastSeen[id] = sig;
    thumbs[0].click();
  }

  function watch(id, root) {
    let t = null;
    new MutationObserver(function () {
      clearTimeout(t);
      t = setTimeout(function () { openFirst(id, root); }, 700);
    }).observe(root, { childList: true, subtree: true });
  }

  if (typeof onUiLoaded === "function") {
    onUiLoaded(function () {
      IDS.forEach(function (id) {
        const el = gradioApp().getElementById(id);
        if (el && !el.dataset.adaptiveWatch) { el.dataset.adaptiveWatch = "1"; watch(id, el); }
      });
    });
  }
})();
