// Runs habrew-playback.js against a fake TV page with a fake clock; prints what it sent as JSON.
const fs = require("fs");
const vm = require("vm");

const [script, withSession] = [process.argv[2], process.argv[3] !== "no-session"];
let clock = 1000000;
let status = 200;
const sent = [];
const timers = [];
const handlers = {};
const on = (name, fn) => (handlers[name] = handlers[name] || []).push(fn);
const fire = (name) => (handlers[name] || []).forEach((fn) => fn({}));
const log = (via, body) => sent.push({ at: (clock - 1000000) / 1000, via, ...JSON.parse(body) });

class XHR {
  open() {}
  setRequestHeader() {}
  send(body) {
    if (status) log("xhr", body);
    this.status = status;
    if (status) this.onload(); else this.onerror();
  }
}
class FakeDate extends Date {
  getTime() { return clock; }
}
const navigator = { sendBeacon: (url, body) => (log("beacon", body), true) };
if (withSession) navigator.mediaSession = { playbackState: "none", metadata: null };
const window = {
  navigator, XMLHttpRequest: XHR, addEventListener: on,
  setInterval: (fn, ms) => timers.push([fn, ms]),
};
const document = { hidden: false, addEventListener: on };
vm.runInNewContext(fs.readFileSync(script, "utf8"), { window, document, Date: FakeDate, Math, JSON, String, Object });

const run = (seconds) => {
  for (let i = 0; i < seconds; i++) {
    clock += 1000;
    timers.forEach(([fn]) => fn());
  }
};
const session = window.navigator.mediaSession;
const take = () => sent.splice(0);
const out = {};
run(2); out.start = take();
run(60); out.idle = take();
session.metadata = withSession ? { title: "Show", artist: "S1:E2" } : new window.MediaMetadata({ title: "Show", artist: "S1:E2" });
session.playbackState = "playing";
run(1); out.playing = take();
for (let i = 0; i < 30; i++) { fire("keydown"); run(1); }
out.keys = take();
session.playbackState = "paused"; run(1); out.paused = take();
status = 0; session.playbackState = "playing"; run(5); out.offline = take();
status = 200; run(10); out.recovered = take();
document.hidden = true; fire("visibilitychange"); run(60); out.hidden = take();
document.hidden = false; fire("visibilitychange"); run(1); out.back = take();
console.log(JSON.stringify(out));
