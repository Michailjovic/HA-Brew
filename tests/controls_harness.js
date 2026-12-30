// habrew-playback.js with an app that takes commands; prints what was sent and what the app was told as JSON.
const fs = require("fs");
const vm = require("vm");
const [script, kind] = [process.argv[2], process.argv[3]]; // kind: html | avplay
let clock = 1000000;
const reports = [], told = [], timers = [], listeners = {};
const asked = [];
let open = null, waits = 0, answer = "keep"; // keep = Home Assistant has no command yet

class XHR {
  open(method, url, wait) { this.async = wait; }
  setRequestHeader() {}
  abort() { if (open === this) open = null; this.onabort(); }
  send(text) {
    const body = JSON.parse(text);
    this.status = 200;
    this.responseText = "{}";
    if (body.wait) {
      waits++; asked.push(body.controls);
      if (answer === "keep") { open = this; return; }
      if (answer === "refuse") this.status = 400;
      return this.onload();
    }
    reports.push({ at: (clock - 1000000) / 1000, ...body });
    if (this.async) this.onload();
  }
}
const command = (data) => { const xhr = open; open = null; xhr.responseText = JSON.stringify(data); xhr.onload(); };
class FakeDate extends Date { getTime() { return clock; } }
const native = [];
const session = { playbackState: "none", metadata: null, setActionHandler: (a) => native.push(a), setPositionState: () => native.push("position") };
const window = { navigator: { mediaSession: session }, XMLHttpRequest: XHR, addEventListener() {}, setInterval: (fn) => timers.push(fn) };
const document = { hidden: false, addEventListener: (name, fn) => (listeners[name] = fn) };
vm.runInNewContext(fs.readFileSync(script, "utf8"), { window, document, Date: FakeDate, Math, JSON, String, Object, Number, isFinite });

const film = { at: 100, length: 7323, playing: false, stalled: false, lag: 0 };
if (kind === "avplay") window.webapis = { avplay: { getCurrentTime: () => film.at * 1000, getDuration: () => film.length * 1000 } };
const app = () => { // once a second, like Nuvio
  if (session.playbackState === "none") return;
  if (kind === "avplay") { window.webapis.avplay.getDuration(); window.webapis.avplay.getCurrentTime(); }
  else session.setPositionState({ duration: film.length, position: film.at, playbackRate: 1 });
};
const run = (seconds) => {
  for (let i = 0; i < seconds; i++) {
    clock += 1000;
    if (film.playing && !film.stalled) film.at += 1;
    app();
    timers.forEach((fn) => fn());
  }
};
const take = () => reports.splice(0);
const out = {};
run(5); out.menu = { reports: take(), waits, asked: asked.splice(0) };
["play", "pause", "stop", "seekto"].forEach((name) => session.setActionHandler(name, (details) => told.push({ name, ...details })));
session.metadata = { title: "Film", artist: "1993" };
session.playbackState = "playing"; film.playing = true;
run(1); out.start = take(); run(2); out.playing = asked.splice(0);
run(48); out.steady = take();
film.at += 600; run(3); out.jumped = take(); // with the remote
film.stalled = true; run(8); film.stalled = false; out.stalled = take();
run(1); take();
command({ command: "seek", position: 3000 }); // the player needs a few seconds for it
run(3); out.asked = take();
film.at = 3000; run(3); out.arrived = take();
command({ command: "pause" }); session.playbackState = "paused"; film.playing = false;
run(2); out.paused = take();
command({ command: "play" }); command.length; run(1);
command({ command: "format" }); run(2); command({ command: "seek", position: "x" }); run(2);
out.told = told.splice(0);
session.playbackState = "playing"; film.playing = true; run(2); take();
answer = "refuse"; command({}); waits = 0; run(21); out.refused = waits;
answer = "keep"; run(12); take(); waits = 0;
listeners["nuvio:beforeExitApp"](); out.exit = { reports: take(), open: open !== null };
session.setActionHandler("seekto", null); session.playbackState = "none"; run(5);
out.after = { reports: take(), waits, asked: asked.slice(-1) };
out.native = [...new Set(native)];
console.log(JSON.stringify(out));
