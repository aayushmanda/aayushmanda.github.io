(function () {
  var canvas = document.getElementById("lorenz-canvas");
  if (!canvas) return;

  var ctx = canvas.getContext("2d");
  if (!ctx) return;

  var x = 0.01;
  var y = 0;
  var z = 0;
  var sigma = 10;
  var rho = 28;
  var beta = 8 / 3;
  var dt = 0.005;
  var stepsPerFrame = 3;
  var trailMax = 1200;
  var designHeight = 260;
  var bandCount = 24;
  var minAlpha = 0.1;
  var maxAlpha = 0.96;
  var trail = [];
  var rafId = null;
  var startTime = performance.now();

  var isDarkTheme = false;
  var darkQuery = window.matchMedia("(prefers-color-scheme: dark)");
  var motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");

  function rk4Step() {
    var k1x = sigma * (y - x);
    var k1y = x * (rho - z) - y;
    var k1z = x * y - beta * z;

    var x2 = x + 0.5 * dt * k1x;
    var y2 = y + 0.5 * dt * k1y;
    var z2 = z + 0.5 * dt * k1z;
    var k2x = sigma * (y2 - x2);
    var k2y = x2 * (rho - z2) - y2;
    var k2z = x2 * y2 - beta * z2;

    var x3 = x + 0.5 * dt * k2x;
    var y3 = y + 0.5 * dt * k2y;
    var z3 = z + 0.5 * dt * k2z;
    var k3x = sigma * (y3 - x3);
    var k3y = x3 * (rho - z3) - y3;
    var k3z = x3 * y3 - beta * z3;

    var x4 = x + dt * k3x;
    var y4 = y + dt * k3y;
    var z4 = z + dt * k3z;
    var k4x = sigma * (y4 - x4);
    var k4y = x4 * (rho - z4) - y4;
    var k4z = x4 * y4 - beta * z4;

    x += (dt / 6) * (k1x + 2 * k2x + 2 * k3x + k4x);
    y += (dt / 6) * (k1y + 2 * k2y + 2 * k3y + k4y);
    z += (dt / 6) * (k1z + 2 * k2z + 2 * k3z + k4z);
  }

  // Warm up onto the attractor so the initial curve has no transient tail.
  for (var w = 0; w < 500; w += 1) {
    rk4Step();
  }

  function integrate(count) {
    for (var i = 0; i < count; i += 1) {
      rk4Step();
      trail.push({ x: x, y: y, z: z });
    }
    if (trail.length > trailMax) {
      trail.splice(0, trail.length - trailMax);
    }
  }

  function refreshTheme() {
    var stored = document.documentElement.getAttribute("data-theme");
    isDarkTheme = stored ? stored === "dark" : darkQuery.matches;
    if (!rafId) draw(performance.now());
  }

  function bandColor(baseHue, t) {
    var hue = (baseHue - (1 - t) * 70 + 360) % 360;
    var sat = isDarkTheme ? 96 : 90;
    var light = isDarkTheme ? 64 : 47;
    return "hsl(" + hue.toFixed(1) + ", " + sat + "%, " + light + "%)";
  }

  function resize() {
    var rect = canvas.getBoundingClientRect();
    if (rect.width < 1 || rect.height < 1) return;
    var scale = Math.min(4, Math.max(3, (window.devicePixelRatio || 1) * 2));
    canvas.width = Math.max(1, Math.round(rect.width * scale));
    canvas.height = Math.max(1, Math.round(rect.height * scale));
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    draw(performance.now());
  }

  function project(point, rect) {
    var sc = rect.height / designHeight;
    return {
      x: rect.width * 0.5 + point.x * 9.5 * sc,
      y: rect.height * 0.96 - point.z * 4.8 * sc + point.y * 0.75 * sc
    };
  }

  function draw(now) {
    var rect = canvas.getBoundingClientRect();
    if (rect.width < 1 || rect.height < 1) return;
    ctx.clearRect(0, 0, rect.width, rect.height);
    if (trail.length < 3) return;

    var elapsedSec = motionQuery.matches ? 0 : (now - startTime) / 1000;
    var baseHue = (210 + elapsedSec * 20) % 360;

    var pts = new Array(trail.length);
    for (var p = 0; p < trail.length; p += 1) {
      pts[p] = project(trail[p], rect);
    }

    ctx.lineWidth = 1.25;
    ctx.lineJoin = "round";
    // Butt caps prevent double-blended dark dots where translucent bands meet.
    ctx.lineCap = "butt";

    var totalSegs = pts.length - 2;
    var segsPerBand = Math.max(1, Math.ceil(totalSegs / bandCount));

    for (var b = 0; b < bandCount; b += 1) {
      var s0 = b * segsPerBand;
      if (s0 >= totalSegs) break;
      var s1 = Math.min(totalSegs, s0 + segsPerBand);

      var t = b / Math.max(1, bandCount - 1);
      ctx.globalAlpha = minAlpha + (maxAlpha - minAlpha) * t * t;
      ctx.strokeStyle = bandColor(baseHue, t);

      var startX = s0 === 0 ? pts[0].x : (pts[s0].x + pts[s0 + 1].x) * 0.5;
      var startY = s0 === 0 ? pts[0].y : (pts[s0].y + pts[s0 + 1].y) * 0.5;

      ctx.beginPath();
      ctx.moveTo(startX, startY);
      for (var i = s0 + 1; i <= s1; i += 1) {
        var midX = (pts[i].x + pts[i + 1].x) * 0.5;
        var midY = (pts[i].y + pts[i + 1].y) * 0.5;
        ctx.quadraticCurveTo(pts[i].x, pts[i].y, midX, midY);
      }
      if (s1 === totalSegs) {
        ctx.lineTo(pts[pts.length - 1].x, pts[pts.length - 1].y);
      }
      ctx.stroke();
    }

    ctx.globalAlpha = 1;
  }

  function tick(now) {
    rafId = null;
    if (document.hidden || motionQuery.matches) return;
    integrate(stepsPerFrame);
    draw(now);
    rafId = window.requestAnimationFrame(tick);
  }

  function syncAnimation() {
    if (motionQuery.matches || document.hidden) {
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
        rafId = null;
      }
      if (trail.length < trailMax) {
        integrate(trailMax - trail.length);
      }
      draw(performance.now());
      return;
    }
    if (rafId === null) {
      rafId = window.requestAnimationFrame(tick);
    }
  }

  refreshTheme();
  resize();
  syncAnimation();

  window.addEventListener("resize", resize);
  if (window.ResizeObserver) new ResizeObserver(resize).observe(canvas);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(resize);
  window.addEventListener("themechange", refreshTheme);
  document.addEventListener("visibilitychange", syncAnimation);
  try {
    darkQuery.addEventListener("change", refreshTheme);
    motionQuery.addEventListener("change", syncAnimation);
  } catch (e) {}
})();
