#!/usr/bin/env node
/**
 * Headless Chromium + axe-core audit for aayushmanda.github.io.
 * Expects a local static server running at BASE_URL (default http://127.0.0.1:8765).
 */
"use strict";

const { chromium } = require("playwright");
const { AxeBuilder } = require("@axe-core/playwright");

const BASE_URL = process.env.BASE_URL || "http://127.0.0.1:8765";

const PAGES = [
  "/",
  "/papers/",
  "/teaching/",
  "/research_blog/",
  "/research_blog/auto-assessment-agent.html",
  "/research_blog/diffusion-autoencoders.html",
  "/research_blog/handcoded-programs-slides.html",
  "/research_blog/mechanistic-interpretability-nnsight.html",
  "/research_blog/privacy-saturation-noisy-sgd.html",
  "/research_blog/preference-rankings.html",
  "/404.html",
];

const VIEWPORTS = [
  { name: "desktop", width: 1280, height: 800 },
  { name: "mobile", width: 375, height: 812 },
];

(async () => {
  const errors = [];
  const browser = await chromium.launch();

  try {
    for (const scheme of ["light", "dark"]) {
      for (const vp of VIEWPORTS) {
        const context = await browser.newContext({
          viewport: { width: vp.width, height: vp.height },
          colorScheme: scheme,
        });
        const page = await context.newPage();

        // Skip external CDN flakiness in CI while auditing all local assets strictly.
        await page.route("**/*", (route) => {
          const url = route.request().url();
          if (url.startsWith(BASE_URL) || url.startsWith("data:")) {
            route.continue();
          } else {
            route.abort();
          }
        });

        for (const path of PAGES) {
          const pageErrors = [];
          const failedLocal = [];

          const onPageError = (err) => pageErrors.push(err.message);
          const onResponse = (res) => {
            if (res.url().startsWith(BASE_URL) && res.status() >= 400) {
              failedLocal.push(`${res.status()} ${res.url()}`);
            }
          };

          page.on("pageerror", onPageError);
          page.on("response", onResponse);

          await page.goto(`${BASE_URL}${path}`, { waitUntil: "domcontentloaded" });
          await page.waitForTimeout(150);

          // Check horizontal overflow
          const overflow = await page.evaluate(() => {
            return document.documentElement.scrollWidth > document.documentElement.clientWidth + 1;
          });
          if (overflow) {
            errors.push(`[${scheme}/${vp.name}] ${path}: horizontal overflow detected`);
          }

          // Check non-lazy visible images loaded and have sane rendered proportions
          const imgIssues = await page.evaluate(() => {
            const bad = [];
            for (const img of document.querySelectorAll("img")) {
              if (img.loading === "lazy") continue;
              const src = img.getAttribute("src");
              if (img.complete && img.naturalWidth === 0) {
                bad.push(`broken: ${src}`);
                continue;
              }
              const r = img.getBoundingClientRect();
              if (r.width > 0 && r.height > 0 && img.naturalWidth > 0) {
                const natRatio = img.naturalWidth / img.naturalHeight;
                const renRatio = r.width / r.height;
                const ratioDiff = Math.max(natRatio / renRatio, renRatio / natRatio);
                if (ratioDiff > 2.2) {
                  bad.push(`distorted (${Math.round(r.width)}x${Math.round(r.height)}): ${src}`);
                }
              }
            }
            return bad;
          });
          if (imgIssues.length > 0) {
            errors.push(`[${scheme}/${vp.name}] ${path}: image issues: ${imgIssues.join(", ")}`);
          }

          // Run axe-core WCAG 2.1 AA audit on desktop for both color schemes
          if (vp.name === "desktop") {
            const axe = await new AxeBuilder({ page })
              .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
              .analyze();
            const severe = axe.violations.filter((v) =>
              ["critical", "serious"].includes(v.impact)
            );
            for (const v of severe) {
              errors.push(
                `[${scheme}] ${path}: axe ${v.impact} (${v.id}): ${v.help} [${v.nodes.length} node(s)]`
              );
            }
          }

          for (const msg of pageErrors) {
            errors.push(`[${scheme}/${vp.name}] ${path}: uncaught error: ${msg}`);
          }
          for (const msg of failedLocal) {
            errors.push(`[${scheme}/${vp.name}] ${path}: failed local request: ${msg}`);
          }

          page.off("pageerror", onPageError);
          page.off("response", onResponse);
        }

        // Verify theme toggle works interactively on homepage
        if (vp.name === "desktop" && scheme === "light") {
          await page.goto(`${BASE_URL}/`, { waitUntil: "domcontentloaded" });
          await page.click(".theme-toggle");
          await page
            .waitForFunction(() => document.documentElement.getAttribute("data-theme") === "dark", {
              timeout: 1500,
            })
            .catch(() => {});
          const stateAfter = await page.evaluate(() => ({
            attr: document.documentElement.getAttribute("data-theme"),
            meta: document.querySelector('meta[name="color-scheme"]')?.getAttribute("content"),
            themeColor: document.querySelector('meta[name="theme-color"]')?.getAttribute("content"),
          }));
          if (stateAfter.attr !== "dark" || stateAfter.meta !== "dark" || stateAfter.themeColor !== "#101319") {
            errors.push(`theme-toggle failed to switch to dark: ${JSON.stringify(stateAfter)}`);
          }
          await page.click(".theme-toggle");
          await page
            .waitForFunction(() => document.documentElement.getAttribute("data-theme") === null, {
              timeout: 1500,
            })
            .catch(() => {});
          const stateReset = await page.evaluate(() => ({
            attr: document.documentElement.getAttribute("data-theme"),
            meta: document.querySelector('meta[name="color-scheme"]')?.getAttribute("content"),
            themeColor: document.querySelector('meta[name="theme-color"]')?.getAttribute("content"),
          }));
          if (stateReset.attr !== null || stateReset.meta !== "light dark" || stateReset.themeColor !== "#ffffff") {
            errors.push(`theme-toggle failed to reset to system: ${JSON.stringify(stateReset)}`);
          }
        }

        await context.close();
      }
    }
  } finally {
    await browser.close();
  }

  if (errors.length > 0) {
    console.error(`FAIL: ${errors.length} browser audit issue(s):`);
    for (const err of errors) console.error(`  - ${err}`);
    process.exit(1);
  }

  console.log(`OK: audited ${PAGES.length} pages across light/dark modes and desktop/mobile viewports.`);
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
