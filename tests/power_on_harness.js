// Runs service.js of HA-Brew Messages against a simulated TV: its clocks, its REST API and its restarts of the
// service. Time is simulated: it moves on only when all requests are answered, so a slow computer does not
// change the result. Prints one JSON object {scenario: {...}}.
//   node power_on_harness.js <service.js> <empty directory>
const fs = require("fs");
const http = require("http");
const os = require("os");
const path = require("path");

const [file, dir] = process.argv.slice(2);
const HAVEN = "HavenHome1.Haven";
const NUVIO = "NuvioTV001.NuvioTV";

let clock = 0; // seconds
let timers = [];
global.setTimeout = (fn, ms, ...args) => { const timer = { at: clock + (ms || 0) / 1000, run: () => fn(...args) }; timers.push(timer); return timer; };
global.clearTimeout = (timer) => { timers = timers.filter((t) => t !== timer); };
let requests = 0;
const realRequest = http.request;
http.request = (...args) => {
  const req = realRequest(...args);
  requests += 1;
  req.once("close", () => { requests -= 1; });
  return req;
};
const turn = () => new Promise((done) => setImmediate(done));
async function settle() {
  for (let quiet = 0; quiet < 5; quiet = requests ? 0 : quiet + 1) await turn();
}
async function wait(seconds) {
  const end = clock + seconds;
  for (;;) {
    await settle();
    const next = timers.filter((t) => t.at <= end).sort((a, b) => a.at - b.at)[0];
    if (!next) break;
    timers = timers.filter((t) => t !== next);
    clock = Math.max(clock, next.at);
    next.run();
  }
  clock = end;
}

const tv = { boot: "b1", bootedAt: 0, slept: 0, frozen: 0, power: "on", running: new Set(), launches: [], refuse: 0, restOnly: false, playing: false, paused: false, frames: 0, shown: 0, lookedAt: 0 };
const awake = () => clock - tv.bootedAt + tv.extra; // CLOCK_MONOTONIC
tv.extra = 0;
os.uptime = () => awake() + tv.slept; // counts suspend as well
process.hrtime = () => { const t = awake(); return [Math.floor(t), Math.round((t % 1) * 1e9)]; };
global.webapis = { postPlainNotification: () => {} };
global.tizen = {
  application: {
    getAppInfo: (id) => ({ id, show: true }),
    getAppsContext(done) { setImmediate(() => done([...tv.running, "org.tizen.tv-viewer", "com.samsung.tv.cobalt-yt", "p2p-asm-UI", "tUb3Xq7Lm9.TubeService", "HaBrewMsg1.Service"].map((appId) => ({ appId })))); },
    launch(app, ok, failed) {
      if (tv.restOnly) throw Object.assign(new Error("not allowed"), { name: "SecurityError" });
      if (tv.refuse > 0) { tv.refuse -= 1; setImmediate(() => failed({ name: "NotFoundError", message: "not ready" })); return; }
      tv.launches.push(app); tv.running.add(app); setImmediate(ok);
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
  const configs = JSON.stringify([path.join(dir, "missing", "c.json"), path.join(dir, "flash", "c.json"), path.join(dir, "link", "c.json")]);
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
  tv.boot = id; tv.bootedAt = clock; tv.extra = uptime; tv.slept = 0; tv.running.clear();
  fs.rmSync(path.join(dir, "tmp"), { recursive: true, force: true }); fs.mkdirSync(path.join(dir, "tmp"));
}
const realRead = fs.readFileSync;
fs.readFileSync = (name, ...rest) => {
  if (String(name).endsWith("/boot_id")) return `${tv.boot}\n`;
  if (name === "/proc/interrupts") {
    const at = awake();
    if (tv.playing) tv.frames += (at - tv.lookedAt) * 60;
    if (tv.playing || tv.paused) tv.shown += (at - tv.lookedAt) * 50;
    tv.lookedAt = at;
    return [
      "           CPU0       CPU1       CPU2       CPU3       max   avg",
      ` 30: ${Math.round(tv.frames)} 7 0 1 GICv3 30 Level 10a0000.sdp_ovde0 [ 9000 4028ns]`,
      ` 31: ${Math.round(tv.shown)} 0 0 0 GICv3 31 Level sdp_dp_sysi [ 9000 1872ns]`,
      ` 32: ${Math.round(at * 100)} 0 0 0 GICv3 27 Level arch_timer [ 11556 2319ns]`,
      "ERR: 0", "",
    ].join("\n");
  }
  return realRead(name, ...rest);
};

const results = {};
async function scenario(name, run, keep = false) {
  tv.playing = tv.paused = false; tv.launches = []; if (!keep) tv.running.clear(); tv.refuse = 0; tv.restOnly = false; tv.power = "on";
  await run();
  results[name] = { launches: tv.launches, power_on: service ? (await call("GET", "/health")).power_on : null };
}

(async () => {
  fs.mkdirSync(path.join(dir, "tmp")); fs.mkdirSync(path.join(dir, "flash"));
  fs.symlinkSync(path.join(dir, "flash"), path.join(dir, "link")); // on the TV, too, two paths lead to one folder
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
  const back = { power_on_app: HAVEN, other_apps: [NUVIO], return_to_app: true };
  const open = async (app) => { tv.running.add(app); await wait(8); };
  await scenario("back: chosen", async () => { tv.running.add(NUVIO); await call("POST", "/config", back); await wait(10); });
  await scenario("back: app closed", async () => { await open("aaaaaaaaaa.Stremio"); tv.playing = true; await wait(20); tv.running.delete("aaaaaaaaaa.Stremio"); await wait(3); tv.playing = false; await wait(12); }, true);
  await scenario("back: app opened right after the chosen one", async () => { await open("aaaaaaaaaa.Tv"); tv.running.delete("aaaaaaaaaa.Tv"); await wait(5); while (tv.launches.length < 1) await wait(0.5); await open("ffffffffff.Stremio"); tv.running.delete("ffffffffff.Stremio"); await wait(12); }, true);
  await scenario("back: the app itself closed", async () => { tv.running.delete(HAVEN); await wait(15); }, true);
  await scenario("back: another app instead", async () => { await open("aaaaaaaaaa.Stremio"); tv.running.delete("aaaaaaaaaa.Stremio"); await wait(1); await open("bbbbbbbbbb.Tv"); await wait(10); }, true);
  await scenario("back: background app stopped", async () => { tv.running.delete(NUVIO); await wait(15); }, true);
  await scenario("back: something plays", async () => { await open("cccccccccc.Old"); tv.playing = true; tv.running.delete("cccccccccc.Old"); await wait(25); }, true);
  await scenario("back: service restarted meanwhile", async () => { await open("dddddddddd.App"); stopService(); await wait(10); startService(); await wait(5); tv.running.delete("dddddddddd.App"); await wait(12); }, true);
  const youtube = async (open) => { await call("POST", "/youtube", { open }); await wait(10); };
  await scenario("back: YouTube", async () => { await youtube(true); await youtube(false); }, true);
  await scenario("back: YouTube, service restarted meanwhile", async () => { await youtube(true); stopService(); await wait(5); startService(); await wait(10); await youtube(false); }, true);
  await scenario("back: YouTube still open", async () => { await youtube(true); stopService(); await wait(5); startService(); await wait(20); }, true);
  const front = (app) => call("POST", "/front", { app });
  const asleep = async (seconds) => { tv.power = "standby"; await wait(10); tv.power = "on"; await wait(seconds); };
  await scenario("back: from the background", async () => { tv.running.add(NUVIO); await asleep(12); await front(NUVIO); await wait(8); tv.running.delete(NUVIO); await wait(12); });
  await scenario("back: from the background at once", async () => { tv.running.add(NUVIO); await asleep(0); while (tv.launches.length < 1) await wait(0.25); await front(NUVIO); await wait(12); tv.running.delete(NUVIO); await wait(12); });
  await scenario("back: from the background, service restarted meanwhile", async () => { tv.running.add(NUVIO); await asleep(12); await front(NUVIO); await wait(8); stopService(); await wait(10); startService(); await wait(5); tv.running.delete(NUVIO); await wait(12); });
  await scenario("back: from the background, not told", async () => { tv.running.add(NUVIO); await asleep(12); tv.running.delete(NUVIO); await wait(12); });
  await scenario("back: from the background, then another app", async () => { tv.running.add(NUVIO); await asleep(12); await front(NUVIO); await wait(8); await open("gggggggggg.App"); tv.running.delete(NUVIO); await wait(12); });
  await scenario("back: told about a closed app", async () => { await asleep(12); await front("hhhhhhhhhh.Gone"); await wait(12); });
  const left = (app) => { tv.running.delete(app); return call("POST", "/front", { app, closed: true }); };
  const quick = async () => { tv.running.add(NUVIO); await asleep(0); while (tv.launches.length < 1) await wait(0.25); await front(NUVIO); await wait(0.5); };
  await scenario("back: left before the first look", async () => { await quick(); await left(NUVIO); await wait(15); });
  await scenario("back: left before the first look, not told", async () => { await quick(); tv.running.delete(NUVIO); await wait(15); });
  await scenario("back: left before the first look, ends slowly", async () => { await quick(); await call("POST", "/front", { app: NUVIO, closed: true }); await wait(6); tv.running.delete(NUVIO); await wait(12); });
  await scenario("back: left, another app opened", async () => { await asleep(12); await open(NUVIO); await left(NUVIO); await wait(1); await open("iiiiiiiiii.App"); await wait(12); });
  await scenario("back: left and told", async () => { await asleep(12); await open(NUVIO); await left(NUVIO); await wait(20); });
  await scenario("back: told, but still runs", async () => { await asleep(12); await open(NUVIO); await call("POST", "/front", { app: NUVIO, closed: true }); await wait(25); });
  await scenario("playing", async () => { tv.playing = true; await wait(6); }, true);
  await scenario("paused", async () => { tv.paused = true; await wait(6); }, true);
  await scenario("no video", async () => { await wait(6); }, true);
  await scenario("back: standby", async () => { await open("eeeeeeeeee.App"); tv.power = "standby"; await wait(10); tv.running.clear(); tv.power = "on"; await wait(20); }, true);
  await scenario("back: started", async () => { stopService(); reboot(60, "b6"); startService(); await wait(20); });
  await scenario("nothing chosen", async () => { await call("POST", "/config", { power_on_app: null, other_apps: [] }); tv.power = "standby"; await wait(25); tv.power = "on"; await wait(25); });
  process.stdout.write(JSON.stringify(results), () => process.exit(0)); // a pipe takes 64 kB at once
})().catch((err) => { console.error(err); process.exit(1); });
