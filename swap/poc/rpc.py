import json, urllib.request
def call(port, method, params=None, timeout=600):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/json_rpc",
        data=json.dumps({"jsonrpc": "2.0", "id": 0, "method": method, "params": params or {}}).encode(),
        headers={"Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=timeout))
    if "error" in r: raise RuntimeError(f"{method}: {r['error']}")
    return r["result"]
def other(port, path, params=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/{path}", data=json.dumps(params or {}).encode(),
        headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=600))
