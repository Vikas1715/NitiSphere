// End-to-end smoke test against a running backend (AUTH_MODE=dev, AI_MOCK_MODE=true) and the Vite dev server.
// Usage: BASE_URL=http://localhost:5173 node e2e/smoke.cjs   (requires Playwright + Chromium; screenshots go to SHOTS_DIR)
const { chromium } = require("playwright");
const fs = require("node:fs");

const BASE = process.env.BASE_URL || "http://localhost:5173";
const SHOTS = process.env.SHOTS_DIR || "./e2e-shots";
fs.mkdirSync(SHOTS, { recursive: true });
const results = [];
const check = (name, ok, detail = "") => { results.push({ name, ok, detail }); console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? "  - " + detail : ""}`); };
(async () => {
const browser = await chromium.launch();

async function login(email, name) {
  const ctx = await browser.newContext({ viewport: { width: 1360, height: 860 } });
  const page = await ctx.newPage();
  const errors = []; page.on("pageerror", (e) => errors.push(String(e))); page.on("console", (m) => m.type() === "error" && !/favicon|401|404|409|422/.test(m.text()) && errors.push(m.text()));
  await page.goto(BASE + "/login", { waitUntil: "networkidle" });
  await page.getByLabel(/email/i).first().fill(email);
  const nm = page.getByLabel(/full name/i); if (await nm.count()) await nm.fill(name);
  await page.getByRole("button", { name: /log in|sign in|continue/i }).first().click();
  await page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 15000 });
  await page.goto(BASE + "/settings");
  await page.getByLabel("Full name").fill(name);
  await page.getByRole("button", { name: "Save profile" }).click();
  await page.getByText("Profile saved.").waitFor();
  await page.goto(BASE + "/");
  return { ctx, page, errors };
}
const shot = (page, n) => page.screenshot({ path: `${SHOTS}/${n}.png`, fullPage: true });

try {
  // --- owner
  const A = await login("anita@example.com", "Anita Rao");
  let p = A.page;
  await p.getByRole("heading", { name: /welcome back/i }).waitFor();
  check("Dashboard renders with brand logo", (await p.locator('img[alt^="NitiSphere"]').count()) > 0);
  await shot(p, "01-dashboard-empty");
  // second user exists
  const B = await login("bhaskar@example.com", "Bhaskar Iyer");
  // create project
  await p.goto(BASE + "/projects/new");
  await p.getByLabel(/project name|title/i).first().fill("Plastic packaging rules");
  await p.getByLabel(/sector/i).first().selectOption({ index: 1 });
  await p.getByLabel(/policy \/ regulatory issue/i).first().fill("Single-use plastic packaging creates litter and disposal costs for municipalities.");
  await p.getByRole("button", { name: /create project/i }).click();
  await p.waitForURL(/\/projects\/[0-9a-f-]+/);
  const pid = p.url().match(/projects\/([0-9a-f-]+)/)[1];
  check("Project created", !!pid);
  // upload doc
  await p.getByRole("tab", { name: "Documents" }).click();
  fs.writeFileSync("/tmp/e2e_doc.txt", "Plastic waste in cities rose 12% in 2023 (Table 2, page 4). Municipal disposal cost is INR 4,500 per tonne. A ban on carry bags was piloted in three states in 2022.");
  await p.locator('input[type=file]').setInputFiles("/tmp/e2e_doc.txt");
  await p.getByText(/extracted/i).first().waitFor({ timeout: 20000 });
  check("Document uploaded and extracted via job queue", true);
  // invite via team tab -> add Bhaskar as reviewer by email
  await p.getByRole("tab", { name: "Team" }).click();
  await p.getByRole("button", { name: /add someone who already has an account/i }).click();
  await p.getByLabel("Email address").fill("bhaskar@example.com");
  await p.getByLabel("Role", { exact: true }).selectOption("reviewer");
  await p.getByRole("button", { name: /add member/i }).click();
  await p.getByText("Bhaskar Iyer").first().waitFor();
  check("Member added; name shown (not just email)", true);
  await shot(p, "02-team");
  // invitation flow (email not configured -> honest status + link)
  await p.getByRole("button", { name: /invite by email instead/i }).click();
  await p.getByLabel("Email address").fill("newcomer@example.com");
  await p.getByRole("button", { name: /send invitation/i }).click();
  await p.getByText(/Share this link with newcomer@example.com/).waitFor();
  check("Invitation without SMTP reports 'not sent' and shows link (no fake success)", (await p.getByText(/Email not sent/i).count()) > 0);
  // run all six
  await p.getByRole("tab", { name: "Overview" }).click();
  await p.getByRole("button", { name: /run all six stages/i }).click();
  await p.getByText(/6 produced|6\/6 produced/).first().waitFor({ timeout: 60000 });
  check("Six stages produced by background job", true);
  await shot(p, "03-overview-progress");
  // stage + mention
  await p.getByRole("tab", { name: "RIA stages" }).click();
  await p.getByRole("button", { name: /Rationale/ }).first().click();
  const box = p.getByLabel("New comment");
  await box.fill("Please verify the statistics @Bhas");
  await p.getByRole("option", { name: /Bhaskar Iyer/ }).waitFor();
  check("@mention autocomplete lists team member", true);
  await p.keyboard.press("Enter");
  await p.getByRole("button", { name: "Post comment" }).click();
  await p.locator(".mention", { hasText: "@Bhaskar Iyer" }).waitFor();
  check("Mention saved and rendered as structured mention", true);
  await shot(p, "04-stage-comment");
  // request review
  await p.getByRole("button", { name: "Request review" }).click();
  await p.getByRole("dialog", { name: "Request review" }).getByRole("button", { name: "Request review" }).click();
  await p.getByText(/Review requested from 1 reviewer/).waitFor();
  check("Request review notifies reviewer", true);

  // --- reviewer sees notifications
  p = B.page; await p.goto(BASE + "/");
  await p.getByRole("button", { name: /Notifications, \d+ unread/ }).waitFor({ timeout: 15000 });
  check("Reviewer sees unread badge on bell", true);
  await p.getByRole("button", { name: /Notifications, \d+ unread/ }).click();
  await shot(p, "05-bell");
  await p.getByRole("link", { name: /view all notifications/i }).click();
  await p.getByText(/mentioned you/).first().waitFor();
  await p.getByText(/asked you to review/).first().waitFor();
  check("Notification centre lists mention and review request", true);
  await p.getByRole("button", { name: "Mentions", exact: true }).click();
  await p.waitForFunction(() => !document.body.innerText.includes("asked you to review"), null, { timeout: 8000 }).catch(() => {});
  check("Category filter works", (await p.getByText(/asked you to review/).count()) === 0);
  await shot(p, "06-notification-centre");
  await p.getByText(/mentioned you/).first().click();
  await p.waitForURL(/tab=stages/);
  check("Clicking a mention opens the stage", true);
  // approve
  await p.getByRole("button", { name: "Approve", exact: true }).click();
  await p.getByText(/Rationale approved/).waitFor();
  check("Reviewer approves a stage", true);
  await shot(p, "07-stage-approved");
  // owner gets approval notification; activity timeline
  p = A.page; await p.goto(`${BASE}/projects/${pid}?tab=activity`);
  await p.getByText(/approved the Rationale stage/i).first().waitFor();
  const txt = await p.locator("main").innerText();
  check("Activity shows readable text (no raw action codes)", !/\b[a-z]+\.[a-z_]+\b/.test(txt.replace(/\S+@\S+/g, "").replace(/\d+\.\d+/g, "")), "");
  await shot(p, "08-activity");
  // tasks
  await p.getByRole("tab", { name: "Tasks" }).click();
  await p.getByRole("button", { name: /new task/i }).click();
  await p.getByLabel("Title").fill("Check Table 2");
  await p.getByLabel("Assign to").selectOption({ label: "Bhaskar Iyer" });
  await p.getByRole("button", { name: "Create task" }).click();
  await p.getByText("Check Table 2").waitFor();
  check("Task created and assigned", true);
  // avatar upload
  await p.goto(BASE + "/settings");
  await p.locator('input[type=file]').setInputFiles(require("node:path").join(__dirname, "avatar-sample.png"));
  await p.getByRole("dialog", { name: "Adjust your picture" }).getByRole("button", { name: "Save picture" }).click();
  await p.getByText(/Profile picture updated/).waitFor();
  check("Avatar upload + crop works", (await p.getByRole("button", { name: "Remove" }).count()) > 0);
  await shot(p, "09-settings");
  // notification prefs
  await p.getByRole("tab", { name: /notification preferences/i }).click();
  await p.getByLabel("Task assignments, in the app").uncheck().catch(() => {});
  await p.getByRole("button", { name: "Save preferences" }).click();
  await p.getByText(/preferences saved/i).waitFor();
  check("Notification preferences save", true);
  await shot(p, "10-preferences");
  // search
  await p.getByLabel("Global search").fill("plastic");
  await p.getByRole("option").first().waitFor();
  check("Global search returns the project", true);
  // help
  await p.getByRole("link", { name: "Help Centre" }).first().click();
  await p.getByRole("heading", { name: /how can we help/i }).waitFor();
  const cards = await p.locator('main button[class*=topic]').count();
  check("Help Centre lists 29 articles", cards === 29, `found ${cards}`);
  await p.getByLabel("Search help articles").fill("mention");
  check("Help search filters", (await p.locator('main button[class*=topic]').count()) < 29);
  await shot(p, "11-help");
  // mobile
  const m = await browser.newContext({ viewport: { width: 390, height: 800 } }); const mp = await m.newPage();
  await mp.goto(BASE + "/login"); await mp.getByLabel(/email/i).first().fill("anita@example.com"); await mp.getByRole("button", { name: /log in|sign in|continue/i }).first().click();
  await mp.waitForURL((u) => !u.pathname.startsWith("/login")); await mp.getByRole("heading", { name: /welcome back/i }).waitFor();
  const overflow = await mp.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 2);
  check("Mobile: no horizontal page overflow on dashboard", !overflow);
  await shot(mp, "12-mobile-dashboard");
  check("No uncaught page errors", A.errors.length + B.errors.length === 0, [...A.errors, ...B.errors].slice(0, 3).join(" | "));
} catch (e) {
  check("Flow aborted", false, String(e).split("\n").slice(0, 3).join(" | "));
} finally {
  await browser.close();
  const failed = results.filter((r) => !r.ok).length;
  console.log(`\n${results.length - failed}/${results.length} checks passed`);
  process.exit(failed ? 1 : 0);
}

})();
