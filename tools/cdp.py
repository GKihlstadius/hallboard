"""Minimal CDP client for the vendor Electron app (port 9444): eval, screenshot, click, hook HID log.
    python tools/cdp.py eval "<js>" | shot <png> | click <x> <y> | hook | dump"""
import base64
import json
import sys
import urllib.request

import websocket

HOOK = r"""(() => {
  if (window.__hidlog) return 'already';
  window.__hidlog = [];
  const of = window.fetch;
  window.fetch = async function(url, opts) {
    try {
      const u = String(url && url.url || url);
      if (/Write|FeatureReport/.test(u) && opts && opts.body) {
        const a = new Uint8Array(opts.body instanceof ArrayBuffer ? opts.body : opts.body.buffer || opts.body);
        window.__hidlog.push(u.split('/').pop() + ' ' + Array.from(a).map(x => x.toString(16).padStart(2,'0')).join(' '));
      }
    } catch (e) { window.__hidlog.push('err ' + e); }
    return of.apply(this, arguments);
  };
  return 'installed';
})()"""


def page_ws():
    tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9444/json"))
    return [t for t in tabs if t["type"] == "page"][0]["webSocketDebuggerUrl"]


class CDP:
    def __init__(self):
        self.ws = websocket.create_connection(page_ws(), timeout=30)
        self.i = 0

    def call(self, method, **params):
        self.i += 1
        self.ws.send(json.dumps({"id": self.i, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == self.i:
                return m.get("result", m)

    def eval(self, js):
        r = self.call("Runtime.evaluate", expression=js, awaitPromise=True, returnByValue=True)
        return r.get("result", {}).get("value", r)

    def shot(self, path):
        d = self.call("Page.captureScreenshot", format="png")["data"]
        open(path, "wb").write(base64.b64decode(d))

    def click(self, x, y):
        for t in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=t, x=x, y=y, button="left", clickCount=1)


if __name__ == "__main__":
    c = CDP()
    cmd = sys.argv[1]
    if cmd == "eval":
        print(c.eval(sys.argv[2]))
    elif cmd == "shot":
        c.shot(sys.argv[2])
    elif cmd == "click":
        c.click(float(sys.argv[2]), float(sys.argv[3]))
    elif cmd == "clicktext":
        n = int(sys.argv[3]) if len(sys.argv) > 3 else 0
        r = c.eval("(() => { const els=[...document.querySelectorAll('*')].filter(e=>e.childElementCount===0 && e.textContent.trim()===%s); const e=els[%d]; if(!e) return null; const b=e.getBoundingClientRect(); return [b.x+b.width/2, b.y+b.height/2, els.length]; })()" % (json.dumps(sys.argv[2]), n))
        print(r)
        c.eval("(() => { const els=[...document.querySelectorAll('*')].filter(e=>e.childElementCount===0 && e.textContent.trim()===%s); const e=els[%d]; for (const t of ['mousedown','mouseup','click']) e.dispatchEvent(new MouseEvent(t,{bubbles:true,cancelable:true,view:window})); })()" % (json.dumps(sys.argv[2]), n))
    elif cmd == "clickpt":
        js = "(() => { const els=[...document.querySelectorAll('*')].filter(e=>e.childElementCount===0 && e.textContent.trim()===%s); const e=els[%d]; const b=e.getBoundingClientRect(); const x=b.x+b.width/2, y=b.y+b.height/2; const t=document.elementFromPoint(x,y); for (const ty of ['mousedown','mouseup','click']) t.dispatchEvent(new MouseEvent(ty,{bubbles:true,cancelable:true,view:window,clientX:x,clientY:y,button:0})); return t.tagName+'.'+(t.className.baseVal||t.className); })()"
        print(c.eval(js % (json.dumps(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 0)))
    elif cmd == "hook":
        print(c.eval(HOOK))
    elif cmd == "dump":
        for line in c.eval("(() => { const l = window.__hidlog || []; window.__hidlog = []; return l; })()") or []:
            print(line[:500])
