// UX-257: the whole CDP client. Node 22's built-in WebSocket and
// fetch, and nothing else - that is the argument for driving a browser
// directly rather than adding Playwright.
//
//   node cdp.mjs <port> <url> <width> <height> [--observe] [--coarse] [--media=print] [--scheme=dark] [--ax] [--pdf]  < expression
//
// Every drive starts on a fresh history and empty localStorage (`UX-1203`,
// `UX-1215`, `UX-1217`): `Page.resetNavigationHistory` before the load, and
// a one-shot `localStorage.clear()` on the new document, removed after the
// settle so a journey's own reloads keep their storage. At a tab's
// 50-entry cap, gesture-less pushes prune the document's own older
// entries: a second Back leaves the page.
//
// `--coarse` (`UX-1022`): touch emulation plus `Emulation.setEmulatedMedia`
// forcing `pointer: coarse`/`hover: none`, so `@media (pointer: coarse)`
// matches the way it would on a touch device - the media query a fine
// pointer's boot never exercises.
//
// `--media=<name>` (`UX-1015`): `Emulation.setEmulatedMedia({media: name})`,
// the actual media-type switch a browser makes for a real print preview
// - not a proxy read of `@media print` in the stylesheet text.
//
// `--scheme=<light|dark>` (`UX-1051`): the same call's `features`, forcing
// `prefers-color-scheme` the way a real OS setting would - not a proxy
// read of the `:root` override in the stylesheet text.
//
// Prints the JSON value the expression evaluated to. With `--observe`,
// prints `{value, console, csp, issues}` instead: everything the
// console was told, every security-policy violation the document
// reported, and every entry the Issues panel would show - all from
// this navigation onwards.
//
// `UX-334`: the console half exists because eleven CSP violations and
// four 404s per boot accumulated across ten rounds with nothing
// listening. `Runtime.consoleAPICalled` catches what the page says,
// `Runtime.exceptionThrown` what it throws, and `Log.entryAdded` what
// the *browser* says about the page - which is where a 404 on a
// subresource is reported, and nowhere else. The violation events are
// collected in-page instead: `securitypolicyviolation` fires on
// `document` with the directive on it, which is the name a reader
// needs, and `Log`'s rendering of the same event is a sentence.
import { settle, settleRead, wire } from "./cdp_wire.mjs";

const [, , port, url, width, height] = process.argv;
const observing = process.argv.includes("--observe");
// `UX-1016`: real `Tab`/`Enter`/`Escape`, dispatched through CDP's Input
// domain rather than a synthetic DOM event - the only way a script can
// move focus the way a keyboard does, since a browser ignores a
// `KeyboardEvent` it did not itself produce for navigation. With
// `--journey`, stdin is JSON steps rather than an expression string:
// `{"key": "Tab"}` presses a key, `{"read": "<js>"}` evaluates and
// records it, `{"wait": ms}` pauses - one navigated session for the
// whole sequence, because focus is exactly the state a fresh load per
// step would lose.
const journeying = process.argv.includes("--journey");
const coarse = process.argv.includes("--coarse");
const axing = process.argv.includes("--ax");
// `UX-2933`: after the expression, print the page to A4 and answer `{value, pages}`.
const printing = process.argv.includes("--pdf");
const mediaArg = process.argv.find((a) => a.startsWith("--media="));
const media = mediaArg ? mediaArg.slice("--media=".length) : null;
const schemeArg = process.argv.find((a) => a.startsWith("--scheme="));
const scheme = schemeArg ? schemeArg.slice("--scheme=".length) : null;

let expression = "";
for await (const chunk of process.stdin) expression += chunk;

// A tab of its own per drive: Chrome drops a frame's `history.replaceState` calls past 200 in 10s, and the shared tab carried that budget into the next drive.
const page = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(page.webSocketDebuggerUrl);

// UX-2010: a reply carrying `error` rejects naming it, never resolves `undefined`.
const { send, reply } = wire(ws);
const consoled = [];
const issues = [];
// Not until the navigation this run is about. `Log.enable` *replays*
// what the target has already logged and this browser is reused across
// loads, so without a gate the second page observed inherits the
// first's errors: measured, the served boot came back carrying three
// `file://` CORS errors from the exported boot before it, and
// `Log.clear` alone does not fix it - the replay is already in flight
// by the time the clear is acknowledged.
let recording = false;
ws.addEventListener("message", (event) => {
  const message = JSON.parse(event.data);
  if (reply(message)) return;
  if (!observing || !recording) return;
  const p = message.params ?? {};
  if (message.method === "Runtime.consoleAPICalled") {
    consoled.push({
      source: "console", level: p.type,
      text: (p.args ?? []).map(describe).join(" "),
      url: p.stackTrace?.callFrames?.[0]?.url ?? "",
    });
  } else if (message.method === "Runtime.exceptionThrown") {
    const d = p.exceptionDetails ?? {};
    consoled.push({
      source: "exception", level: "error",
      text: d.exception?.description ?? d.text ?? "",
      url: d.url ?? d.stackTrace?.callFrames?.[0]?.url ?? "",
    });
  } else if (message.method === "Audits.issueAdded") {
    // What the Issues panel shows. A different channel again: the
    // form-control complaints `UX-334` was filed over never reach the
    // console at all, so a guard that watched only `Log` would report
    // a clean page with two hundred issues in it.
    const detail = p.issue?.details ?? {};
    const [kind] = Object.keys(detail);
    const body = detail[kind] ?? {};
    issues.push({ code: p.issue?.code ?? "", kind: kind ?? "",
                  reason: body.errorType ?? body.reason ?? body.type ?? "" });
  } else if (message.method === "Log.entryAdded") {
    const e = p.entry ?? {};
    consoled.push({ source: e.source ?? "log", level: e.level,
                    text: e.text ?? "", url: e.url ?? "" });
  }
});

// A `RemoteObject` without `returnByValue`: the printable half, in the
// order Chrome itself would show it.
function describe(arg) {
  if (arg.type === "string") return arg.value;
  if ("value" in arg) return JSON.stringify(arg.value);
  return arg.description ?? arg.type;
}
await new Promise((resolve) => ws.addEventListener("open", resolve));

await send("Page.enable");
if (observing) {
  await send("Runtime.enable");
  await send("Log.enable");
  await send("Log.clear");
  await send("Audits.enable");
  // Before the document exists, so a violation from the first
  // stylesheet is caught. `Page.navigate` below is what runs it.
  await send("Page.addScriptToEvaluateOnNewDocument", {
    // UX-343: dev-mode strict hints, on for every observed boot. The
    // complaint `quantityFor` makes when it had to name-sniff a unit
    // is a console channel like any other, and this is the reader for
    // it - set here, before the document, because the page resolves
    // quantities during boot.
    source: `window.BGA_STRICT_HINTS = true;
      window.__bgaCsp = [];
      document.addEventListener("securitypolicyviolation", (event) => {
        window.__bgaCsp.push({
          directive: event.effectiveDirective || event.violatedDirective,
          disposition: event.disposition,
          blocked: event.blockedURI,
          source: event.sourceFile || "",
          line: event.lineNumber || 0,
        });
      });`,
  });
}
await send("Emulation.setDeviceMetricsOverride", {
  width: Number(width), height: Number(height),
  deviceScaleFactor: 1, mobile: false,
});
// `UX-1016`: a headless target this process never clicked into has no
// real window focus, so `document.hasFocus()` is `false` and neither
// `Tab` nor `Enter`/`Escape` move or act on anything - emulated here
// rather than by an extra "click the page first" step, which would
// itself move focus onto whatever sits under the click.
if (journeying) await send("Emulation.setFocusEmulationEnabled", { enabled: true });
if (coarse) await send("Emulation.setTouchEmulationEnabled", { enabled: true });
// One call: CDP replaces the whole `features`/`media` state each time,
// so `--coarse` and `--scheme=` sent separately would each discard the
// other's emulation instead of combining.
const features = [];
if (coarse) features.push({ name: "pointer", value: "coarse" },
                           { name: "hover", value: "none" });
if (scheme) features.push({ name: "prefers-color-scheme", value: scheme });
if (features.length || media) {
  await send("Emulation.setEmulatedMedia",
             { ...(media ? { media } : {}), features });
}
// The replay drains here, discarded, and the gate opens on the
// navigation this run is about.
if (observing) await new Promise((resolve) => setTimeout(resolve, 300));
recording = true;
await send("Page.resetNavigationHistory");
const wipe = await send("Page.addScriptToEvaluateOnNewDocument", {
  source: "try { localStorage.clear(); } catch (e) {}",
});
await send("Page.navigate", { url });
// `UX-482`: this was a fixed 1,200ms settle, on the reasoning that the
// page is one file with inlined payloads and no network. That is a
// *duration* standing in for a *condition* - fixing guide s5 - and it
// lost on a loaded two-core runner: the first boot of a module observed
// a page mid-render and counted 40 of its 47 sections, while the second
// boot in the same module, with the browser already warm, counted all
// 47. The guard comparing the two then reported a difference the page
// does not have.
//
// So the wait is the condition it always meant: the rendered size of
// `#report` has stopped changing, with a ceiling so a page that never
// settles fails on its assertion rather than hanging here.
//
// `UX-523`: the 1,200ms floor `UX-482` kept beside the condition is
// gone. What it was standing in for is an **empty** `#report`, and
// emptiness is the thing to test: two zero-length samples are not a
// settled page. Measured on the two committed exports, drive 1.59s ->
// 0.56s with the same section counts (53 and 73); the suite was
// sleeping 1.2s per drive, ~430 drives a run.
//
// Removing it took two goes, and both misses are here because the
// second is the one that matters. Watching `#report || document.body`
// stop changing settles on a **served** page's static skeleton while
// the payload is still being fetched; watching `#report` alone settles
// on the sections while `boot()` is still wiring the controls after
// them, which is what three run-switching guards and two
// handoff-geometry guards then failed on. Both are the same mistake -
// a proxy for "the page has finished" - so the page says it now
// (`data-bga-booted`), and this waits for its own word.
//
// **Which pages** was the third miss, found on the merge of round 80's
// tracks: the condition was `#report`, which is `index.html`'s section
// and not `perfetto.html`'s - so the handoff page, whose entire state
// is what its two `fetch`es found, went on settling on the heuristic.
// Three clauses of `test_one_page_behind_the_button.py` red under the
// full suite and green alone. The page declares it instead
// (`data-bga-boots` on `<html>`), so a page that will speak is known
// before it speaks and an exported one - which has neither attribute
// until its own `boot()` runs - is not waited on forever.
const SETTLE_STEP_MS = 150;
const SETTLE_CEILING_MS = 20000;
{
  const state = async () => settleRead(send, {
      expression: `(() => {
        const root = document.documentElement;
        // #report too: an exported page is one file with no
        // data-bga-boots on it, and boot() still stamps it.
        // No backticks in here - this is inside a template literal.
        if (root.dataset.bgaBoots === "1"
            || document.getElementById("report")) {
          if (root.dataset.bgaBooted !== "1") return { booting: true, done: false };
          // UX-4658: a shut row's body is made when the browser is idle, which on a loaded machine is after
          // the page's own word. A row added later may stay unread, so the wait is 2 s at most.
          window.bgaBootedAt ??= performance.now();
          return { booting: true, done: !document.querySelector("details[data-unread]") || performance.now() - window.bgaBootedAt > 2000 };
        }
        return { booting: false, n: document.body?.innerHTML.length ?? 0 };
      })()`,
      returnByValue: true,
    }, { booting: false, n: 0 });
  await settle(state, SETTLE_STEP_MS, SETTLE_CEILING_MS);
}
await send("Page.removeScriptToEvaluateOnNewDocument", { identifier: wipe.identifier });

// `UX-1016`: `key`/`code`/`windowsVirtualKeyCode` per name CDP wants -
// only the three this project's keyboard journey ever presses.
const KEYS = {
  Tab: { key: "Tab", code: "Tab", windowsVirtualKeyCode: 9 },
  Enter: { key: "Enter", code: "Enter", windowsVirtualKeyCode: 13,
           nativeVirtualKeyCode: 13, text: "\r", unmodifiedText: "\r" },
  Escape: { key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 },
  ArrowDown: { key: "ArrowDown", code: "ArrowDown", windowsVirtualKeyCode: 40 },
};

async function press(name, shift) {
  const spec = KEYS[name];
  if (!spec) throw new Error(`cdp.mjs --journey: unknown key "${name}"`);
  const modifiers = shift ? 8 : 0;                    // Input's Shift bit
  // `keyDown` rather than `rawKeyDown`: a button's native "Enter
  // activates the focused control" behaviour is one of the follow-up
  // effects `rawKeyDown` deliberately omits (it exists for a shortcut
  // like Ctrl+C, which must not also type a character) - measured empty
  // without this, on this Chromium.
  await send("Input.dispatchKeyEvent", { type: "keyDown", modifiers, ...spec });
  await send("Input.dispatchKeyEvent", { type: "keyUp", modifiers, ...spec });
}

let out;
if (journeying) {
  const steps = JSON.parse(expression);
  const trace = [];
  for (const step of steps) {
    if (step.key) await press(step.key, Boolean(step.shift));
    if (step.wait) await new Promise((resolve) => setTimeout(resolve, step.wait));
    if (step.read) {
      const got = await send("Runtime.evaluate", {
        expression: step.read, returnByValue: true, awaitPromise: true,
      });
      if (got.exceptionDetails) {
        process.stderr.write(JSON.stringify(got.exceptionDetails, null, 1));
        process.exit(1);
      }
      trace.push(got.result?.value ?? null);
    }
  }
  out = trace;
} else {
  const result = await send("Runtime.evaluate", {
    expression, returnByValue: true, awaitPromise: true,
  });
  if (result.exceptionDetails) {
    process.stderr.write(JSON.stringify(result.exceptionDetails, null, 1));
    process.exit(1);
  }
  const value = result.result.value ?? null;
  out = value;
  // `UX-1155`: `--ax` reads Chromium's own accessibility tree after the
  // expression ran - the name a screen reader hears, not an attribute.
  // One entry per unignored node whose role is in the expression's
  // returned list, with its DOM attributes so a guard can say which.
  if (axing) {
    const roles = new Set(Array.isArray(value) ? value : []);
    const { root } = await send("DOM.getDocument", { depth: -1 });
    // Queried per role, not read whole: the whole tree is one message past the client's 4 MiB cap.
    const nodes = [];
    for (const role of roles) {
      const found = await send("Accessibility.queryAXTree", { backendNodeId: root.backendNodeId, role });
      nodes.push(...(found?.nodes ?? []));
    }
    out = [];
    for (const node of nodes ?? []) {
      const role = node.role?.value;
      if (node.ignored || !roles.has(role) || !node.backendDOMNodeId) continue;
      const dom = await send("DOM.describeNode", { backendNodeId: node.backendDOMNodeId });
      const pairs = dom?.node?.attributes ?? [];
      const attrs = {};
      for (let i = 0; i < pairs.length; i += 2) attrs[pairs[i]] = pairs[i + 1];
      // UX-1169: how many nodes the tree's own `details` relation reaches.
      const details = node.properties?.find((p) => p.name === "details")?.value?.relatedNodes?.length ?? 0;
      out.push({ role, name: node.name?.value ?? "", attrs, details });
    }
  }
  if (printing) {
    const { data } = await send("Page.printToPDF", { paperWidth: 8.27, paperHeight: 11.69 });
    const pages = Buffer.from(data, "base64").toString("latin1").match(/\/Type\s*\/Page\b/g)?.length ?? 0;
    out = { value, pages };
  }
  if (observing) {
    const violations = await send("Runtime.evaluate", {
      expression: "window.__bgaCsp ?? []", returnByValue: true,
    });
    out = { value, console: consoled, csp: violations.result?.value ?? [],
            issues };
  }
}
// `process.exit` is deliberately not called: stdout to a pipe is
// asynchronous, and exiting truncates a long report. Closing the
// socket is what lets the event loop drain and the process end.
process.stdout.write(JSON.stringify(out));
await fetch(`http://127.0.0.1:${port}/json/close/${page.id}`);
ws.close();
