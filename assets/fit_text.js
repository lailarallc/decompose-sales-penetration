/*
 * fit_text.js: chart titles and x-axis labels stay readable at every width.
 *
 * Titles:
 *
 * Plotly draws a title as one line of SVG text and clips whatever runs past the
 * chart's right edge (at 375px "What moved sales, 2024-Q4 → 2025-Q4" lost its
 * last period). A cut-off title is a failure at any width (owner ruling,
 * 2026-12-12). After every draw, this measures each chart's title against the
 * width it has; when it does not fit, the title is broken at word boundaries
 * onto as many lines as it needs and the top margin grows to hold them. When it
 * fits, the server's title and margin are restored, so wide screens draw
 * exactly what the server sent.
 *
 * X-axis labels: Plotly tilts crowded category labels 30 degrees, but at
 * phone width the tilted quarter labels ("2024-Q1", "2024-Q2", ...) touch and
 * read as one string. Overlapping, unreadable text fails too (owner ruling,
 * 2026-12-12). When tilted labels would sit closer than one line of text
 * apart, they are stood upright (-90 degrees); when they fit flat or tilted,
 * the server's own setting stands.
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

  // Safety net: a chart may be refitted only a few times per width, so a
  // measuring mistake can never turn into an endless redraw loop.
  function allowed(gd) {
    var w = Math.round(gd.getBoundingClientRect().width);
    if (gd._llFitWidth !== w) {
      gd._llFitWidth = w;
      gd._llFitCount = 0;
    }
    gd._llFitCount += 1;
    return gd._llFitCount <= 6;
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
      // 1.5 lines per extra line: room for the line itself plus clearance
      // above anything drawn at the plot's top edge (the A/B period tags).
      marginT = (gd._llMarginT || 64) + Math.ceil((lines.length - 1) * size * 1.5);
    }
    if (wanted === current) return;
    gd._llWrapped = wanted === orig ? undefined : wanted;
    var update = { "title.text": wanted };
    if (marginT !== undefined) update["margin.t"] = marginT;
    if (!allowed(gd)) return;
    window.Plotly.relayout(gd, update);
  }

  function fitTicks(gd) {
    var xa = gd.layout && gd.layout.xaxis;
    if (!xa || !window.Plotly) return;
    var current = xa.tickangle;
    // An angle we did not set came from the server: it is the one to restore.
    if (current !== gd._llTickSet) gd._llTickServer = current;
    var server = gd._llTickServer;
    if (server !== undefined && server !== "auto") return; // the figure chose an angle
    var full = gd._fullLayout && gd._fullLayout.xaxis;
    if (!full || full.type !== "category" || !full._length) return; // hidden tab
    var labels = Array.prototype.slice.call(gd.querySelectorAll("g.xtick text"));
    if (labels.length < 2) return;
    // Spacing from the axis itself (plot length per category), not from where
    // the labels happen to be drawn: rotating them must not change the answer,
    // or the angle would flip back and forth on every redraw.
    var spacing = full._length / Math.abs(full.range[1] - full.range[0]);
    var size = parseFloat(window.getComputedStyle(labels[0]).fontSize) || 12;
    var widest = Math.max.apply(null, labels.map(function (t) {
      return textWidth(t.textContent, t);
    }));
    // Standing the labels up lets automargin narrow the side margins, which
    // widens the plot a little: once upright, require clearly more room
    // (15%) before tilting back, so the two states cannot alternate.
    var slack = current === -90 && gd._llTickSet === -90 ? 1.15 : 1;
    var flatFits = widest + 4 <= spacing / slack;
    var tiltFits = spacing * Math.sin(Math.PI / 6) >= 1.3 * size * slack;
    var wanted = flatFits || tiltFits ? server : -90;
    if (wanted === current) return;
    if (!allowed(gd)) return;
    gd._llTickSet = wanted === server ? undefined : wanted;
    var update = { "xaxis.tickangle": wanted === undefined ? "auto" : wanted };
    // A legend placed below the plot sits at a fixed paper offset that assumes
    // short, tilted labels; upright labels are as tall as the widest label, so
    // move the legend down past them, and back when the labels tilt again.
    var lg = gd.layout.legend || {};
    if (gd._llLegendY === undefined) gd._llLegendY = lg.y;
    var ya = gd._fullLayout.yaxis;
    if (gd._fullLayout.showlegend && typeof gd._llLegendY === "number" && gd._llLegendY < 0
        && ya && ya._length) {
      update["legend.y"] = wanted === -90
        ? Math.min(gd._llLegendY, -(widest + 28) / ya._length)
        : gd._llLegendY;
    }
    window.Plotly.relayout(gd, update);
  }

  function hook(gd) {
    if (gd._llFitHooked || typeof gd.on !== "function") return;
    gd._llFitHooked = true;
    gd.on("plotly_afterplot", function () {
      fit(gd);
      fitTicks(gd);
    });
    fit(gd);
    fitTicks(gd);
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
      document.querySelectorAll(".js-plotly-plot").forEach(function (gd) {
        fit(gd);
        fitTicks(gd);
      });
    });
  }
  scan();
})();
