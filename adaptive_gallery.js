// colab-adaptive-ui
//  1) Barra sobre la galería: Descargar / Ampliar / Todas  (no depende de las clases de Gradio)
//  2) Visor a pantalla completa: zoom (rueda, pellizco, doble clic), arrastre, flechas, Esc, descarga
//  3) Abre la vista previa grande al terminar la generación
// Defensivo: si no encuentra imágenes, no hace nada.
(function () {
  "use strict";
  const IDS = ["txt2img_gallery", "img2img_gallery", "extras_gallery"];
  const P = "cau";
  const lastSeen = {};

  const app = () => (typeof gradioApp === "function" ? gradioApp() : document);
  const visible = (el) => !!(el && (el.offsetWidth || el.offsetHeight || (el.getClientRects && el.getClientRects().length)));
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

  // ---------- estilos autocontenidos ----------
  function injectStyle() {
    if (document.getElementById(P + "-style")) return;
    const st = document.createElement("style");
    st.id = P + "-style";
    st.textContent = `
      .${P}-bar{position:absolute;top:8px;right:8px;z-index:60;display:none;gap:6px;flex-wrap:wrap;justify-content:flex-end}
      .${P}-btn{min-height:40px;min-width:40px;padding:6px 12px;border:1px solid rgba(255,255,255,.35);border-radius:8px;
        background:rgba(20,20,24,.82);color:#fff;font-size:14px;line-height:1;cursor:pointer;backdrop-filter:blur(4px)}
      .${P}-btn:hover{background:rgba(60,60,70,.95)}
      #${P}-lb{position:fixed;inset:0;z-index:100000;background:rgba(0,0,0,.93);display:none;touch-action:none;overflow:hidden;user-select:none}
      #${P}-lb.open{display:block}
      #${P}-lb img{position:absolute;left:50%;top:50%;max-width:100vw;max-height:100vh;object-fit:contain;
        transform-origin:center center;cursor:grab;will-change:transform}
      #${P}-lb .${P}-top{position:absolute;top:10px;right:10px;display:flex;gap:6px;z-index:2}
      #${P}-lb .${P}-nav{position:absolute;top:50%;transform:translateY(-50%);z-index:2;font-size:26px}
      #${P}-lb .${P}-prev{left:10px} #${P}-lb .${P}-next{right:10px}
      #${P}-lb .${P}-count{position:absolute;left:12px;top:14px;color:#ddd;font:14px sans-serif;z-index:2}
      #${P}-lb .${P}-hint{position:absolute;left:0;right:0;bottom:8px;text-align:center;color:#999;font:12px sans-serif;z-index:2}
      @media (max-width:700px){.${P}-hint{display:none}}`;
    document.head.appendChild(st);
  }

  // ---------- localizar imágenes sin depender de clases ----------
  function uniqueImgs(root) {
    const seen = new Set();
    const out = [];
    root.querySelectorAll("img").forEach((img) => {
      if (img.closest("." + P + "-bar")) return;
      const src = img.currentSrc || img.src;
      if (!src || seen.has(src)) return;
      seen.add(src);
      out.push(img);
    });
    return out;
  }
  function currentSrc(root) {  // la imagen visible más grande = la que se está viendo
    let best = null, area = 0;
    root.querySelectorAll("img").forEach((img) => {
      if (img.closest("." + P + "-bar") || !visible(img)) return;
      const r = img.getBoundingClientRect();
      const a = r.width * r.height;
      if (a > area) { area = a; best = img; }
    });
    return best ? (best.currentSrc || best.src) : null;
  }

  // ---------- descarga ----------
  function fileName(src, mime, i) {
    let n = "";
    if (!src.startsWith("data:")) {
      try { n = decodeURIComponent(new URL(src, location.href).pathname.split("/").pop() || ""); } catch (e) { n = ""; }
    }
    if (!/\.[A-Za-z0-9]{2,5}$/.test(n)) {
      const ext = { "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/avif": "avif", "image/gif": "gif" }[mime] || "png";
      n = "imagen-" + String(i + 1).padStart(2, "0") + "." + ext;
    }
    return n;
  }
  function saveLink(url, name) {
    const a = document.createElement("a");
    a.href = url; a.download = name; a.rel = "noopener";
    document.body.appendChild(a); a.click(); a.remove();
  }
  async function download(src, i) {
    try {
      const r = await fetch(src, { credentials: "same-origin" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      const blob = await r.blob();
      const url = URL.createObjectURL(blob);
      saveLink(url, fileName(src, blob.type, i));
      setTimeout(() => URL.revokeObjectURL(url), 15000);
    } catch (e) {
      saveLink(src, fileName(src, "", i));  // plan B: enlace directo
    }
  }

  // ---------- visor ----------
  const LB = { el: null, img: null, count: null, list: [], i: 0, s: 1, x: 0, y: 0, pts: new Map(), pinch: 0, moved: false, ov: "" };

  function applyLB() {
    LB.img.style.transform = "translate(calc(-50% + " + LB.x + "px), calc(-50% + " + LB.y + "px)) scale(" + LB.s + ")";
    LB.count.textContent = LB.list.length > 1 ? (LB.i + 1) + " / " + LB.list.length : "";
  }
  function resetZoom() { LB.s = 1; LB.x = 0; LB.y = 0; applyLB(); }
  function zoomAt(px, py, factor) {
    const dx = px - window.innerWidth / 2, dy = py - window.innerHeight / 2;
    const s2 = clamp(LB.s * factor, 1, 10);
    const k = s2 / LB.s;
    LB.x = dx - (dx - LB.x) * k;
    LB.y = dy - (dy - LB.y) * k;
    LB.s = s2;
    if (s2 === 1) { LB.x = 0; LB.y = 0; }
    applyLB();
  }
  function show(i) {
    LB.i = (i + LB.list.length) % LB.list.length;
    LB.img.src = LB.list[LB.i];
    resetZoom();
  }
  function closeLB() {
    if (!LB.el || !LB.el.classList.contains("open")) return;
    LB.el.classList.remove("open");
    document.body.style.overflow = LB.ov;
  }
  function btn(text, title, cls, fn) {
    const b = document.createElement("button");
    b.type = "button"; b.className = P + "-btn " + (cls || ""); b.textContent = text; b.title = title;
    b.addEventListener("click", (e) => { e.stopPropagation(); fn(e); });
    return b;
  }
  function buildLB() {
    if (LB.el) return;
    const el = document.createElement("div");
    el.id = P + "-lb";
    const img = document.createElement("img");
    img.alt = ""; img.draggable = false;
    const top = document.createElement("div");
    top.className = P + "-top";
    top.append(
      btn("⬇", "Descargar (D)", "", () => download(LB.list[LB.i], LB.i)),
      btn("＋", "Acercar (+)", "", () => zoomAt(window.innerWidth / 2, window.innerHeight / 2, 1.5)),
      btn("－", "Alejar (-)", "", () => zoomAt(window.innerWidth / 2, window.innerHeight / 2, 1 / 1.5)),
      btn("⟲", "Restablecer (0)", "", resetZoom),
      btn("✕", "Cerrar (Esc)", "", closeLB)
    );
    const count = document.createElement("div"); count.className = P + "-count";
    const hint = document.createElement("div"); hint.className = P + "-hint";
    hint.textContent = "Rueda/pellizco: zoom · arrastrar: mover · doble clic: 2.5× · ←/→: imágenes · D: descargar · Esc: cerrar";
    el.append(img, top, count, hint,
      btn("‹", "Anterior (←)", P + "-nav " + P + "-prev", () => show(LB.i - 1)),
      btn("›", "Siguiente (→)", P + "-nav " + P + "-next", () => show(LB.i + 1)));
    document.body.appendChild(el);
    LB.el = el; LB.img = img; LB.count = count;

    el.addEventListener("wheel", (e) => { e.preventDefault(); zoomAt(e.clientX, e.clientY, Math.exp(-e.deltaY * 0.0015)); }, { passive: false });
    img.addEventListener("dblclick", (e) => { if (LB.s > 1) resetZoom(); else zoomAt(e.clientX, e.clientY, 2.5); });
    el.addEventListener("pointerdown", (e) => {
      LB.pts.set(e.pointerId, { x: e.clientX, y: e.clientY }); LB.moved = false;
      try { el.setPointerCapture(e.pointerId); } catch (err) { /* sin captura */ }
      if (LB.pts.size === 2) { const [a, b] = [...LB.pts.values()]; LB.pinch = Math.hypot(a.x - b.x, a.y - b.y); }
    });
    el.addEventListener("pointermove", (e) => {
      const p = LB.pts.get(e.pointerId);
      if (!p) return;
      const dx = e.clientX - p.x, dy = e.clientY - p.y;
      p.x = e.clientX; p.y = e.clientY;
      if (LB.pts.size === 1 && LB.s > 1) { LB.x += dx; LB.y += dy; LB.moved = true; applyLB(); }
      else if (LB.pts.size === 2) {
        const [a, b] = [...LB.pts.values()];
        const d = Math.hypot(a.x - b.x, a.y - b.y);
        if (LB.pinch > 0 && d > 0) zoomAt((a.x + b.x) / 2, (a.y + b.y) / 2, d / LB.pinch);
        LB.pinch = d; LB.moved = true;
      }
    });
    const up = (e) => { LB.pts.delete(e.pointerId); LB.pinch = 0; };
    el.addEventListener("pointerup", up);
    el.addEventListener("pointercancel", up);
    el.addEventListener("click", (e) => { if (e.target === el && !LB.moved) closeLB(); });
    document.addEventListener("keydown", (e) => {
      if (!el.classList.contains("open")) return;
      const k = e.key;
      if (k === "Escape") closeLB();
      else if (k === "ArrowLeft") show(LB.i - 1);
      else if (k === "ArrowRight") show(LB.i + 1);
      else if (k === "+" || k === "=") zoomAt(window.innerWidth / 2, window.innerHeight / 2, 1.5);
      else if (k === "-") zoomAt(window.innerWidth / 2, window.innerHeight / 2, 1 / 1.5);
      else if (k === "0") resetZoom();
      else if (k === "d" || k === "D") download(LB.list[LB.i], LB.i);
      else return;
      e.preventDefault(); e.stopPropagation();
    }, true);
  }
  function openLB(root, src) {
    const list = uniqueImgs(root).map((im) => im.currentSrc || im.src);
    if (!list.length) return;
    buildLB();
    LB.list = list;
    LB.ov = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    LB.el.classList.add("open");
    const idx = Math.max(0, list.indexOf(src || currentSrc(root) || list[0]));
    show(idx);
  }

  // ---------- barra sobre la galería ----------
  function ensureBar(root) {
    let bar = null;
    for (const c of root.children) if (c.classList && c.classList.contains(P + "-bar")) bar = c;
    if (!bar) {
      bar = document.createElement("div");
      bar.className = P + "-bar";
      bar.append(
        btn("⬇ Descargar", "Descargar la imagen que ves", "", () => {
          const list = uniqueImgs(root).map((im) => im.currentSrc || im.src);
          const src = currentSrc(root) || list[0];
          if (src) download(src, Math.max(0, list.indexOf(src)));
        }),
        btn("⛶ Ampliar", "Abrir a pantalla completa con zoom", "", () => openLB(root)),
        btn("⬇ Todas", "Descargar todas las imágenes de la galería", "", async () => {
          const list = uniqueImgs(root).map((im) => im.currentSrc || im.src);
          for (let i = 0; i < list.length; i++) { await download(list[i], i); await new Promise((r) => setTimeout(r, 400)); }
        })
      );
      if (getComputedStyle(root).position === "static") root.style.position = "relative";
      root.appendChild(bar);
    }
    bar.style.display = uniqueImgs(root).length ? "flex" : "none";
  }

  // ---------- abrir la vista previa de Gradio al terminar ----------
  function generating(id) {
    return visible(app().getElementById(id.replace("_gallery", "_interrupt")));
  }
  function openFirst(id, root) {
    if (generating(id)) return;
    const thumbs = root.querySelectorAll("button.thumbnail-item, .thumbnail-item");
    if (!thumbs.length) return;
    const preview = root.querySelector(".preview");
    if (preview && visible(preview)) return;
    const img = thumbs[0].querySelector("img");
    const sig = img ? img.src : "";
    if (!sig || lastSeen[id] === sig) return;
    lastSeen[id] = sig;
    thumbs[0].click();
  }

  function watch(id, root) {
    let t1 = null, t2 = null;
    ensureBar(root);
    root.addEventListener("dblclick", (e) => {
      if (e.target && e.target.tagName === "IMG" && !e.target.closest("#" + P + "-lb")) openLB(root, e.target.currentSrc || e.target.src);
    });
    new MutationObserver(() => {
      clearTimeout(t1); clearTimeout(t2);
      t1 = setTimeout(() => ensureBar(root), 150);
      t2 = setTimeout(() => openFirst(id, root), 700);
    }).observe(root, { childList: true, subtree: true });
  }

  function start() {
    injectStyle();
    IDS.forEach((id) => {
      const el = app().getElementById(id);
      if (el && !el.dataset.cauWatch) { el.dataset.cauWatch = "1"; watch(id, el); }
    });
  }
  if (typeof onUiLoaded === "function") onUiLoaded(start);
  else setInterval(start, 1500);
})();
