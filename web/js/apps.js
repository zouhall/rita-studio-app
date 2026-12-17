/* Explore Apps: a list of ready-made workflows (window.OH_APPS); "Use this" opens it on the Workflows page.
   Each app carries its own "cover" picture; FALLBACK covers an app added without one. */
(function() {
  function el(tag, props, kids) {
    var n = document.createElement(tag);
    Object.keys(props || {}).forEach(function(k) { if (k === "text") n.textContent = props[k]; else n.setAttribute(k, props[k]); });
    (kids || []).forEach(function(c) { n.appendChild(c); });
    return n;
  }
  var FALLBACK = "/assets/rita/fashion-hero.webp";
  var KIND = { image: "Picture", video: "Video" };
  document.addEventListener("DOMContentLoaded", function() {
    var grid = el("div", { class: "ap-grid" });
    (window.OH_APPS || []).forEach(function(a) {
      var flow = el("div", { class: "ap-flow" });
      a.steps.forEach(function(s, i) {
        if (i) flow.appendChild(el("i", { text: "→" }));
        flow.appendChild(el("span", { class: "ap-" + s.type, text: KIND[s.type] }));
      });
      var img = el("img", { src: a.cover || FALLBACK, alt: "", loading: "lazy", decoding: "async" });
      img.addEventListener("error", function() { if (img.getAttribute("src") !== FALLBACK) img.setAttribute("src", FALLBACK); });
      var href = "/studio/workflows?app=" + encodeURIComponent(a.id);
      grid.appendChild(el("article", { class: "ap-card", "data-cat": a.category }, [
        el("a", { class: "ap-cover", href: href, tabindex: "-1", "aria-hidden": "true" }, [img, el("span", { class: "ap-badge", text: a.category })]),
        el("div", { class: "ap-body" }, [
          el("h3", { text: a.name }), el("p", { text: a.blurb }), flow,
          el("a", { class: "btn btn-accent", href: href, text: "Use this" })])]));
    });
    document.getElementById("apList").appendChild(grid);
  });
})();
