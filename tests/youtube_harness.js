// What HA-Brew adds to "YouTube for Tizen" to report playback: a server like the app's own, its page and Home Assistant.
const fs = require("fs"), http = require("http"), vm = require("vm");
const [service, page] = process.argv.slice(2, 4).map((file) => fs.readFileSync(file, "utf8"));
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
const reports = [], told = [], waits = [];
let open = null, status = 200;

(async () => {
  const home = http.createServer((req, res) => {
    let text = "";
    req.on("data", (part) => (text += part));
    req.on("end", () => {
      const body = JSON.parse(text);
      if (!body.wait) { reports.push({ path: req.url, ...body }); res.writeHead(status); return res.end(); }
      waits.push([body.controls, body.search]);
      open = res;
      res.on("close", () => { if (open === res) open = null; });
    });
  });
  await new Promise((done) => home.listen(0, "127.0.0.1", done));
  const own = http.createServer((req, res) => { res.writeHead(403); res.end(); });
  const there = `http://127.0.0.1:${home.address().port}/api/webhook/k`;
  vm.runInNewContext(service.replace("http://home.test/api/webhook/k", there), { require, setTimeout, clearTimeout, Date, JSON, String });
  await new Promise((done) => own.listen(0, "127.0.0.1", done));

  let clock = 1e6;
  const timers = [], listeners = {};
  class FakeDate extends Date { getTime() { return clock; } }
  const video = { paused: false, ended: false, currentTime: 0 };
  const player = {
    state: 5, data: { video_id: "jNQXAC9IVRw" }, length: 600, type: 1,
    getPlayerState() { return this.state; }, getVideoData() { return this.data; },
    getCurrentTime: () => video.currentTime, getDuration() { return this.length; }, getPresentingPlayerType() { return this.type; },
    playVideo: () => told.push("play"), pauseVideo: () => told.push("pause"), seekTo: (...args) => told.push(args),
  };
  const session = { playbackState: "none", metadata: null, setActionHandler() {}, setPositionState() {} };
  const document = {
    hidden: false, body: { className: "x WEB_PAGE_TYPE_BROWSE" }, addEventListener: (name, fn) => (listeners[name] = fn),
    querySelector: (what) => (what === "video" ? video : player),
  };
  const window = {
    navigator: { mediaSession: session }, location: { hash: "#/" }, addEventListener() {}, setInterval: (fn) => timers.push(fn), setTimeout,
    XMLHttpRequest: class {
      open(method, url, wait) { if (wait === false) throw new Error("not in this engine"); this.method = method; this.url = `http://127.0.0.1:${own.address().port}${url}`; this.gone = new AbortController(); }
      setRequestHeader() {}
      abort() { this.gone.abort(); this.onabort(); }
      send(body) {
        if (this.method === "GET") return; // the search
        fetch(this.url, { method: "POST", body, signal: this.gone.signal }).then(
          async (res) => { this.responseText = await res.text(); this.status = res.status; if (this.onload) this.onload(); },
          () => !this.gone.signal.aborted && this.onerror && this.onerror());
      }
    },
  };
  vm.runInNewContext(page, { window, document, Date: FakeDate, Math, JSON, String, Object, Number, RegExp, isFinite });
  const run = async (seconds, moves = true) => {
    for (let i = 0; i < seconds; i++) {
      clock += 1000;
      if (moves) video.currentTime += 1;
      timers.forEach((fn) => fn());
      await sleep(8);
    }
    return reports.splice(0);
  };
  const out = {};
  player.state = 1; out.menu = await run(3); // a preview
  out.menuWaits = waits.length;
  document.body.className = "WEB_PAGE_TYPE_WATCH"; session.metadata = { title: "Video", artist: "Channel" };
  out.playing = await run(3); out.waits = waits.splice(0);
  for (const command of [{ command: "pause" }, { command: "seek", position: 90 }, { command: "play" }, { command: "seek", position: "x" }]) {
    open.end(JSON.stringify(command)); await sleep(20); await run(2);
  }
  out.told = told.splice(0);
  player.state = 3; out.stuck = await run(24, false); // it says "buffering" for ever
  player.state = 2; await run(1, false); player.state = 1; out.again = await run(2);
  player.type = 2; out.advert = await run(1); await run(1); player.type = 1;
  video.ended = true; player.state = 0; out.ended = await run(2, false);
  video.ended = false; player.state = 1; document.body.className = "WEB_PAGE_TYPE_SHORTS"; window.location.hash = "#/"; out.shorts = await run(1);
  document.body.className = ""; out.old = [(await run(1)).pop()]; window.location.hash = "#/watch?v=1"; out.old.push((await run(1)).pop());
  document.hidden = true; listeners.visibilitychange(); await sleep(30); out.hidden = reports.splice(0);
  document.hidden = false; status = 400; out.refused = (await run(3)).length;
  console.log(JSON.stringify(out));
  process.exit(0);
})();
