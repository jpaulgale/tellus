// Sentry in the browser: errors, traces (each /api call joins the worker's trace), logs, metrics and session replay.
// Replays mask every bit of text and every input, so no resident's words leave the page this way.
// Loaded by hit.js on every page. The DSN is public by design (it can only send events).

const DSN = "https://8aea085627b9eee4e5b6aa046f05c13c@o4512042540204032.ingest.us.sentry.io/4512579343941632"; // evcc/tellus; empty = Sentry off
const VERSION = "11.23.0";
const BUNDLE = `https://browser.sentry-cdn.com/${VERSION}/bundle.tracing.replay.logs.metrics.min.js`;
const SRI = "sha384-P4HAGw2JKN01WcGYqzZJfaof5n1dbkawCmnvzH7xy2rxhrmS8lZUp3n2kcNVxCrQ";

const local = /^(localhost|127\.|\[::1\])/.test(location.hostname);
let queue = []; // calls made before the bundle arrives

function withSentry(fn) {
  if (window.Sentry?.isInitialized?.()) fn(window.Sentry);
  else if (queue) queue.push(fn);
}

/** A product event (form picked, field edited, send failed, ...) as a Sentry log line plus a counter. No message text. */
export function note(kind, attrs = {}) {
  withSentry((S) => {
    S.logger.info(kind, attrs);
    S.metrics.count(`tellus.client.${kind}`, 1, { attributes: attrs });
  });
}

/** An error the person saw (route, send or voice failure). */
export function report(err, tags = {}) {
  withSentry((S) => S.captureException(err instanceof Error ? err : new Error(String(err)), { tags }));
}

export function init(session) {
  if (!DSN) { queue = null; return; }
  const s = document.createElement("script");
  s.src = BUNDLE; s.integrity = SRI; s.crossOrigin = "anonymous"; s.async = true;
  s.onload = () => {
    const S = window.Sentry;
    S.init({
      dsn: DSN,
      environment: local ? "development" : "production",
      // SDK v11 collects bodies and query strings by default; they carry what people typed, so they stay off.
      dataCollection: {
        userInfo: false, cookies: false, httpBodies: [], stackFrameVariables: false,
        urlQueryParams: { allow: ["board", "lat", "lng", "bbl"] },
      },
      integrations: [S.browserTracingIntegration(), S.replayIntegration({ maskAllText: true, maskAllInputs: true, blockAllMedia: true })],
      tracesSampleRate: 1.0,
      tracePropagationTargets: [/^\/api\//, location.origin], // same-origin API calls carry the trace to the worker
      replaysSessionSampleRate: 0.25, // a quarter of visits recorded whole...
      replaysOnErrorSampleRate: 1.0,  // ...and every visit that hits an error
    });
    S.setTags({ session, board: new URLSearchParams(location.search).get("board") || "cb2" });
    const q = queue; queue = null;
    q.forEach((fn) => fn(S));
  };
  s.onerror = () => { queue = null; }; // blocked by an ad blocker: carry on without it
  document.head.append(s);
}
