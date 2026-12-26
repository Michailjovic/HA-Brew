/*
 * HA-Brew Messages, the part that runs in the background (Node.js on the TV). It
 *   - shows messages from Home Assistant in the TV's own notification banner, over whatever is on screen,
 *   - opens an app when the TV turns on, if one is chosen in HA-Brew, and if wanted also when another app closes.
 * It only listens and asks the TV itself (127.0.0.1); it never contacts anybody else.
 *
 *   GET  /health                                           is it running (no message texts)
 *   POST /notify  {id, title, message, duration}           needs the header X-HA-Brew-Token
 *   POST /config  {power_on_app, other_apps, return_to_app}  needs the header X-HA-Brew-Token
 *   GET  /debug                                            beta only: running apps, activity of the video decoder
 *
 * ES5, no dependencies. The token is written into the package when HA-Brew installs it.
 */
"use strict";

var fs = require("fs");
var http = require("http");
var os = require("os");

var PORT = 8195;
var TOKEN = "__HABREW_TOKEN__";
var VERSION = "__HABREW_VERSION__";
var MAX_BODY = 16384;
var APP_ID = /^[A-Za-z0-9._-]{1,120}$/;

var started = new Date().toISOString();

// ---------------------------------------------------------------------------------------------- messages

var last = null; // {at, error} of the last message
var count = 0;
var seen = []; // ids of the last messages; Home Assistant sends one again when it did not get an answer

function show(data) {
  var id = data.id ? String(data.id) : "";
  if (id && seen.indexOf(id) >= 0) return;
  var title = String(data.title || "Home Assistant");
  var message = String(data.message || "");
  var duration = Math.max(3, Math.min(60, Number(data.duration) || 10));
  webapis.postPlainNotification(title, message, duration);
  count += 1;
  if (id) seen = seen.concat(id).slice(-20);
}

function notify(data) {
  var error = null;
  try {
    show(data);
  } catch (err) {
    error = text(err);
  }
  last = { at: new Date().toISOString(), error: error };
  return error;
}

function text(err) {
  return String((err && err.message) || err);
}

// ------------------------------------------------------------------------------- an app when the TV turns on
//
// The TV also stops and restarts this service while somebody watches (it needs the memory), so "the service
// has just started" does not mean "the TV has just been turned on". An app is opened only on evidence:
//   boot     the system has just started and this is the first run of the service since then
//   sleep    the system was suspended: the clock that counts sleep ran ahead of the one that does not
//   standby  the TV itself said "standby" before it said "on"
// and only shortly after it. Otherwise nothing happens; /health says why.

var CFG = {
  rest: 8001, // the TV's own API
  poll: 2000,
  backPoll: 1500, // while watching for closed apps
  settle: 3, // seconds after an app closed in which another one may still open
  fade: 6, // seconds the video of a closed app may take to stop
  decoding: 10, // interrupts of the video decoder per second that count as "something is playing"
  interrupts: "/proc/interrupts",
  idlePoll: 10000, // no app chosen
  slept: 10, // seconds of suspend that count as "the TV was off"
  boot: 300, // seconds after the start of the system in which a first run counts as "boot"
  fresh: 90, // seconds awake since the last look; more = too late, somebody may be watching
  early: 75, // seconds after the start of the system in which nobody can have opened an app yet
  retry: 3000,
  tries: 10,
  check: 1500,
  // the last look; /tmp is memory, the others are flash and are written only now and then
  states: [
    "/tmp/habrew-messages.json",
    "/home/owner/apps_rw/HaBrewMsg1/data/habrew-look.json",
    "/opt/usr/home/owner/apps_rw/HaBrewMsg1/data/habrew-look.json",
    "/home/owner/share/habrew-look.json"
  ],
  flash: 60, // seconds between writes to flash
  configs: [
    "/home/owner/apps_rw/HaBrewMsg1/data/habrew-messages.json",
    "/opt/usr/home/owner/apps_rw/HaBrewMsg1/data/habrew-messages.json",
    "/home/owner/share/habrew-messages.json"
  ]
};

var config = { app: null, others: [], back: false };
var configFile = null; // where the choice is kept, null = nowhere (lost when the service restarts)
var stateFile = null; // where the last look is kept, null = nowhere
var written = null; // the last look written there
var previous = null; // the last look: {boot, up, mono, armed}
var armed = null; // why the app is about to be opened
var power = null; // "on", "standby", null = the TV's API does not answer
var opening = false;
var result = null; // what happened the last time
var events = [];
var timer = null;
var stopped = true;

function log(message) {
  events = events.concat(new Date().toISOString() + " " + message).slice(-60);
}

function read(file) {
  try {
    var data = JSON.parse(fs.readFileSync(file, "utf8"));
    return data && typeof data === "object" ? data : null;
  } catch (err) {
    return null;
  }
}

// Written next to the file and renamed, so that a power cut cannot leave half of it.
function write(file, data) {
  try {
    var handle = fs.openSync(file + ".tmp", "w");
    try {
      fs.writeSync(handle, JSON.stringify(data));
      if (file.indexOf("/tmp/") !== 0) fs.fsyncSync(handle);
    } finally {
      fs.closeSync(handle);
    }
    fs.renameSync(file + ".tmp", file);
    return true;
  } catch (err) {
    return false;
  }
}

function clean(data) {
  var others = [];
  if (data && Array.isArray(data.others)) {
    others = data.others.filter(function (id) { return typeof id === "string" && APP_ID.test(id); });
  }
  return {
    app: data && typeof data.app === "string" && APP_ID.test(data.app) ? data.app : null,
    others: others,
    back: !!data && data.back === true
  };
}

function loadConfig() {
  var newest = null;
  for (var i = 0; i < CFG.configs.length; i++) {
    var data = read(CFG.configs[i]);
    if (!data || (newest && !((data.at || 0) > (newest.at || 0)))) continue;
    newest = data;
    configFile = CFG.configs[i];
  }
  config = clean(newest);
  log(newest ? "settings read from " + configFile : "no settings stored");
}

function saveConfig(data) {
  config = clean({ app: data.power_on_app, others: data.other_apps, back: data.return_to_app });
  armed = null; // choosing an app must not open it
  configFile = null;
  var stored = { app: config.app, others: config.others, back: config.back, at: Date.now() };
  for (var i = 0; i < CFG.configs.length && !configFile; i++) {
    // read it back; never delete at the other places: on the TV two of the paths lead to the same file
    if (write(CFG.configs[i], stored) && (read(CFG.configs[i]) || {}).at === stored.at) configFile = CFG.configs[i];
  }
  if (!config.back) forgetApps();
  log("app to open: " + (config.app || "none") + (config.back ? ", also when another app closes" : "") + (configFile ? "" : " (could not be saved)"));
  if (!stopped && !opening) schedule(0);
}

function bootId() {
  try {
    return fs.readFileSync("/proc/sys/kernel/random/boot_id", "utf8").trim();
  } catch (err) {
    return "";
  }
}

function look() {
  var mono = process.hrtime();
  return { boot: bootId(), up: os.uptime(), mono: mono[0] + mono[1] / 1e9, armed: null };
}

// Compares this look with the previous one, which may come from an earlier run of the service.
function judge(now, first) {
  if (!previous || previous.boot !== now.boot) {
    if (first && now.up < CFG.boot && stateFile) {
      armed = "boot";
      log("the TV started " + Math.round(now.up) + " s ago");
    } else if (first) {
      log("first run, " + Math.round(now.up) + " s after the start of the TV");
    }
    return;
  }
  var awake = now.mono - previous.mono;
  var slept = now.up - previous.up - awake;
  var reason = slept > CFG.slept ? "sleep" : previous.armed;
  if (first) {
    log("the service was restarted, away " + Math.round(awake) + " s, TV asleep " + Math.round(slept) + " s");
  } else if (slept > CFG.slept) {
    log("the TV slept " + Math.round(slept) + " s");
  }
  if (reason && awake > CFG.fresh) {
    log("not opening an app: noticed too late");
    reason = null;
  }
  if (awake > CFG.fresh || slept > CFG.slept) forgetApps();
  armed = reason;
}

// Closed apps. The TV does not say what is on screen, only which apps run. The app that started last is taken
// for the one on screen; when it is gone, nothing new started and nothing plays, the home screen is showing.
// An app left with the Home button keeps running, so the home screen stays reachable that way.

var order = {}; // running app -> number, the highest started last; 1 = in the background
var numbers = 0;
var opened = null; // app this service has just opened; it may have been running already
var closed = null; // {app, at}: the app on screen has just closed
var decoder = null; // {at, lines} of the last look

function forgetApps() {
  order = {};
  closed = null;
}

function frontApp() {
  var front = null;
  for (var app in order) if (order[app] > 1 && (front === null || order[app] > order[front])) front = app;
  return front; // null = not known
}

function isApp(id) {
  if (/^HaBrewMsg1\./.test(id) || /service$/i.test(id)) return false;
  if (/^(org\.tizen|com\.samsung)\./.test(id) && !/cobalt/i.test(id)) return false;
  try {
    var info = tizen.application.getAppInfo(id);
    return !info || info.show !== false || /cobalt/i.test(id);
  } catch (err) {
    return true;
  }
}

function runningApps(done) { // done(ids | null)
  var answered = false;
  function answer(ids) {
    if (answered) return;
    answered = true;
    clearTimeout(limit);
    done(ids);
  }
  var limit = setTimeout(function () { answer(null); }, 4000);
  try {
    tizen.application.getAppsContext(function (contexts) {
      answer(contexts.map(function (context) { return String(context.appId); }));
    }, function () { answer(null); });
  } catch (err) {
    answer(null);
  }
}

// {name: count} of the interrupts, summed over the processor cores
function interrupts() {
  try {
    var rows = fs.readFileSync(CFG.interrupts, "utf8").split("\n");
    var cores = rows[0].trim().split(/\s+/).length;
    var lines = {};
    rows.slice(1).forEach(function (row) {
      var words = row.trim().split(/\s+/);
      if (words.length <= cores + 1) return;
      var sum = 0;
      for (var i = 1; i <= cores; i++) sum += parseInt(words[i], 10) || 0;
      var name = words.slice(cores + 1).join(" ");
      lines[name] = (lines[name] || 0) + sum;
    });
    return lines;
  } catch (err) {
    return null;
  }
}

function isDecoder(name) {
  return /(^|[^a-z])(sdp_(dv|ovde|dvde|mfc)|imvq-mfc-dec)([^a-z]|$)/i.test(name);
}

// true, false, or null when this TV does not let us see it
function decoding() {
  var now = { at: look().mono, lines: interrupts() };
  var before = decoder;
  decoder = now;
  if (!now.lines || !before || !before.lines || now.at - before.at < 0.5) return null;
  var known = null;
  for (var name in now.lines) {
    if (!isDecoder(name)) continue;
    var rate = (now.lines[name] - (before.lines[name] || 0)) / (now.at - before.at);
    known = known || rate >= CFG.decoding;
  }
  return known;
}

function watchApps(now, done) { // done(true) = another app closed, show the chosen one
  var plays = decoding();
  runningApps(function (ids) {
    if (!ids) return done(false);
    var apps = ids.filter(isApp);
    var front = frontApp();
    var first = !Object.keys(order).length;
    var gone = Object.keys(order).filter(function (app) { return apps.indexOf(app) < 0; });
    gone.forEach(function (app) {
      log("closed: " + app + (app === front ? " (was on screen)" : "") + (plays ? ", something plays" : ""));
      delete order[app];
    });
    if (front !== null && gone.indexOf(front) >= 0) {
      for (var other in order) order[other] = 1;
      closed = front === config.app ? null : { app: front, at: now.mono };
    }
    apps.forEach(function (app) {
      if (order[app]) return;
      order[app] = first ? 1 : (numbers = Math.max(numbers, 1) + 1);
      if (first) return;
      log("started: " + app);
      closed = null;
    });
    if (opened && order[opened]) order[opened] = (numbers = Math.max(numbers, 1) + 1);
    opened = null;
    if (!closed || now.mono - closed.at < CFG.settle) return done(false);
    if (plays && now.mono - closed.at < CFG.settle + CFG.fade) return done(false);
    if (plays) log("not opening an app: something plays");
    closed = null;
    done(!plays);
  });
}

function request(method, path, done) {
  var finished = false;
  function finish(status, body) {
    if (finished) return;
    finished = true;
    clearTimeout(limit);
    var data = null;
    try { data = JSON.parse(body); } catch (err) { /* not JSON */ }
    done(status, data);
  }
  var req = http.request(
    { host: "127.0.0.1", port: CFG.rest, path: path, method: method, agent: false, headers: method === "POST" ? { "Content-Length": 0 } : {} },
    function (res) {
      var body = "";
      res.setEncoding("utf8");
      res.on("data", function (chunk) { body += chunk; });
      res.on("end", function () { finish(res.statusCode, body); });
    }
  );
  var limit = setTimeout(function () { finish(0, ""); req.destroy(); }, 4000);
  req.on("error", function () { finish(0, ""); });
  req.end();
}

function askPower(done) {
  request("GET", "/api/v2/", function (status, data) {
    if (status !== 200 || !data) return done(null);
    var state = data.device && data.device.PowerState;
    done(state ? String(state).toLowerCase() : "on"); // older TVs do not say; they answer only when on
  });
}

function running(app, done) { // done(true | false | null = the TV did not say)
  request("GET", "/api/v2/applications/" + app, function (status, data) {
    if (status === 404) return done(false);
    done(status === 200 && data && typeof data.running === "boolean" ? data.running : null);
  });
}

function anyRunning(apps, done) {
  if (!apps.length) return done(null);
  running(apps[0], function (yes) {
    if (yes) done(apps[0]);
    else anyRunning(apps.slice(1), done);
  });
}

function schedule(delay) {
  clearTimeout(timer);
  if (!stopped) timer = setTimeout(tick, delay === undefined ? (config.app ? (config.back ? CFG.backPoll : CFG.poll) : CFG.idlePoll) : delay);
}

function tick(first) {
  first = first === true;
  var now = look();
  judge(now, first);
  previous = now;
  askPower(function (state) {
    if (stopped || opening) return;
    if (state !== power) log("TV: " + (state || "no answer"));
    power = state;
    if (state !== null && state !== "on") {
      armed = "standby";
      forgetApps();
    }
    if (state === "on" && armed) {
      var reason = armed;
      armed = null;
      forgetApps();
      if (config.app) {
        remember();
        opening = true;
        return open(reason, now.up);
      }
    }
    remember();
    if (state !== "on" || !config.app || !config.back) return schedule();
    watchApps(now, function (back) {
      if (stopped || opening) return;
      if (!back) return schedule();
      opening = true;
      open("closed", now.up);
    });
  });
}

function remember() {
  previous.armed = armed;
  previous.order = order;
  if (!stateFile) return;
  var flash = stateFile !== CFG.states[0];
  if (flash && written && written.armed === armed && previous.mono - written.mono < CFG.flash) return;
  if (write(stateFile, previous)) written = { armed: armed, mono: previous.mono };
}

function open(reason, up) {
  var app = config.app;
  function finish(ok, tries, message) {
    opening = false;
    result = { at: new Date().toISOString(), app: app, reason: reason, opened: ok, tries: tries, detail: message || null };
    log((ok ? "opened " : "did not open ") + app + " (" + reason + ")" + (message ? ": " + message : ""));
    previous = look(); // the time spent here does not count as "not looking"
    if (ok) opened = app;
    remember();
    schedule();
  }
  if (reason !== "boot" || up < CFG.early) return attempt(1, "");
  anyRunning(config.others, function (other) {
    if (other) finish(false, 0, other + " is already open");
    else attempt(1, "");
  });

  function attempt(n, error) {
    if (stopped) return;
    if (n > CFG.tries) return finish(false, CFG.tries, error);
    if (n === 1) return launch(1);
    setTimeout(function () {
      askPower(function (state) {
        power = state;
        if (state !== null && state !== "on") return finish(false, n - 1, "the TV was turned off");
        launch(n);
      });
    }, CFG.retry);
  }

  function launch(n) {
    var answered = false;
    function answer(error) {
      if (answered) return;
      answered = true;
      clearTimeout(limit);
      if (error) {
        log("attempt " + n + ": " + error);
        return attempt(n + 1, error);
      }
      setTimeout(function () {
        running(app, function (yes) {
          if (yes === false) {
            log("attempt " + n + ": accepted, but the app does not run");
            attempt(n + 1, "the TV accepted it, but the app does not run");
          } else finish(true, n);
        });
      }, CFG.check);
    }
    var limit = setTimeout(function () { answer("no answer"); }, 8000);
    if (n % 2 === 0) { // the second way: ask the TV's own API
      request("POST", "/api/v2/applications/" + app, function (status) { answer(status === 200 ? null : "HTTP " + status); });
      return;
    }
    try {
      tizen.application.launch(app, function () { answer(null); }, function (err) { answer(((err && err.name) || "") + " " + text(err)); });
    } catch (err) {
      answer(((err && err.name) || "") + " " + text(err));
    }
  }
}

function watch() {
  loadConfig();
  previous = stateFile = written = null;
  for (var i = 0; i < CFG.states.length && !stateFile; i++) {
    var data = read(CFG.states[i]);
    if (!write(CFG.states[i], data || {})) continue;
    stateFile = CFG.states[i];
    if (data && typeof data.mono === "number" && typeof data.up === "number") previous = data;
  }
  if (previous && previous.boot === bootId() && previous.order && typeof previous.order === "object") {
    order = previous.order;
    for (var id in order) numbers = Math.max(numbers, Number(order[id]) || 0);
  }
  tick(true);
}

// ------------------------------------------------------------------------------------------------ server

var server = null;

function reply(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

function health() {
  return {
    app: "ha-brew-messages",
    version: VERSION,
    started: started,
    supported: typeof webapis !== "undefined" && typeof webapis.postPlainNotification === "function",
    count: count,
    last: last,
    power_on: {
      app: config.app,
      other_apps: config.others,
      return_to_app: config.back,
      on_screen: config.back ? frontApp() : null, // the best guess
      file: configFile,
      saved: configFile !== null,
      tracking: stateFile !== null,
      tv: power,
      uptime: Math.round(os.uptime()),
      result: result,
      events: events
    }
  };
}

function debug(done) {
  var before = interrupts();
  runningApps(function (ids) {
    setTimeout(function () {
      var after = interrupts();
      var rates = {};
      for (var name in after || {}) {
        var rate = Math.round((after[name] - ((before || {})[name] || 0)) / 2);
        if (rate > 0 || isDecoder(name)) rates[name] = rate;
      }
      done({
        apps: ids,
        counted: ids && ids.filter(isApp),
        order: order,
        interrupts: after ? rates : null,
        webapis: typeof webapis === "undefined" ? null : Object.keys(webapis),
        tizen: typeof tizen === "undefined" ? null : Object.keys(tizen)
      });
    }, 2000);
  });
}

function handle(req, res) {
  if (req.method === "GET" && req.url === "/health") return reply(res, 200, health());
  if (req.method === "GET" && req.url === "/debug") return debug(function (data) { reply(res, 200, data); });
  if (req.method !== "POST" || (req.url !== "/notify" && req.url !== "/config")) return reply(res, 404, { error: "not found" });
  if (req.headers["x-ha-brew-token"] !== TOKEN) return reply(res, 403, { error: "wrong token" });
  var body = "";
  req.setEncoding("utf8");
  req.on("data", function (chunk) {
    body += chunk;
    if (body.length > MAX_BODY) req.destroy();
  });
  req.on("end", function () {
    var data = null;
    try { data = JSON.parse(body); } catch (err) { /* refused below */ }
    if (!data || typeof data !== "object") return reply(res, 400, { error: "not JSON" });
    if (req.url === "/config") {
      saveConfig(data);
      return reply(res, 200, { error: null, saved: configFile !== null });
    }
    var error = notify(data);
    reply(res, error ? 500 : 200, { error: error });
  });
}

function start() {
  if (server) return;
  server = http.createServer(handle);
  server.on("error", function (err) {
    console.log("[HA-Brew Messages] " + err);
    server = null;
    setTimeout(start, 5000); // e.g. the previous process still holds the port
  });
  server.listen(PORT, "0.0.0.0", function () {
    if (!stopped) return;
    stopped = false;
    watch(); // only the process that holds the port looks after the TV
  });
}

module.exports.onStart = start;
module.exports.onRequest = start;
module.exports.onExit = module.exports.onStop = function () {
  stopped = true;
  clearTimeout(timer);
  if (server) server.close();
  server = null;
};
