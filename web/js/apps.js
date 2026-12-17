/* Explore Apps: a list of ready-made workflows (window.OH_APPS); "Use this" opens it on the Workflows page. */
(function() {
  function el(tag, props, kids) {
    var n = document.createElement(tag);
    Object.keys(props || {}).forEach(function(k) { if (k === "text") n.textContent = props[k]; else n.setAttribute(k, props[k]); });
    (kids || []).forEach(function(c) { n.appendChild(c); });
    return n;
  }
  var covers = {
    "product-ad": "blue-bag-desert.webp", "social-post": "worlds-portofino.webp",
    "food-steam": "cinema.webp", "logo-reveal": "worlds-school.webp",
    "album-cover": "portofino.webp", storyboard: "film-1.jpg",
    "character-sheet": "mimi-sheet.webp", "real-estate": "about-studio.webp",
    "fashion-lookbook": "red-ruffles.webp", "travel-reel": "paris-street.webp"
  };
  var KIND = { image: "Picture", video: "Video" };
  document.addEventListener("DOMContentLoaded", function() {
    var grid = el("div", { class: "ap-grid" });
    (window.OH_APPS || []).forEach(function(a) {
      var flow = el("div", { class: "ap-flow" });
      a.steps.forEach(function(s, i) {
        if (i) flow.appendChild(el("i", { text: "→" }));
        flow.appendChild(el("span", { class: "ap-" + s.type, text: KIND[s.type] }));
      });
      grid.appendChild(el("div", { class: "ap-card" }, [
        el("img", { src: "/assets/rita/" + (covers[a.id] || "fashion-hero.webp"), alt: "", loading: "lazy" }),
        el("small", { text: a.category }), el("h3", { text: a.name }), el("p", { text: a.blurb }), flow,
        el("a", { class: "btn btn-accent", href: "/studio/workflows?app=" + encodeURIComponent(a.id), text: "Use this" })]));
    });
    document.getElementById("apList").appendChild(grid);
  });
})();
