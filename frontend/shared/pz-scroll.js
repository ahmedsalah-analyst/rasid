/* pz-scroll.js — يخفي السكرول-بار ويحط سهمين (فوق/تحت) للتمرير.
   بيلفّ أي عنصر عليه data-pz-arrows في .pz-scroll-wrap ويضيف زرّين.
   الأسهم بتظهر/تختفي حسب مكان التمرير (مفيش سهم لو مفيش محتوى مخفي). */
(function () {
  if (window.PZScroll) return;

  function mkBtn(dir) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "pz-scroll-arrow " + dir;
    b.setAttribute("aria-label", dir === "up" ? "أعلى" : "أسفل");
    b.innerHTML = '<i class="fa-solid fa-chevron-' + dir + '"></i>';
    return b;
  }

  function enhance(el) {
    if (!el || el.__pzArrows) return; el.__pzArrows = 1;
    // لفّ العنصر في wrap + نقل قيود العرض له (عشان يفضل نفس المقاس في الصف)
    var wrap = document.createElement("div");
    wrap.className = "pz-scroll-wrap";
    var cs = el.style;
    if (cs.minWidth) { wrap.style.minWidth = cs.minWidth; el.style.minWidth = ""; }
    if (cs.maxWidth) { wrap.style.maxWidth = cs.maxWidth; el.style.maxWidth = ""; }
    if (cs.width)    { wrap.style.width = cs.width; el.style.width = ""; }
    el.parentNode.insertBefore(wrap, el);
    wrap.appendChild(el);

    var up = mkBtn("up"), down = mkBtn("down");
    wrap.appendChild(up); wrap.appendChild(down);

    function step(d) { el.scrollBy({ top: d * Math.max(60, el.clientHeight * 0.8), behavior: "smooth" }); }
    up.addEventListener("click", function () { step(-1); });
    down.addEventListener("click", function () { step(1); });

    function update() {
      var max = el.scrollHeight - el.clientHeight;
      up.classList.toggle("show", el.scrollTop > 4);
      down.classList.toggle("show", max > 4 && el.scrollTop < max - 4);
    }
    el.addEventListener("scroll", update);
    window.addEventListener("resize", update);
    if (window.ResizeObserver) new ResizeObserver(update).observe(el);
    new MutationObserver(update).observe(el, { childList: true, subtree: true });
    update();
  }

  function run(root) { (root || document).querySelectorAll("[data-pz-arrows]").forEach(enhance); }
  if (document.readyState !== "loading") run(); else document.addEventListener("DOMContentLoaded", function () { run(); });
  window.PZScroll = { run: run, enhance: enhance };
})();
