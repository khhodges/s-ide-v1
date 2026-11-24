/* Integrated, real-data review verification. Blocks every non-read request. */
const {chromium} = require("playwright");
const {execFileSync} = require("node:child_process");
const fs = require("node:fs/promises");
const assert = require("node:assert/strict");

(async () => {
  const origin = process.env.IDE_TEST_ORIGIN ||
    (process.env.REPLIT_DEV_DOMAIN && "https://" + process.env.REPLIT_DEV_DOMAIN);
  assert(origin, "Set IDE_TEST_ORIGIN to the running development IDE.");
  const catalog = await (await fetch(origin + "/api/development-image/private-reviews")).json();
  assert(catalog.ok && catalog.entries.length, "Export retained evidence before this live-data test.");
  const record = await (await fetch(origin + "/api/development-image/private-reviews/" + catalog.entries[0].id)).json();
  assert(record.ok);
  const browser = await chromium.launch({
    executablePath: execFileSync("which", ["chromium"], {encoding: "utf8"}).trim(),
    headless: true, args: ["--no-sandbox"],
  });
  try {
    const context = await browser.newContext({viewport: {width: 1440, height: 1000}});
    const page = await context.newPage();
    const errors = [], writes = [];
    page.on("pageerror", error => errors.push(error.message));
    await context.route("**/*", route => {
      const request = route.request();
      if (!["GET", "HEAD", "OPTIONS"].includes(request.method())) {
        writes.push(new URL(request.url()).pathname);
        return route.abort("blockedbyclient");
      }
      return route.continue();
    });
    await page.goto(origin + "/simulator/#development-image?review=" + record.id);
    const ui = page.frameLocator("#developmentImageFrame");
    await ui.getByRole("heading", {name: "Private build review", exact: true}).waitFor();
    await ui.getByRole("tab", {name: "Overview", exact: true}).waitFor();
    assert.match(await ui.locator(".pbr-verdict").innerText(), /NOT a Genesis V2 candidate/);
    assert.match(page.url(), new RegExp("review=" + record.id));
    const selection = await page.evaluate(() => window.DevelopmentImageView.selection());
    assert(await page.evaluate(async () => {
      try { await window.DevelopmentImageView.selectForSimulation(); return false; }
      catch (error) { return /review is read-only/.test(error.message); }
    }), "Global Run/Step preparation must also be blocked while inspecting a review.");

    await ui.getByRole("tab", {name: "Namespaces & slots", exact: true}).click();
    const first = record.namespaces[0];
    await ui.getByRole("button", {name: `${first.index} · ${first.name}`, exact: true}).click();
    const uart = first.slots.find(s => s.name === "ide.Artix7.UART");
    assert(uart, "The retained review must expose the approved private UART.");
    await ui.getByRole("button", {name: uart.name, exact: true}).click();
    assert.match(await ui.locator(".pbr-detail").innerText(), /covers 2 words \(8 bytes\)/);
    const lump = first.slots.find(s => s.lump);
    await ui.getByRole("button", {name: lump.name, exact: true}).click();
    await ui.locator("summary").filter({hasText: "API / methods"}).click();
    await ui.locator("summary").filter({hasText: "embedded source"}).click();
    const texts = await ui.locator(".pbr-detail pre").allTextContents();
    assert(texts.includes(lump.lump.embeddedSource), "The exact retained source must be visible.");

    await ui.getByRole("tab", {name: /^References/}).click();
    await ui.getByRole("checkbox", {name: "unresolved NULL only"}).check();
    assert.equal(await ui.locator("tbody tr").count(), record.bindingSummary.unresolvedReferences);
    await ui.getByPlaceholder("Filter references: namespace, slot, row name, status, target").fill("a definitely absent reference");
    assert.equal(await ui.locator("tbody tr").count(), 0);

    await ui.getByRole("tab", {name: /^Threads/}).click();
    assert.equal(await ui.locator(".pbr-card").count(), record.threads.length);
    assert(!(await ui.locator("main").innerText()).includes("MISMATCH"),
      "Uncompared Boot.Threads must not be labeled as template mismatches.");

    await ui.getByRole("tab", {name: /^Image words/}).click();
    await ui.getByRole("textbox", {name: "Jump to byte index"}).fill("65536");
    await ui.getByRole("button", {name: "Go", exact: true}).click();
    assert.equal(await ui.locator("tbody tr").first().locator("td").first().innerText(), "16384");
    assert.equal(await ui.locator("tbody tr").count(), 128);
    const downloading = page.waitForEvent("download");
    await ui.getByRole("button", {name: "Export JSON", exact: true}).click();
    const download = await downloading;
    const exported = JSON.parse(await fs.readFile(await download.path(), "utf8"));
    assert.equal(exported.id, record.id);
    assert.deepEqual(exported.imageWords, record.imageWords);

    // Exercise explicit empty/error handling without altering server data.
    const endpoint = "**/api/development-image/private-reviews";
    await page.route(endpoint, route => route.fulfill({
      contentType: "application/json", body: '{"ok":true,"entries":[]}',
    }));
    await ui.getByRole("button", {name: "Re-read", exact: true}).click();
    // Exact-id links remain inspectable even if not returned in the catalog.
    await ui.getByRole("tab", {name: "Overview", exact: true}).waitFor();
    await page.route(endpoint, route => route.fulfill({
      status: 409, contentType: "application/json",
      body: '{"ok":false,"error":"Test evidence unavailable"}',
    }));
    await ui.getByRole("button", {name: "Re-read", exact: true}).click();
    await ui.getByRole("alert").filter({hasText: "Test evidence unavailable"}).waitFor();
    await page.unroute(endpoint);
    await ui.getByRole("button", {name: "Retry", exact: true}).click();
    await ui.getByRole("tab", {name: "Overview", exact: true}).waitFor();
    assert.deepEqual(writes, [], "Opening, inspecting and exporting the review must be GET-only.");
    assert.deepEqual(errors, [], "The integrated review must have no uncaught browser errors.");
    await ui.getByRole("button", {name: "Close review", exact: true}).click();
    await page.waitForFunction(() => !window.DevelopmentImageView.review());
    assert.equal(await page.evaluate(() => window.DevelopmentImageView.selection()), selection);
    await context.close();
    console.log("PASS: real-data integrated review, source, NULL filtering, Thread evidence, paged words, export, errors, return and zero write requests.");
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
