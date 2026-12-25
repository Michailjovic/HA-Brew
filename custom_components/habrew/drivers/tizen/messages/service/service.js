/*
 * HA-Brew Messages: shows messages from Home Assistant in the TV's own notification banner, over whatever
 * is on screen. Runs in the background (Node.js on the TV) and only listens; it never contacts anybody.
 *
 *   GET  /health                                       is it running (no message texts)
 *   POST /notify  {title, message, duration}           needs the header X-HA-Brew-Token
 *
 * ES5, no dependencies. The token is written into the package when HA-Brew installs it.
 */
"use strict";

var http = require("http");

var PORT = 8195;
var TOKEN = "__HABREW_TOKEN__";
var VERSION = "__HABREW_VERSION__";
var MAX_BODY = 16384;

var server = null;
var started = new Date().toISOString();
var last = null; // {at, error} of the last message
var count = 0;

function show(data) {
  var title = String(data.title || "Home Assistant");
  var message = String(data.message || "");
  var duration = Math.max(3, Math.min(60, Number(data.duration) || 10));
  webapis.postPlainNotification(title, message, duration);
}

function reply(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

function handle(req, res) {
  if (req.method === "GET" && req.url === "/health") {
    reply(res, 200, {
      app: "ha-brew-messages",
      version: VERSION,
      started: started,
      supported: typeof webapis !== "undefined" && typeof webapis.postPlainNotification === "function",
      count: count,
      last: last
    });
    return;
  }
  if (req.method !== "POST" || req.url !== "/notify") {
    reply(res, 404, { error: "not found" });
    return;
  }
  if (req.headers["x-ha-brew-token"] !== TOKEN) {
    reply(res, 403, { error: "wrong token" });
    return;
  }
  var body = "";
  req.setEncoding("utf8");
  req.on("data", function (chunk) {
    body += chunk;
    if (body.length > MAX_BODY) req.destroy();
  });
  req.on("end", function () {
    var error = null;
    try {
      show(JSON.parse(body) || {});
      count += 1;
    } catch (err) {
      error = String((err && err.message) || err);
    }
    last = { at: new Date().toISOString(), error: error };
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
  server.listen(PORT, "0.0.0.0");
}

module.exports.onStart = start;
module.exports.onRequest = start;
module.exports.onExit = module.exports.onStop = function () {
  if (server) server.close();
  server = null;
};
