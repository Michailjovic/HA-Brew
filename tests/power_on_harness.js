// Runs service.js of HA-Brew Messages against a simulated TV: its clocks, its REST API and its restarts of the
// service. Time runs 50 times faster. Prints one JSON object {scenario: {...}}.
//   node power_on_harness.js <service.js> <empty directory>
const fs = require("fs");
const http = require("http");
const os = require("os");
const path = require("path");

const [file, dir] = process.argv.slice(2);
const SPEED = 50;
const HAVEN = "haven.Haven";
const NUVIO = "NuvioTV001.NuvioTV";
const realSetTimeout = global.setTimeout;
const wait = (seconds) => new Promise((done) => realSetTimeout(done, (seconds * 1000) / SPEED));
const realHrtime = process.hrtime.bind(process);
const origin = realHrtime();
const real = () => { const [s, n] = realHrtime(origin); return s + n / 1e9; };

const tv = { boot: "b1", bootedAt: 0, slept: 0, frozen: 0, power: "on", running: new Set(), launches: [], refuse: 0, restOnly: false };
const awake = () => (real() - tv.bootedAt) * SPEED + tv.extra; // CLOCK_MONOTONIC
tv.extra = 0;
os.uptime = () => awake() + tv.slept; // counts suspend as well
process.hrtime = () => { const t = awake(); return [Math.floor(t), Math.round((t % 1) * 1e9)]; };
global.setTimeout = (fn, ms, ...args) => realSetTimeout(fn, ms / SPEED, ...args);
global.webapis = { postPlainNotification: () => {} };
global.tizen = {
  application: {
    launch(app, ok, failed) {
      if (tv.restOnly) throw Object.assign(new Error("not allowed"), { name: "SecurityError" });
      if (tv.refuse > 0) { tv.refuse -= 1; realSetTimeout(() => failed({ name: "NotFoundError", message: "not ready" }), 1); return; }
      tv.launches.push(app); tv.running.add(app); realSetTimeout(ok, 1);
    },
  },
};
const rest = http.createServer((req, res) => {
  const app = req.url.split("/applications/")[1];
  if (tv.power === null) return req.socket.destroy();
  if (req.method === "POST") {
    if (tv.refuse > 0) { tv.refuse -= 1; res.writeHead(500); return res.end(); }
    tv.launches.push(`rest:${app}`); tv.running.add(app); return res.end("{}");
  }
  res.end(JSON.stringify(app ? { id: app, running: tv.running.has(app), visible: false } : { device: { PowerState: tv.power } }));
});

let service = null;
let number = 0;
let ports;
function startService() {
  const states = JSON.stringify([path.join(dir, "tmp", "look.json"), path.join(dir, "flash", "look.json")]);
  const configs = JSON.stringify([path.join(dir, "missing", "c.json"), path.join(dir, "flash", "c.json")]);
  let code = fs.readFileSync(file, "utf8");
  const swap = (from, to) => { if (!code.includes(from)) throw new Error(`not in service.js: ${from}`); code = code.replace(from, to); };
  swap("PORT = 8195", `PORT = ${ports.service}`);
  swap("rest: 8001", `rest: ${ports.rest}`);
  code = code.replace(/states: \[[^\]]*\]/, `states: ${states}`).replace(/configs: \[[^\]]*\]/, `configs: ${configs}`);
  const copy = path.join(dir, `service${(number += 1)}.js`);
  fs.writeFileSync(copy, code);
  service = require(copy);
  service.onStart();
}
const stopService = () => { if (service) service.onStop(); service = null; };
function call(method, url, body) {
  return new Promise((done, failed) => {
    const req = http.request({ host: "127.0.0.1", port: ports.service, path: url, method, agent: false, headers: { "X-HA-Brew-Token": "t" } }, (res) => {
      let text = ""; res.on("data", (c) => (text += c)); res.on("end", () => done(JSON.parse(text)));
    });
    req.on("error", failed); req.end(body && JSON.stringify(body));
  });
}
const suspend = (seconds) => { tv.slept += seconds; };
function reboot(uptime, id) {
  tv.boot = id; tv.bootedAt = real(); tv.extra = uptime; tv.slept = 0; tv.running.clear();
  fs.rmSync(path.join(dir, "tmp"), { recursive: true, force: true }); fs.mkdirSync(path.join(dir, "tmp"));
}
const realRead = fs.readFileSync;
fs.readFileSync = (name, ...rest) => (String(name).endsWith("/boot_id") ? `${tv.boot}\n` : realRead(name, ...rest));

const results = {};
async function scenario(name, run) {
  tv.launches = []; tv.running.clear(); tv.refuse = 0; tv.restOnly = false; tv.power = "on";
  await run();
  results[name] = { launches: tv.launches, power_on: service ? (await call("GET", "/health")).power_on : null };
}

(async () => {
  fs.mkdirSync(path.join(dir, "tmp")); fs.mkdirSync(path.join(dir, "flash"));
  await new Promise((done) => rest.listen(0, "127.0.0.1", done));
  const probe = http.createServer(); await new Promise((done) => probe.listen(0, "127.0.0.1", done));
  ports = { rest: rest.address().port, service: probe.address().port }; await new Promise((done) => probe.close(done));

  tv.extra = 5000;
  startService(); await wait(5);
  await scenario("chosen while watching", async () => { await call("POST", "/config", { power_on_app: HAVEN, other_apps: [NUVIO, "../x"] }); await wait(20); });
  await scenario("restarted while watching", async () => { stopService(); await wait(40); startService(); await wait(20); });
  await scenario("standby", async () => { tv.power = "standby"; await wait(30); tv.power = "on"; await wait(15); });
  await scenario("standby without the API", async () => { tv.power = null; await wait(30); tv.power = "on"; await wait(15); });
  await scenario("suspended", async () => { tv.power = null; await wait(3); suspend(3600); await wait(6); tv.power = "on"; await wait(15); });
  await scenario("suspended, service restarted", async () => { stopService(); await wait(5); suspend(600); await wait(10); startService(); await wait(15); });
  await scenario("standby, service restarted", async () => { tv.power = "standby"; await wait(10); stopService(); await wait(20); tv.power = "on"; startService(); await wait(15); });
  await scenario("standby, service back much later", async () => { tv.power = "standby"; await wait(10); stopService(); tv.power = "on"; await wait(200); startService(); await wait(15); });
  await scenario("started", async () => { stopService(); reboot(25, "b2"); tv.power = null; startService(); await wait(10); tv.power = "on"; await wait(15); });
  await scenario("started slowly", async () => { stopService(); reboot(95, "b3"); startService(); await wait(15); });
  await scenario("started slowly, app open", async () => { stopService(); reboot(95, "b4"); tv.running.add(NUVIO); startService(); await wait(15); });
  await scenario("service first run late", async () => { stopService(); reboot(900, "b5"); startService(); await wait(15); });
  await scenario("refused at first", async () => { tv.refuse = 3; tv.power = "standby"; await wait(10); tv.power = "on"; await wait(40); });
  await scenario("only the API may open apps", async () => { tv.restOnly = true; tv.power = "standby"; await wait(10); tv.power = "on"; await wait(20); });
  await scenario("never opens", async () => { tv.refuse = 99; tv.power = "standby"; await wait(10); tv.power = "on"; await wait(70); });
  await scenario("turned off again", async () => { tv.refuse = 99; tv.power = "standby"; await wait(10); tv.power = "on"; await wait(8); tv.power = "standby"; await wait(12); });
  await scenario("nothing chosen", async () => { await call("POST", "/config", { power_on_app: null, other_apps: [] }); tv.power = "standby"; await wait(25); tv.power = "on"; await wait(25); });
  console.log(JSON.stringify(results));
  process.exit(0);
})().catch((err) => { console.error(err); process.exit(1); });
