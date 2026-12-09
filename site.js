// corsicadata.com: Corsica's mountains as 64 elevation profiles (one per line of longitude),
// drawn from real elevation data (see _tools/bake_views.py). The island is turned a quarter
// clockwise: south (Bonifacio) on the left, north (Cap Corse) on the right, west at the back.
// The lines start flat and all one colour, then the mountains rise from the back row to the
// front, darkening as they grow. The line under the cursor turns red.
(function () {
  const body = document.body;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const canvas = document.querySelector(".scene canvas");
  const markEl = document.querySelector(".mark"), introEl = document.querySelector(".intro");

  // Settings chosen by Sri in the tuning prototype (Dec 9).
  const ANGLE = 63;          // camera angle above the horizon, degrees
  const SIZE = 0.65;         // share of the largest block that fits
  const TOP = 0.13;          // highest the mountains may reach, share of page height
  const BOTTOM = 0.99;       // where the front row sits, share of page height
  const ISLAND = 0.98;       // darkness of the island part of each line
  const SEA = 0.13;          // darkness of the flat sea part
  const WEIGHT = 1.05;       // line width, px
  const RISE_TIME = 3.6;     // seconds for the whole rise
  const CLEAR = 41;          // space kept around the text where lines pass behind it, px
  const INK = "29, 29, 26", ACCENT = "176, 82, 54";

  const D = window.CD_RIDGES;
  const ROWS = D.rows.map((r) => r.slice().reverse());   // data runs north -> south
  const N = ROWS.length, COLS = D.cols;

  // ---------- wordmark: "Corsica" over "Data", sized to its box ----------
  const measureCtx = document.createElement("canvas").getContext("2d");
  function fitWordmark() {
    const cs = getComputedStyle(document.querySelector(".page"));
    const contentW = innerWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    const small = innerWidth < 720;
    measureCtx.font = '100 100px Jost, "Helvetica Neue", Arial, sans-serif';
    const per100 = Math.max(measureCtx.measureText("Corsica").width, measureCtx.measureText("Data").width) / 100;
    const size = Math.min((small ? contentW * 0.98 : contentW * 0.5) / per100,
                          (innerHeight * (small ? 0.34 : 0.44)) / (2 * 0.84));
    document.documentElement.style.setProperty("--wm-size", size.toFixed(1) + "px");
  }

  // ---------- text measurement ----------
  const inkRect = (el) => { const r = document.createRange(); r.selectNodeContents(el); return r.getBoundingClientRect(); };
  // The letters themselves, without the font's spare room above and below.
  function glyphRect(el) {
    const box = inkRect(el), cs = getComputedStyle(el);
    measureCtx.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    const m = measureCtx.measureText(el.textContent);
    const baseline = box.top + m.fontBoundingBoxAscent;
    const left = box.left - m.actualBoundingBoxLeft, right = Math.max(box.right, box.left + m.actualBoundingBoxRight);
    const top = baseline - m.actualBoundingBoxAscent, bottom = baseline + m.actualBoundingBoxDescent;
    return { left, right, top, bottom, width: right - left, height: bottom - top };
  }
  const textEls = [...markEl.querySelectorAll("span"), ...introEl.children];

  // Tagline + email at the right edge, level with "Data", when there is room; otherwise
  // (phones) under the wordmark.
  function placeIntro() {
    const page = document.querySelector(".page"), pr = page.getBoundingClientRect();
    introEl.classList.remove("beside");
    introEl.style.left = introEl.style.top = "";
    const [corsicaEl, dataEl] = markEl.querySelectorAll("span");
    const data = inkRect(dataEl), corsica = inkRect(corsicaEl);
    const pad = parseFloat(getComputedStyle(page).paddingRight);
    const w = introEl.getBoundingClientRect().width;
    const left = innerWidth - pad - w;
    if (innerWidth < 720 || left < data.right + Math.max(32, innerWidth * 0.035)) return;
    introEl.classList.add("beside");
    // the email's baseline lines up with the baseline of "Data"
    measureCtx.font = `100 ${parseFloat(getComputedStyle(markEl).fontSize)}px Jost, "Helvetica Neue", Arial, sans-serif`;
    const baseline = data.top + measureCtx.measureText("Data").fontBoundingBoxAscent;
    const contact = introEl.querySelector(".contact"), ib = introEl.getBoundingClientRect();
    const tail = ib.bottom - inkRect(contact).bottom + inkRect(contact).height * 0.22;
    introEl.style.left = `${left - pr.left}px`;
    introEl.style.top = `${Math.max(corsica.bottom, baseline - ib.height + tail) - pr.top}px`;
  }

  // ---------- layout ----------
  let ctx, W, H, x0, x1, yA, yB, amp, clearRects = [];
  const base = (k) => yA + ((yB - yA) * k) / (N - 1);
  const xOf = (c) => x0 + ((x1 - x0) * c) / (COLS - 1);
  const rowPeak = ROWS.map((r) => Math.max(0, ...r) / 255);

  // Seen from a camera at ANGLE above the horizon, the rows spread out by sin(angle) and the
  // peaks stand up by cos(angle). The block grows until a peak would pass TOP, then is scaled
  // to SIZE. Lines may pass behind the text; they fade out around it (see draw()).
  function layout() {
    placeIntro();
    const dpr = Math.min(devicePixelRatio || 1, 2);
    W = innerWidth; H = innerHeight;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const narrow = W < 720;
    const pad = parseFloat(getComputedStyle(document.querySelector(".page")).paddingLeft);
    x0 = narrow ? 0 : pad; x1 = narrow ? W : W - pad;
    yB = H * BOTTOM;
    const topLimit = H * TOP, th = (ANGLE * Math.PI) / 180, dF = Math.sin(th), aF = Math.cos(th);
    const fits = (S) => {
      const top = yB - S * dF, a = S * aF;
      if (top < topLimit) return false;
      for (let k = 0; k < N; k++) if (top + ((yB - top) * k) / (N - 1) - rowPeak[k] * a < topLimit) return false;
      return true;
    };
    let lo = 0, hi = H * 4;
    for (let i = 0; i < 40; i++) { const mid = (lo + hi) / 2; if (fits(mid)) lo = mid; else hi = mid; }
    const S = lo * SIZE;
    yA = yB - S * dF;
    amp = S * aF;
    clearRects = textEls.map(glyphRect);
  }

  // ---------- the rise: back row first, island darkening as it grows ----------
  const DELAY = 300, RISE = RISE_TIME * 500, STAGGER = (RISE_TIME * 500 - DELAY) / (N - 1);
  const INTRO = DELAY + (N - 1) * STAGGER + RISE;
  const riseOf = (k, t) => {
    if (t == null) return 1;
    const x = Math.min(1, Math.max(0, (t - DELAY - k * STAGGER) / RISE));
    return 1 - Math.pow(1 - x, 3);
  };
  const lineY = (k, c, t) => {
    const v = ROWS[k][c], by = base(k);
    return v < 0 ? by : by - (v / 255) * riseOf(k, t) * amp;
  };

  // ---------- hover: the line actually drawn under the cursor ----------
  let mx = -1, my = -1, hoverT = -1e9;
  addEventListener("pointermove", (e) => { mx = e.clientX; my = e.clientY; hoverT = performance.now(); }, { passive: true });
  document.addEventListener("mouseleave", () => { hoverT = -1e9; });
  function rowUnderCursor() {
    if (mx < x0 || mx > x1) return -1;
    const c = Math.round(((mx - x0) / (x1 - x0)) * (COLS - 1));
    let front = Infinity, best = -1, bestD = Infinity;
    for (let k = N - 1; k >= 0; k--) {           // a line is visible only above every row in front of it
      const y = lineY(k, c, null);
      if (y < front - 0.3) {
        const d = Math.abs(y - my);
        if (d < bestD) { bestD = d; best = k; }
        front = y;
      }
    }
    return bestD < 40 ? best : -1;
  }

  // ---------- drawing ----------
  // Hidden lines are removed with a "floating horizon": rows are drawn front to back, and each
  // keeps only the parts above everything already drawn in front of it. Where a line dips
  // behind, the cut is placed exactly where it crosses the horizon.
  const horizon = new Float32Array(COLS), ys = new Float32Array(COLS);
  function draw(t, introT) {
    ctx.clearRect(0, 0, W, H);
    let hl = -1;
    if (!reduced && introT == null) {
      const under = performance.now() - hoverT < 4000 ? rowUnderCursor() : -1;
      hl = under >= 0 ? under : Math.round((N - 1) * (0.5 - 0.5 * Math.cos(t / 9000)));
    }
    horizon.fill(Infinity);
    const dx = (x1 - x0) / (COLS - 1);
    for (let k = N - 1; k >= 0; k--) {
      const row = ROWS[k];
      for (let c = 0; c < COLS; c++) ys[c] = lineY(k, c, introT);
      const sea = new Path2D(), land = new Path2D();
      let penS = false, penL = false;
      for (let c = 0; c < COLS - 1; c++) {
        const y0 = ys[c], y1 = ys[c + 1], d0 = y0 - horizon[c], d1 = y1 - horizon[c + 1];
        const v0 = d0 < -0.05, v1 = d1 < -0.05;
        if (!v0 && !v1) { penS = penL = false; continue; }
        const xa = xOf(c);
        let ax = xa, ay = y0, bx = xa + dx, by = y1, cut = false;
        if (v0 !== v1) {
          const f = d0 / (d0 - d1), cx = xa + f * dx, cy = y0 + f * (y1 - y0);
          if (v0) { bx = cx; by = cy; } else { ax = cx; ay = cy; cut = true; }
        }
        // each segment belongs to either the island or the sea, so it is drawn once
        if (row[c] >= 0 || row[c + 1] >= 0) {
          if (!penL || cut) land.moveTo(ax, ay);
          land.lineTo(bx, by);
          penL = v1; penS = false;
        } else {
          if (!penS || cut) sea.moveTo(ax, ay);
          sea.lineTo(bx, by);
          penS = v1; penL = false;
        }
      }
      for (let c = 0; c < COLS; c++) if (ys[c] < horizon[c]) horizon[c] = ys[c];
      const on = k === hl;
      ctx.strokeStyle = on ? `rgba(${ACCENT}, 0.35)` : `rgba(${INK}, ${SEA})`;
      ctx.lineWidth = Math.min(0.8, WEIGHT);
      ctx.stroke(sea);
      const a = SEA + (ISLAND - SEA) * riseOf(k, introT);     // starts the colour of the sea
      ctx.strokeStyle = on ? `rgba(${ACCENT}, 0.95)` : `rgba(${INK}, ${a})`;
      ctx.lineWidth = on ? WEIGHT * 1.6 : WEIGHT;
      ctx.stroke(land);
    }
    // where lines pass behind the text, they fade out around it
    ctx.save();
    ctx.globalCompositeOperation = "destination-out";
    for (const r of clearRects) for (let i = 0; i < 8; i++) {
      const pad = 6 + ((7 - i) / 7) * (CLEAR - 6);
      ctx.globalAlpha = i === 7 ? 1 : 0.22;
      ctx.beginPath();
      ctx.roundRect(r.left - pad, r.top - pad * 0.6, r.width + pad * 2, r.height + pad * 1.2, pad);
      ctx.fill();
    }
    ctx.restore();
  }

  let t0 = 0;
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
    layout();                                   // text positions depend on the web font
    if (reduced) draw(0, null);
    body.classList.add("ready");
  });
})();
