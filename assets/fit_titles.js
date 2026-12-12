/*
 * fit_titles.js: chart titles never get cut off.
 *
 * Plotly draws a title as one line of SVG text and clips whatever runs past the
 * chart's right edge (at 375px "What moved sales, 2024-Q4 → 2025-Q4" lost its
 * last period). A cut-off title is a failure at any width (owner ruling,
 * 2026-12-12). After every draw, this measures each chart's title against the
 * width it has; when it does not fit, the title is broken at word boundaries
 * onto as many lines as it needs and the top margin grows to hold them. When it
 * fits, the server's title and margin are restored, so wide screens draw
 * exactly what the server sent.
 */
(function () {
  var canvas = document.createElement("canvas");
  var ctx = canvas.getContext("2d");
  var GAP = 8; // keep the title clear of the right edge

  function titleOf(gd) {
    var t = gd.layout && gd.layout.title;
    if (!t) return "";
    return typeof t === "string" ? t : t.text || "";
  }

  function textWidth(text, el) {
    var cs = window.getComputedStyle(el);
    ctx.font = cs.fontWeight + " " + cs.fontSize + " " + cs.fontFamily;
    return ctx.measureText(text).width;
  }

  function wrap(text, el, avail) {
    var words = text.split(" ");
    var lines = [];
    var line = "";
    words.forEach(function (w) {
      var next = line ? line + " " + w : w;
      if (line && textWidth(next, el) > avail) {
        lines.push(line);
        line = w;
      } else {
        line = next;
      }
    });
    if (line) lines.push(line);
    return lines;
  }

  function fit(gd) {
    var el = gd.querySelector(".gtitle");
    var svg = gd.querySelector("svg.main-svg");
    if (!el || !svg || !window.Plotly) return;
    var width = svg.getBoundingClientRect().width;
    if (!width) return; // hidden tab: refit when it is drawn visible

    var current = titleOf(gd);
    // A title that is not our wrapped output came from the server (first draw,
    // or a callback sent a new figure): it is the one to fit.
    if (current !== gd._llWrapped) {
      gd._llTitle = current;
      gd._llMarginT = (gd.layout.margin || {}).t;
    }
    var orig = gd._llTitle;
    if (!orig || orig.indexOf("<br>") !== -1) return;

    var t = gd.layout.title || {};
    var x = typeof t.x === "number" ? t.x : 0.05;
    var avail = width * (1 - x) - GAP;
    var size = parseFloat(window.getComputedStyle(el).fontSize) || 22;

    var wanted = orig;
    var marginT = gd._llMarginT;
    if (textWidth(orig, el) > avail) {
      var lines = wrap(orig, el, avail);
      wanted = lines.join("<br>");
      marginT = (gd._llMarginT || 64) + Math.ceil((lines.length - 1) * size * 1.3);
    }
    if (wanted === current) return;
    gd._llWrapped = wanted === orig ? undefined : wanted;
    var update = { "title.text": wanted };
    if (marginT !== undefined) update["margin.t"] = marginT;
    window.Plotly.relayout(gd, update);
  }

  function hook(gd) {
    if (gd._llFitHooked || typeof gd.on !== "function") return;
    gd._llFitHooked = true;
    gd.on("plotly_afterplot", function () {
      fit(gd);
    });
    fit(gd);
  }

  function scan() {
    document.querySelectorAll(".js-plotly-plot").forEach(hook);
  }

  new MutationObserver(scan).observe(document.documentElement, {
    childList: true,
    subtree: true,
  });
  if (document.fonts && document.fonts.ready) {
    // Measured widths depend on the web fonts: refit once they have loaded.
    document.fonts.ready.then(function () {
      document.querySelectorAll(".js-plotly-plot").forEach(fit);
    });
  }
  scan();
})();
