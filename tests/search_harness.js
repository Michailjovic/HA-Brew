// The two scripts for "YouTube for Tizen" together: a server like the app's own, and its page.
const fs = require("fs"), http = require("http"), vm = require("vm");
const [service, page] = process.argv.slice(2).map((file) => fs.readFileSync(file, "utf8").replaceAll("__HABREW_KEY__", "k"));
const out = { found: [] };
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

(async () => {
  const server = http.createServer((req, res) => { res.writeHead(403); res.end(); });
  vm.runInNewContext(service, { require, setTimeout, clearTimeout, Date, JSON, String });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  const base = `http://127.0.0.1:${server.address().port}`;
  const ask = async (path, q) => {
    const res = await fetch(base + path, q === undefined ? {} : { method: "POST", body: typeof q === "string" ? JSON.stringify({ q }) : "{}" });
    return [res.status, await res.text()];
  };
  out.other = (await ask("/tv"))[0];
  out.wrong = [(await ask("/__habrew/x/state"))[0], (await ask("/__habrew/k/search", 5))[0], (await ask("/__habrew/k/search"))[0]];
  out.early = [await ask("/__habrew/k/search", "Pelíšky"), await ask("/__habrew/k/state")];

  const window = {
    setTimeout: (fn, ms) => setTimeout(fn, Math.min(ms, 20)),
    XMLHttpRequest: class {
      open(method, url) { this.url = base + url; }
      send() {
        fetch(this.url).then(async (res) => { this.status = res.status; this.responseText = await res.text(); this.onload(); }, () => this.onerror());
      }
    },
  };
  vm.runInNewContext(page, { window, JSON });
  vm.runInNewContext(page, { window, JSON }); // YouTube loads its page once more
  await sleep(200);
  out.starting = out.found.length;
  window._yttv = { a: {}, b: { instance: { resolveCommand: (command) => out.found.push(command.searchEndpoint.query) } } };
  await sleep(200);
  out.taken = await ask("/__habrew/k/state");
  out.live = await ask("/__habrew/k/search", "Kolja");
  await sleep(200);
  console.log(JSON.stringify(out));
  process.exit(0);
})();
