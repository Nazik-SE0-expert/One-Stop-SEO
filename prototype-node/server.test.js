const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { validatePublicUrl, ipv4Public, ipv6Public, inspectPage, addAltToImage, xmlLocations, normalizePageUrl, allowedByRobots, startAuditJob, waitForAuditJob } = require("./server");

test("rejects loopback, private, link-local, and reserved IPv4 addresses", () => {
  for (const ip of ["127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.1.4", "169.254.2.1", "100.64.0.1", "224.0.0.1"]) assert.equal(ipv4Public(ip), false, ip);
  assert.equal(ipv4Public("8.8.8.8"), true);
});

test("rejects local or non-web protocols before any crawl", async () => {
  await assert.rejects(validatePublicUrl("http://127.0.0.1/"), /private or reserved/);
  await assert.rejects(validatePublicUrl("file:///C:/secret"), /Only HTTP and HTTPS/);
  await assert.rejects(validatePublicUrl("http://example.local/"), /Private and local/);
});

test("blocks private IPv6 address classes", () => {
  for (const ip of ["::1", "fc00::1", "fd00::1", "fe80::1", "ff02::1", "::ffff:127.0.0.1"]) assert.equal(ipv6Public(ip), false, ip);
  assert.equal(ipv6Public("2606:4700:4700::1111"), true);
});

test("audits returned HTML and reports evidence-backed review items", () => {
  const page = { url: "https://example.test/path", headers: {}, redirects: [{ status: 200, url: "https://example.test/path" }], html: "<html lang='en'><head><title>Sample</title><meta name='description' content='A description'><link rel='canonical' href='https://example.test/path'></head><body><h1>Hello</h1><img src='/hero.png' alt='Hero'><p>Visible copy</p></body></html>" };
  const result = inspectPage(page);
  assert.equal(result.title, "Sample");
  assert.equal(result.description, "A description");
  assert.equal(result.h1Count, 1);
  assert.equal(result.missingAltCount, 0);
  assert.ok(result.issues.some((item) => item.code === "short-content"));
  assert.ok(result.issues.some((item) => item.code === "no-jsonld-schema"));
  assert.equal(result.checks.length, 13);
});

test("ignores decorative and explicitly empty-alt images but finds missing alt attributes", () => {
  const page = { url: "https://example.test/", headers: {}, redirects: [], html: '<html lang="en"><head><title>A descriptive example page title</title><meta name="description" content="A long descriptive page summary that is intended to be more than seventy characters for this test and contains useful context."><link rel="canonical" href="https://example.test/"><meta name="viewport" content="width=device-width"></head><body><h1>Page heading</h1><img src="/decorative.png" alt=""><img src="/tracking.gif" width="1" height="1"><img src="/meaningful.png"></body></html>' };
  const result = inspectPage(page);
  assert.equal(result.imageCount, 3);
  assert.equal(result.meaningfulImageCount, 1);
  assert.equal(result.emptyAltCount, 1);
  assert.equal(result.missingAltCount, 1);
  assert.equal(result.issues.filter((item) => item.code === "missing-alt").length, 1);
});

test("parses URLs from sitemap indexes and URL sets and normalizes tracking parameters only", () => {
  const index = '<sitemapindex><sitemap><loc>https://example.test/a.xml</loc></sitemap><sitemap><loc>https://example.test/b.xml</loc></sitemap></sitemapindex>';
  const set = '<urlset><url><loc>https://example.test/page?x=1&amp;y=two</loc></url><url><loc>https://example.test/other</loc></url></urlset>';
  assert.deepEqual(xmlLocations(index, "sitemap"), ["https://example.test/a.xml", "https://example.test/b.xml"]);
  assert.deepEqual(xmlLocations(set, "url"), ["https://example.test/page?x=1&y=two", "https://example.test/other"]);
  assert.equal(normalizePageUrl("https://example.test/page?x=1&utm_source=mail#top", "https://example.test"), "https://example.test/page?x=1");
});

test("respects robots wildcard patterns and the most specific allow rule", () => {
  const rules = [{ path: "/private/", allow: false }, { path: "/private/public/", allow: true }, { path: "/search?preview=*", allow: false }, { path: "/exact$", allow: false }];
  assert.equal(allowedByRobots("/private/secret", rules), false);
  assert.equal(allowedByRobots("/private/public/page", rules), true);
  assert.equal(allowedByRobots("/search?preview=1", rules), false);
  assert.equal(allowedByRobots("/exact", rules), false);
  assert.equal(allowedByRobots("/exact/more", rules), true);
});

test("adds alt text only to the specified image that is missing it", () => {
  const html = '<p><img src="a.png" alt="already"><img src="b.png"></p>';
  const result = addAltToImage(html, 1, "A photo of a tree & sky");
  assert.match(result, /src="a\.png" alt="already"/);
  assert.match(result, /src="b\.png" alt="A photo of a tree &amp; sky"/);
  assert.equal(addAltToImage(html, 0, "new"), null);
});

test("matches a WordPress image by its observed public URL before editing", () => {
  const html = '<img src="/first.png"><img src="/second.png">';
  const result = addAltToImage(html, 0, "Second image", "https://example.test/second.png", "https://example.test/page");
  assert.match(result, /first\.png"\s*>/);
  assert.match(result, /second\.png" alt="Second image"/);
});

test("asynchronous audit jobs surface progress and reject unsafe local targets", async () => {
  const job = startAuditJob({ url: "http://127.0.0.1/", crawlLimit: 10 });
  assert.equal(job.status, "running");
  assert.ok(job.progress.stage);
  const completed = await waitForAuditJob(job.id);
  assert.equal(completed.status, "failed");
  assert.match(completed.error, /private or reserved/);
  assert.ok(completed.progress.stage);
});

test("audit page inline JavaScript parses", () => {
  const html = fs.readFileSync(require.resolve("./seo-audit.html"), "utf8");
  const script = /<script>([\s\S]*?)<\/script>/.exec(html)?.[1];
  assert.ok(script, "inline page script exists");
  assert.doesNotThrow(() => new vm.Script(script));
});
