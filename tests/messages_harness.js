// Runs service.js of HA-Brew Messages like the TV does. Prints what the TV would show, one JSON per line.
//   node messages_harness.js <service.js> [no-api]
const [file, mode] = process.argv.slice(2);
if (mode !== "no-api") {
  global.webapis = {
    postPlainNotification: (title, message, duration) => {
      if (message === "fail") throw new Error("not allowed");
      console.log(JSON.stringify({ title, message, duration }));
    },
  };
}
const service = require(file);
service.onStart();
service.onRequest(); // opening the app again must not start a second server
