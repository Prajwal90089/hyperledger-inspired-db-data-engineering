// Drives the real app in a browser, from the first admin login to an approved download.
// The app needs EX_S3_ENDPOINT_URL=http://127.0.0.1:9911, EX_S3_ALLOW_PLATFORM_CREDENTIALS=true and any AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY.
// SELF_SIGNED=1 accepts a test certificate.
// Usage: MAIL_DIR=... BOOTSTRAP=... SHOTS=... node e2e/full-flow.cjs   (against a fresh, empty platform)
const { chromium } = require("playwright");
const { createHmac } = require("crypto");
const fs = require("fs"), path = require("path"), os = require("os");
const { MAIL_DIR, BOOTSTRAP, SHOTS = "shots", URL: BASE = "http://localhost:8000" } = process.env;
fs.mkdirSync(SHOTS, { recursive: true });
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "ex-e2e-"));
const PASS = "correct horse battery", PHRASE = "my key passphrase";
const pause = (ms) => new Promise((r) => setTimeout(r, ms));

function totp(secret) {
  const bits = [...secret].map((c) => "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".indexOf(c).toString(2).padStart(5, "0")).join("");
  const key = Buffer.from(bits.match(/.{8}/g).map((b) => parseInt(b, 2))), t = Buffer.alloc(8);
  t.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const h = createHmac("sha1", key).update(t).digest(), o = h[19] & 15;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1e6).padStart(6, "0");
}
async function mail(to, test) {
  for (let i = 0; i < 80; i++) {
    for (const f of (fs.existsSync(MAIL_DIR) ? fs.readdirSync(MAIL_DIR) : []).sort().reverse()) {
      if (!f.endsWith(".eml")) continue;
      const raw = fs.readFileSync(path.join(MAIL_DIR, f), "utf8");
      if (new RegExp(`^To: ${to}`, "m").test(raw)) { const r = test(raw); if (r) return r; }
    }
    await pause(250);
  }
  throw new Error("No mail for " + to);
}
const inviteToken = (to) => mail(to, (raw) => {
  const text = raw + raw.split(/\r?\n\r?\n/).map((p) => Buffer.from(p.replace(/\s/g, ""), "base64").toString()).join("\n");
  return /set-password#([\w-]+)/.exec(text.replace(/=\r?\n/g, ""))?.[1];
});
async function keyFile(to, dataset) {
  const json = await mail(to, (raw) => raw.split(/\r?\n\r?\n/).flatMap((p) => { try { return [JSON.parse(Buffer.from(p.split("--")[0].replace(/\s/g, ""), "base64").toString())]; } catch { try { return [JSON.parse(p.split(/\r?\n--/)[0])]; } catch { return []; } } }).find((k) => k.fileName?.startsWith(dataset)));
  const f = path.join(tmp, `${to}-${Date.now()}.json`);
  fs.writeFileSync(f, JSON.stringify(json));
  return f;
}
function csv() {
  let seed = 7; const r = () => ((seed = (seed * 16807) % 2147483647) / 2147483647), n = () => r() + r() + r() + r() - 2;
  const rows = [];
  for (let i = 0; i < 900; i++) {
    const area = Math.round(1400 + 700 * n()), rooms = Math.max(1, Math.round(area / 500 + n())), age = Math.floor(r() * 40);
    const price = Math.round(area * 95 + rooms * 9000 - age * 900 + 9000 * n());
    const city = ["Pune", " Delhi", "Mumbai", "chennai", "N/A"][Math.floor(r() * 5)];
    rows.push([1000 + i, r() < 0.06 ? "" : area, rooms, r() < 0.03 ? "" : age, city, `buyer${i}@mail.com`, `2025-${String(1 + (i % 12)).padStart(2, "0")}-${String(1 + (i % 28)).padStart(2, "0")}`, i % 150 === 3 ? price * 12 : price, price > 140000 ? "yes" : "no"]);
  }
  rows.push(...rows.slice(10, 34));
  const f = path.join(tmp, "house_sales.csv");
  fs.writeFileSync(f, "sale_id,area_sqft,rooms,age_years,city,buyer_email,sold_on,price,premium\n" + rows.map((x) => x.join(",")).join("\n"));
  return f;
}

// A stand-in for S3 with one bucket: lists files and serves them.
const bucket = new Map();
const s3 = require("http").createServer((req, res) => {
  const url = new URL(req.url, "http://s3"), key = decodeURIComponent(url.pathname).split("/").slice(2).join("/");
  if (!key) {
    const list = [...bucket].filter(([k]) => k.startsWith(url.searchParams.get("prefix") ?? ""));
    res.setHeader("Content-Type", "application/xml");
    return res.end(`<?xml version="1.0"?><ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><IsTruncated>false</IsTruncated><KeyCount>${list.length}</KeyCount>${list.map(([k, f]) => `<Contents><Key>${k}</Key><LastModified>${f.at}</LastModified><ETag>"${f.etag}"</ETag><Size>${f.body.length}</Size></Contents>`).join("")}</ListBucketResult>`);
  }
  const f = bucket.get(key);
  if (!f) { res.statusCode = 404; return res.end(); }
  res.setHeader("ETag", `"${f.etag}"`); res.setHeader("Last-Modified", new Date(f.at).toUTCString()); res.setHeader("Content-Length", f.body.length);
  res.end(req.method === "HEAD" ? undefined : f.body);
}).listen(9911, "127.0.0.1");
const drop = (key, body) => bucket.set(key, { body, etag: require("crypto").createHash("md5").update(body).digest("hex"), at: new Date().toISOString() });

(async () => {
  const browser = await chromium.launch(), errors = [], started = Date.now();
  let shot = 0;
  const say = (t) => console.log(`${((Date.now() - started) / 1000).toFixed(0)}s ${t}`);
  async function person() {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: +(process.env.SCALE ?? 1), acceptDownloads: true, ignoreHTTPSErrors: !!process.env.SELF_SIGNED, colorScheme: "light" });
    const p = await ctx.newPage();
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("console", (m) => m.type() === "error" && !/status of 4\d\d/.test(m.text()) && errors.push(m.text()));
    p.setDefaultTimeout(20000);
    p.shot = async (name, full) => { await p.waitForTimeout(350); await p.screenshot({ path: path.join(SHOTS, `${String(++shot).padStart(2, "0")}-${name}.png`), fullPage: !!full }); };
    p.press_ = (name, exact = true) => p.getByRole("button", { name, exact }).first().click();
    return p;
  }
  const mfa = async (p) => { await p.press_("Show the QR code"); const s = await p.locator(".mono").innerText(); await p.getByLabel("6-digit code").fill(totp(s)); await p.press_("Continue"); };
  async function join(email, needsMfa) {
    const p = await person();
    await p.goto(`${BASE}/set-password#${await inviteToken(email)}`);
    await p.getByLabel("New password").fill(PASS); await p.getByLabel("Repeat password").fill(PASS); await p.press_("Save password");
    await p.getByLabel("Email").fill(email); await p.getByLabel("Password").fill(PASS); await p.press_("Sign in");
    if (needsMfa) await mfa(p);
    await p.locator(".side").waitFor();
    return p;
  }
  async function keys(p) {
    await p.goto(BASE + "/account");
    await p.getByLabel("Choose a passphrase").fill(PHRASE); await p.getByLabel("Repeat the passphrase").fill(PHRASE); await p.getByLabel("Your EnhanceX password").fill(PASS);
    const d = p.waitForEvent("download"); await p.press_("Create my keys"); await d;
    await p.getByText("Your keys are open on this page.").waitFor();
    await p.locator(".side a").first().click();
  }
  async function unlock(p, email, dataset) {
    await p.getByRole("link", { name: /^Alerts/ }).click(); await p.locator(".side a").first().click();
    await p.getByRole("link", { name: "House prices" }).click();
    await p.press_("Unlock");
    await p.getByLabel("Key file").setInputFiles(await keyFile(email, dataset));
    await p.locator(".work").waitFor();
  }
  try {
    const root = await person();
    await root.goto(BASE); await root.getByRole("heading", { name: "How it works" }).waitFor(); await root.shot("home", true);
    await root.setViewportSize({ width: 390, height: 844 }); await root.waitForTimeout(200); if (await root.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw new Error("The home page is wider than a phone"); await root.shot("home-phone", true); await root.setViewportSize({ width: 1440, height: 900 });
    await root.getByRole("link", { name: "Sign in", exact: true }).first().click(); await root.getByLabel("Password").waitFor(); await root.shot("login");
    await root.getByLabel("Email").fill("root@example.com"); await root.getByLabel("Password").fill(/password: (\S+)/.exec(fs.readFileSync(BOOTSTRAP, "utf8"))[1]); await root.press_("Sign in");
    await root.getByLabel("Temporary password").fill(/password: (\S+)/.exec(fs.readFileSync(BOOTSTRAP, "utf8"))[1]); await root.getByLabel("New password").fill(PASS); await root.press_("Save password");
    await mfa(root);
    await root.press_("Add company");
    await root.getByLabel("Company name").fill("Northwind Homes"); await root.getByLabel("Company admin's name").fill("Asha Admin"); await root.getByLabel("Company admin's email").fill("asha@example.com");
    await root.locator("dialog").getByRole("button", { name: "Add company" }).click();
    await root.getByText("Northwind Homes").waitFor();
    say("platform admin ready");

    const admin = await join("asha@example.com", true);
    await admin.getByRole("link", { name: "People" }).click();
    for (const [n, e, r] of [["Meera Manager", "meera", "manager"], ["Bala Bronze", "bala", "employee"], ["Sana Silver", "sana", "employee"], ["Gita Gold", "gita", "employee"]]) {
      await admin.press_("Invite person");
      const d = admin.locator("dialog");
      await d.getByLabel("Name").fill(n); await d.getByLabel("Email").fill(`${e}@example.com`); await d.getByLabel("Role").selectOption(r); await d.getByRole("button", { name: "Send invitation" }).click();
      await admin.getByText(`${e}@example.com`).waitFor();
    }
    await admin.shot("people");
    const [mgr, bala, sana, gita] = await Promise.all([join("meera@example.com", true), join("bala@example.com"), join("sana@example.com"), join("gita@example.com")]);
    await Promise.all([keys(mgr), keys(sana), keys(gita)]);
    say("everyone has joined");

    await mgr.press_("New project");
    await mgr.getByLabel("Project name").fill("House prices"); await mgr.getByLabel("Purpose").fill("Predict sale prices for the client");
    for (const [n, t] of [["Bala", "Bronze"], ["Sana", "Silver"], ["Gita", "Gold"]]) await mgr.getByRole("row", { name: new RegExp(n) }).getByLabel(t).check();
    await mgr.shot("new-project"); await mgr.press_("Create project"); await mgr.locator(".flow").waitFor();
    await mgr.getByRole("tab", { name: "Quality rules" }).click(); await mgr.getByLabel("Lowest quality score").fill("95"); await mgr.getByLabel("Fewest rows").fill("100");
    await mgr.getByLabel("Columns that must be there").fill("price"); await mgr.getByLabel("No duplicate rows").check(); await mgr.press_("Save rules"); await mgr.getByRole("button", { name: "Turn off" }).waitFor(); await mgr.shot("quality-rules");

    await bala.reload(); await bala.getByRole("link", { name: "House prices" }).click();
    await bala.press_("Bring in raw data"); await bala.getByLabel("Upload a CSV or Excel file").setInputFiles(csv());
    await bala.getByText("house_sales.csv").waitFor(); await bala.shot("bronze");
    say("raw data encrypted");

    await sana.reload(); await sana.waitForTimeout(500);
    await sana.locator(".side a").first().click();
    // reloading closes the keys, so the passphrase is needed again
    await sana.getByRole("link", { name: "House prices" }).click(); await sana.press_("Unlock");
    await sana.getByLabel("Passphrase").fill(PHRASE); await sana.press_("Open my keys");
    await sana.getByLabel("Key file").setInputFiles(await keyFile("sana@example.com", "house_sales")); await sana.locator(".work").waitFor();
    await sana.press_("Accept"); await sana.getByText("Accepted and signed").waitFor();
    await sana.getByText("Suggested fixes").waitFor(); await sana.locator(".data td").first().waitFor(); await sana.shot("silver-start");
    await sana.locator(".rules .badge.bad").first().waitFor(); await sana.press_("Save result"); await sana.locator("dialog").getByText("does not meet the project's quality rules").waitFor(); await sana.press_("Encrypt and save");
    await sana.locator(".toasts").getByText("Quality rules not met").waitFor(); await sana.shot("rules-stop-save"); await sana.keyboard.press("Escape"); await sana.locator("dialog").waitFor({ state: "detached" });
    say("quality rules stopped a bad save");
    say("silver unlocked");
    for (const f of ["Remove duplicate rows", "Remove duplicates"]) if (await sana.locator(".filters button", { hasText: f }).count()) { await sana.locator(".filters button", { hasText: f }).first().click(); break; }
    await sana.press_("Preview"); await sana.press_("Apply"); await sana.locator(".steps li").nth(1).waitFor();
    await sana.locator(".fix", { hasText: "in price far" }).getByRole("button", { name: "Look" }).click(); await sana.locator(".chart svg").first().waitFor(); await sana.locator(".chart").first().scrollIntoViewIfNeeded(); await sana.shot("filter-outliers"); await sana.locator("section.card").getByRole("button", { name: "Close" }).click();
    for (let i = 0; i < 9 && (await sana.getByRole("button", { name: "Fix", exact: true }).count()); i++) {
      const before = await sana.locator(".steps li").count(); await sana.press_("Fix");
      await sana.waitForFunction((n) => document.querySelectorAll(".steps li").length > n, before);
    }
    await sana.locator(".filters button", { hasText: /^Outliers|outliers/ }).first().click();
    await sana.locator("form .chips label", { hasText: "price" }).click(); await sana.locator("label.field", { hasText: /^What to do/ }).locator("select").selectOption("remove"); await sana.press_("Preview"); await sana.locator(".chart").first().waitFor(); await sana.shot("filter-preview", true);
    await sana.locator(".chart svg").last().hover(); await sana.shot("filter-hover");
    await sana.press_("Apply"); await sana.getByText("Quality score after each step").waitFor(); await sana.shot("silver-after-steps");
    say("filters applied");
    await sana.getByRole("tab", { name: "Explore" }).click(); await sana.locator(".pane:not([hidden]) .chart").waitFor(); await sana.press_("Keep this chart below");
    await sana.locator("label.field", { hasText: /^Chart/ }).locator("select").selectOption("scatter"); await sana.locator("label.field", { hasText: /^Of/ }).locator("select").selectOption("price"); await sana.waitForTimeout(600); await sana.press_("Keep this chart below");
    await sana.locator("label.field", { hasText: /^Chart/ }).locator("select").selectOption("box"); await sana.waitForTimeout(600); await sana.shot("explore");
    await sana.getByRole("tab", { name: "Notebook" }).click(); await sana.locator(".cm-content").first().waitFor();
    for (const v of ["1", "3"]) await sana.getByLabel("Insert a ready-made cell").selectOption(v);
    await sana.press_("Run all"); await sana.locator(".out img").nth(2).waitFor({ timeout: 60000 }); await sana.shot("notebook");
    await sana.locator(".out img").nth(2).scrollIntoViewIfNeeded(); await sana.shot("notebook-heatmap");
    await sana.locator(".cell").nth(1).scrollIntoViewIfNeeded(); await sana.locator(".out").first().getByRole("button", { name: "Chart" }).click(); await sana.shot("notebook-table-chart");
    say("notebook works");
    await sana.getByRole("tab", { name: "Clean" }).click(); await sana.locator(".rules").getByText("4 of 4 met").waitFor(); await sana.locator(".rules").scrollIntoViewIfNeeded(); await sana.shot("rules-met");
    sana.once("dialog", (d) => d.accept("Monthly clean")); await sana.press_("Save steps as recipe"); await sana.getByText("Recipe saved").waitFor();
    for (const [kind, name] of [["Business Ready", "Houses clean"], ["Gold Layer", "Houses for models"]]) {
      await sana.press_("Save result"); const d = sana.locator("dialog"); await d.getByText(kind, { exact: true }).click(); await d.getByLabel("Name").fill(name); await d.getByRole("button", { name: "Encrypt and save" }).click();
      if (await d.getByRole("button", { name: "Save anyway" }).isVisible({ timeout: 1000 }).catch(() => false)) await d.getByRole("button", { name: "Save anyway" }).click();
      await sana.locator(".side").waitFor(); await sana.getByText(name).first().waitFor();
      if (kind === "Business Ready") { await sana.goBack(); await sana.locator(".work").waitFor(); }
    }
    say("silver saved both results");

    await unlock(gita, "gita@example.com", "Houses for models");
    await gita.press_("Accept"); await gita.getByText("Accepted and signed").waitFor();
    await gita.getByRole("tab", { name: "Choose features" }).click(); await gita.getByLabel("Target column").selectOption("price"); await gita.press_("Suggest column sets"); await gita.getByText("Best score").waitFor({ timeout: 40000 });
    await gita.shot("gold-features"); await gita.getByRole("button", { name: "Use this set" }).first().scrollIntoViewIfNeeded(); await gita.shot("gold-sets");
    await gita.press_("Use this set"); await gita.locator("dialog").getByLabel("Name").fill("price_model_data"); await gita.shot("gold-save"); await gita.press_("Encrypt and save"); await gita.getByText("price_model_data").first().waitFor();
    await gita.getByRole("button", { name: "Export" }).first().click(); await gita.press_("Ask for approval"); await gita.getByText("Sent to your manager for approval").waitFor();
    say("gold finished");

    await mgr.reload(); await mgr.getByRole("tab", { name: "Approvals" }).click(); await mgr.press_("Approve"); await mgr.getByLabel("Passphrase").fill(PHRASE); await mgr.press_("Open my keys"); await mgr.getByText("Approved", { exact: true }).first().waitFor(); await mgr.shot("approvals");
    await gita.getByRole("tab", { name: "My exports" }).click(); const dl = gita.waitForEvent("download"); await gita.press_("Download"); const file = await (await dl).path();
    if (!fs.readFileSync(file, "utf8").split("\n")[0].includes("price")) throw new Error("The downloaded file is wrong");
    await mgr.getByRole("tab", { name: "Data trail" }).click(); await mgr.shot("data-trail");
    await mgr.getByRole("tab", { name: "Blockchain" }).click(); await mgr.waitForTimeout(3000); await mgr.press_("Check now"); await mgr.getByText("No changes found").waitFor(); await mgr.shot("blockchain");
    say("exported and verified");
    drop("incoming/january.csv", fs.readFileSync(csv()));
    await mgr.getByRole("tab", { name: "S3" }).click(); await mgr.getByLabel("Name").fill("Client files"); await mgr.getByLabel("Bucket").fill("client-files"); await mgr.getByLabel("Folder").fill("incoming/"); await mgr.press_("Connect"); await mgr.getByText("client-files/incoming/").waitFor();
    await mgr.press_("Edit"); await mgr.locator("dialog").getByLabel("Folder").fill("wrong/"); await mgr.press_("Save changes"); await mgr.getByText("client-files/wrong/").waitFor();
    mgr.once("dialog", (d) => d.accept()); await mgr.press_("Delete"); await mgr.getByText("None yet.").waitFor();
    await mgr.getByLabel("Name").fill("Client files"); await mgr.getByLabel("Bucket").fill("client-files"); await mgr.getByLabel("Folder").fill("incoming/"); await mgr.press_("Connect"); await mgr.getByText("client-files/incoming/").waitFor();
    await mgr.getByRole("tab", { name: "Imports" }).click(); await mgr.press_("New scheduled import"); const sd = mgr.locator("dialog");
    await sd.getByLabel("Name", { exact: true }).fill("Monthly sales"); await sd.getByLabel("Clean with this recipe").first().selectOption({ label: "Monthly clean" }); await mgr.shot("new-import"); await mgr.press_("Schedule"); await mgr.getByRole("heading", { name: "Monthly sales" }).waitFor();
    drop("incoming/february.csv", fs.readFileSync(csv())); await mgr.press_("Check now"); await mgr.getByRole("cell", { name: "february.csv" }).waitFor({ timeout: 30000 }); await mgr.shot("imports");
    if (await mgr.getByRole("cell", { name: "january.csv" }).count()) throw new Error("A file from before the schedule was imported");
    await unlock(sana, "sana@example.com", "february"); await sana.getByText("Monthly clean was applied").waitFor(); await sana.locator(".rules").getByText("4 of 4 met").waitFor(); await sana.shot("auto-cleaned");
    say("scheduled import cleaned");
    await bala.getByRole("link", { name: "Practice" }).click(); await bala.getByRole("heading", { name: "Practice", exact: true }).waitFor(); await bala.shot("practice");
    if ((await bala.locator("article").count()) !== 6) throw new Error("Every layer needs two examples");
    const example = (t) => bala.locator("article", { has: bala.getByRole("heading", { name: t, exact: true }) });
    await example("Messy house sales").getByRole("button", { name: "Start" }).click(); await bala.locator(".work").waitFor();
    const card = (t) => bala.locator("section.card", { has: bala.getByRole("heading", { name: new RegExp(t) }) });
    await card("Remove repeated rows").getByRole("button", { name: "Do it for me" }).click(); await bala.locator(".steps li").nth(1).click(); await bala.locator(".chart").first().waitFor();
    await bala.getByRole("tab", { name: "Experiments" }).click(); await card("Remove repeated rows").getByText("Done", { exact: false }).first().waitFor();
    await card("Pull extreme prices in").getByRole("button", { name: "Do it for me" }).click(); await bala.locator(".steps li").nth(2).click(); await bala.locator(".chart svg").first().waitFor(); await bala.shot("practice-result");
    await bala.getByRole("tab", { name: "Experiments" }).click(); await bala.getByText("2 of 8 experiments done").waitFor(); await bala.shot("practice-experiments");
    await card("order of steps matter").getByRole("button", { name: "Open Notebook" }).click(); await bala.press_("Run all"); await bala.locator(".out img").first().waitFor({ timeout: 60000 }); await bala.locator(".out img").first().scrollIntoViewIfNeeded(); await bala.shot("practice-notebook");
    const gaps = [...(await bala.locator(".out pre").first().innerText()).matchAll(/: +(\d+)/g)].map((m) => +m[1]);
    if (!(gaps[0] > gaps[1] * 1.05)) throw new Error(`The order experiment shows no difference: ${gaps}`);
    bala.once("dialog", (d) => d.accept()); await bala.press_("Finish"); await example("House prices").getByRole("button", { name: "Start" }).click();
    await card("Get column sets").getByRole("button", { name: "Open Choose features" }).click(); await bala.getByLabel("Target column").selectOption("price"); await bala.press_("Suggest column sets"); await bala.locator(".pane:not([hidden]) .notice.warn", { hasText: "registration_tax" }).waitFor(); await bala.getByText("Best score").waitFor({ timeout: 40000 }); await bala.shot("practice-gold");
    await bala.press_("Use this set"); await bala.getByText("Kept only the columns in this set").waitFor();
    say("practice works");
    await gita.goto(BASE + "/account"); await gita.getByLabel("Dark mode").check(); await gita.goBack(); await gita.goBack(); await gita.waitForTimeout(500);
    await sana.evaluate(() => { localStorage.setItem("theme", "dark"); }); await sana.goBack(); await sana.reload(); await sana.waitForTimeout(1500); await sana.shot("dark");
    await mgr.setViewportSize({ width: 390, height: 844 }); await mgr.goto(BASE); await mgr.locator(".flow").first().waitFor(); await mgr.shot("phone");
    if (await mgr.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)) errors.push("The phone layout scrolls sideways");
  } catch (e) {
    let i = 0;
    for (const c of browser.contexts()) for (const p of c.pages()) await p.screenshot({ path: path.join(SHOTS, `fail-${i++}.png`) }).catch(() => {});
    errors.push(e.stack);
  }
  s3.close(); s3.closeAllConnections(); await browser.close(); fs.rmSync(tmp, { recursive: true, force: true });
  if (errors.length) { console.error("FAILED\n" + [...new Set(errors)].join("\n")); process.exit(1); }
  say("PASSED");
})();
