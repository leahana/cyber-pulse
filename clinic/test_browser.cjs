// node clinic/test_browser.cjs，使用隔离的无头浏览器。只加载本地交付物和脱敏样例。
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
let chromium;
try {
  chromium = require("playwright").chromium;
} catch {
  chromium = require(path.join(process.env.APPDATA, "npm/node_modules/playwright")).chromium;
}
const root = path.resolve(__dirname, "..");
const sample = name => path.join(root, "samples", "sample_" + name + ".json");
const localFile = (name, buffer) => ({ name, mimeType: "text/plain", buffer });
const opts = { headless: true };
const exe = [process.env.CHROME_PATH,
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
].find(p => p && fs.existsSync(p));
if (exe) opts.executablePath = exe;

async function check(browser, width) {
  const page = await browser.newPage({viewport: {width, height: 780}});
  page.setDefaultTimeout(4000);
  const errors = [], outgoing = [];
  page.on("pageerror", err => errors.push(err.message));
  page.on("request", request => {
    if (!request.url().startsWith("file:")) outgoing.push(request.resourceType());
  });
  await page.route(/^https?:/, route => route.abort());
  await page.goto(pathToFileURL(path.join(root, "dist/cyberclinic.html")).href);
  const text = id => page.locator(id).innerText();
  const cmds = () => page.locator("#commands code").allTextContents();
  const click = id => page.locator(id).click();
  const fits = async () => assert(await page.evaluate(() =>
    document.documentElement.scrollWidth <= document.documentElement.clientWidth));
  const importFile = async (selector, files, awaited) => {
    await page.locator(selector).setInputFiles(files);
    await page.waitForFunction(s => document.querySelector(s).innerText.length > 0, awaited);
  };

  await click("[data-example=space]");
  await click("#inspect");
  assert.match(await text("#headline"), /\+11\.50/);
  await click("#pending");
  assert.deepEqual(await cmds(), ["/clinic 线索 space", "/clinic C盘 200 3.5", "/clinic 复查 200 15", "/clinic 还没好"]);
  assert.match(await text("#summary"), /出错前/);
  await fits();
  await click("#reset");
  assert.deepEqual(await cmds(), []);
  assert.equal(await page.locator("#summary").textContent(), "");
  await click("[data-example=restart]");
  assert.match(await text("#answer"), /转储/);
  assert(await page.locator("#inspect").isHidden());
  await click("[data-example=dns]");
  assert.deepEqual(await cmds(), ["/clinic 线索 dns timeout"]);
  await click("#solved");
  assert.equal((await cmds()).at(-1), "/clinic 解决了");

  const marker = "PRIVATE_TEST_MARKER";
  const raw = marker + "<img src=x onerror=alert(1)> 0x80070005";
  await page.locator("#raw").fill(raw);
  await click("#checkLog");
  assert.deepEqual(await cmds(), ["/clinic 线索 denied"]);
  assert.equal(await page.locator("#raw").inputValue(), "");
  assert(!(await text("body")).includes(marker));
  assert.equal(await page.locator("img").count(), 0);
  await importFile("#logs", localFile("test.log", Buffer.from("\uFEFF" + raw, "utf16le")), "#commands");
  assert.deepEqual(await cmds(), ["/clinic 线索 denied"]);
  await importFile("#logs", localFile("test.txt", Buffer.from("unrecognized")), "#commands");
  assert.deepEqual(await cmds(), ["/clinic 线索 unknown"]);
  await importFile("#logs", localFile("bad.log", Buffer.alloc(2097153)), "#issue");
  assert.deepEqual(await cmds(), []);
  await importFile("#logs", localFile("bad.txt", Buffer.alloc(100)), "#issue");
  assert.match(await text("#issue"), /读取失败/);
  await click("#driveTab");
  await importFile("#jsonFiles", [sample("after"), sample("before")], "#commands");
  assert.deepEqual(await cmds(), [
    "/clinic C盘 200 38.32 shader=12.65 update=6.15 keep=2.76",
    "/clinic 复查 200 106.84"
  ]);
  assert.match(await text("#headline"), /\+68\.52/);
  assert.match(await text("#warning"), /迁移/);
  await fits();
  const other = JSON.parse(fs.readFileSync(sample("after"), "utf8"));
  other.meta.computer += "-other";
  await importFile("#jsonFiles", [localFile("a.json", fs.readFileSync(sample("before"))),
    localFile("b.json", Buffer.from(JSON.stringify(other)))], "#issue");
  assert.match(await text("#issue"), /无法配对/);
  assert.deepEqual(await cmds(), []);
  await importFile("#jsonFiles", localFile("bad.json", Buffer.from("{" + marker)), "#issue");
  assert(!(await text("body")).includes(marker));
  await page.fill("#total", "100");
  await page.fill("#free", "120");
  await click("#calc");
  assert.match(await text("#issue"), /超过/);
  await page.fill("#free", "0");
  await click("#calc");
  assert.match(await text("#answer"), /10%/);
  await page.fill("#after", "1.01");
  await click("#calc");
  assert.match(await text("#headline"), /\+1\.01/);
  await click("#reset");
  assert.deepEqual(await cmds(), []);
  assert.deepEqual(outgoing, []);
  assert.deepEqual(errors, []);
  await page.close();
  console.log(width + "px OK · examples, redaction, file limits, snapshots, review, no network");
}

(async () => {
  const browser = await chromium.launch(opts);
  try {
    for (const width of [360, 768, 1100]) await check(browser, width);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
