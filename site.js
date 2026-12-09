// corsicadata.com: the view north from Monte Incudine (2,134 m) along Corsica's mountain spine.
// Ridge silhouettes are computed from real elevation data (see _tools/bake_views.py) and drawn
// farthest-first with aerial perspective, drifting mist and a little mouse parallax.
(function () {
  const body = document.body;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const P = window.CD_PANO;
  const L = P.layers.length;                         // farthest first
  const canvas = document.querySelector(".scene canvas");
  let ctx, W, H, narrow, span, x0, yLo, yHi;

  // ---- wordmark: size "Corsica" / "Data" to its box ----
  const measure = document.createElement("canvas").getContext("2d");
  function fitWordmark() {
    const cs = getComputedStyle(document.querySelector(".page"));
    const contentW = innerWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    const small = innerWidth < 720;
    measure.font = '100 100px Jost, "Helvetica Neue", Arial, sans-serif';
    const per100 = Math.max(measure.measureText("Corsica").width, measure.measureText("Data").width) / 100;
    const size = Math.min((small ? contentW * 0.98 : contentW * 0.5) / per100,
                          (innerHeight * (small ? 0.34 : 0.44)) / (2 * 0.84));
    document.documentElement.style.setProperty("--wm-size", size.toFixed(1) + "px");
  }

  // ---- vertical range from the distant ridges; the two nearest slopes may run off the bottom ----
  let lo = Infinity, hi = -Infinity;
  P.layers.forEach((l, k) => { for (const v of l.a) { if (k < L - 2) lo = Math.min(lo, v); hi = Math.max(hi, v); } });
  lo /= 100; hi /= 100;

  // ---- aerial perspective: pale blue-grey far away, dark maquis green up close ----
  const STOPS = [[0, [205, 213, 214]], [0.45, [150, 166, 170]], [0.8, [74, 90, 88]], [1, [30, 41, 40]]];
  function colorAt(t) {
    for (let i = 1; i < STOPS.length; i++) {
      if (t <= STOPS[i][0]) {
        const [t0, c0] = STOPS[i - 1], [t1, c1] = STOPS[i];
        const k = (t - t0) / (t1 - t0);
        return c0.map((c, j) => Math.round(c + (c1[j] - c) * k));
      }
    }
    return STOPS[STOPS.length - 1][1];
  }
  const colors = P.layers.map((_, k) => `rgb(${colorAt(Math.pow(k / (L - 1), 1.15)).join(",")})`);

  function layout() {
    const dpr = Math.min(devicePixelRatio || 1, 2);
    W = innerWidth; H = innerHeight; narrow = W < 720;
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
    ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    span = narrow ? W * 2.4 : W * 1.08;              // a little wider than the screen, for parallax
    x0 = (W - span) / 2;
    yLo = H * 1.02;
    yHi = H * (narrow ? 0.48 : 0.5);
  }
  const yOf = (deg) => yLo - ((deg - lo) / (hi - lo)) * (yLo - yHi);
  const xOf = (col) => x0 + (col / (P.cols - 1)) * span;

  // ---- mist banks drifting between the ridges ----
  const mists = [];
  let seed = 7;
  const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
  for (const k of [3, 5, 7, 9]) for (let i = 0; i < 3; i++)
    mists.push({ k, u: rnd(), w: 0.25 + rnd() * 0.3, h: 0.05 + rnd() * 0.05,
                 speed: (0.6 + rnd()) * (0.004 + k * 0.0012), a: 0.22 + rnd() * 0.18 });

  let mx = 0.5, px = 0.5;
  addEventListener("pointermove", (e) => { mx = e.clientX / W; }, { passive: true });

  const STAGGER = 70, RISE = 1100;
  function draw(t, intro) {
    ctx.clearRect(0, 0, W, H);
    px += (mx - px) * 0.04;
    for (let k = 0; k < L; k++) {
      const l = P.layers[k];
      const depth = k / (L - 1);
      const local = intro == null ? 1 : Math.min(1, Math.max(0, (intro - k * STAGGER) / RISE));
      const e = 1 - Math.pow(1 - local, 3);
      if (e <= 0) continue;
      const dx = (0.5 - px) * W * 0.035 * depth;    // nearer ridges move more
      const dy = (1 - e) * H * 0.18;                // ridges rise into place on load
      ctx.beginPath();
      ctx.moveTo(xOf(0) + dx, H + 2);
      for (let c = 0; c < P.cols; c++) ctx.lineTo(xOf(c) + dx, yOf(l.a[c] / 100) + dy);
      ctx.lineTo(xOf(P.cols - 1) + dx, H + 2);
      ctx.closePath();
      ctx.globalAlpha = e;
      ctx.fillStyle = colors[k];
      ctx.fill();
      ctx.globalAlpha = 1;

      for (const m of mists) {
        if (m.k !== k) continue;
        const u = ((m.u + t * m.speed * 0.001) % 1.6) - 0.3;
        const cx = u * W + dx;
        const cy = yHi + (yLo - yHi) * (0.3 + (0.4 * k) / L);
        const rx = m.w * W, ry = m.h * H;
        const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, rx);
        g.addColorStop(0, `rgba(246, 244, 238, ${m.a * e})`);
        g.addColorStop(1, "rgba(246, 244, 238, 0)");
        ctx.save();
        ctx.translate(cx, cy); ctx.scale(1, ry / rx); ctx.translate(-cx, -cy);
        ctx.fillStyle = g;
        ctx.fillRect(cx - rx, cy - rx, rx * 2, rx * 2);
        ctx.restore();
      }
    }
    // the valley floor falls into shadow, which also carries the footer text
    const sh = ctx.createLinearGradient(0, H * 0.7, 0, H);
    sh.addColorStop(0, "rgba(30, 41, 40, 0)");
    sh.addColorStop(0.55, "rgba(30, 41, 40, 0.55)");
    sh.addColorStop(1, "rgba(30, 41, 40, 0.92)");
    ctx.fillStyle = sh;
    ctx.fillRect(0, H * 0.7, W, H * 0.3);
  }

  let t0 = 0;
  const INTRO = L * STAGGER + RISE + 300;
  function frame(now) {
    if (!t0) t0 = now;
    const t = now - t0;
    draw(t, t < INTRO ? t : null);
    requestAnimationFrame(frame);
  }

  let rq = 0;
  addEventListener("resize", () => {
    cancelAnimationFrame(rq);
    rq = requestAnimationFrame(() => { fitWordmark(); layout(); if (reduced) draw(0, null); });
  });

  fitWordmark();
  layout();
  if (reduced) draw(0, null);
  else requestAnimationFrame(frame);
  (document.fonts ? document.fonts.ready : Promise.resolve()).then(() => {
    fitWordmark();
    body.classList.add("ready");
  });
})();
