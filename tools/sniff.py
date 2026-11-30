"""Hook the vendor app's gRPC-web calls (fetch) and log every HID packet it sends.
    python tools/sniff.py install | dump | screenshot <file>"""
import sys
from playwright.sync_api import sync_playwright

HOOK = r"""
() => {
  if (window.__hidlog) return 'already';
  window.__hidlog = [];
  const of = window.fetch;
  window.fetch = async function(url, opts) {
    try {
      const u = String(url);
      if (/Write|FeatureReport/.test(u) && opts && opts.body) {
        let b = opts.body;
        if (b instanceof Uint8Array || b instanceof ArrayBuffer) {
          const a = new Uint8Array(b);
          window.__hidlog.push(u.split('/').pop() + ' ' + Array.from(a).map(x => x.toString(16).padStart(2,'0')).join(' '));
        } else if (typeof b === 'string') {
          window.__hidlog.push(u.split('/').pop() + ' b64 ' + b);
        }
      }
    } catch (e) {}
    return of.apply(this, arguments);
  };
  return 'installed';
}
"""

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9444")
    pg = b.contexts[0].pages[0]
    cmd = sys.argv[1]
    if cmd == "install":
        print(pg.evaluate(HOOK))
    elif cmd == "dump":
        for line in pg.evaluate("() => { const l = window.__hidlog || []; window.__hidlog = []; return l; }"):
            print(line[:400])
    elif cmd == "screenshot":
        pg.screenshot(path=sys.argv[2])
    elif cmd == "eval":
        print(pg.evaluate(sys.argv[2]))
