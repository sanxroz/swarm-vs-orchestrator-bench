#!/usr/bin/env python3
"""Relay SWE-bench instance images (Docker Hub) into the Cloudflare registry. Usage: copy_images.py <list.json> [--jobs 6]"""
import json, os, subprocess, sys, time, threading, concurrent.futures as cf
root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
acct = [l.split("=", 1)[1].strip() for l in open(f"{root}/.env") if l.startswith("CLOUDFLARE_ACCOUNT_ID=")][0]
sys.path.insert(0, os.path.dirname(__file__))
OVERRIDE = {"astropy__astropy-13236": "swe-astropy-13236"}
def short(i): return OVERRIDE.get(i) or "swe-" + i.replace("__", "-").replace("_", "-").lower()
_lock = threading.Lock(); _auth = {"t": 0}
AUTH = "/private/tmp/claude-501/skopeo-auth.json"
BLOBS = "/private/tmp/claude-501/blobs"
def auth():
    """Shared registry auth file, refreshed every 8 minutes (temp push credentials; never put on a command line)."""
    with _lock:
        if time.time() - _auth["t"] > 480:
            p = subprocess.run(["npx", "-y", "wrangler", "containers", "registries", "credentials", "registry.cloudflare.com", "--push", "--pull", "--json"], cwd=f"{root}/driver/worker", capture_output=True, text=True)
            pw = json.loads(p.stdout)["password"]
            import base64
            tok = base64.b64encode(f"v1:{pw}".encode()).decode()
            fd = os.open(AUTH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f: json.dump({"auths": {"registry.cloudflare.com": {"auth": tok}}}, f)
            _auth["t"] = time.time()
    return AUTH
def dest(i): return f"docker://registry.cloudflare.com/{acct}/{short(i)}:v1"
def exists(i, af):
    return subprocess.run(["skopeo", "inspect", "--authfile", af, dest(i)], capture_output=True).returncode == 0
def copy(item):
    """Two stages: Docker Hub -> local dir, then dir -> Cloudflare registry (uploading from disk avoids stalled uploads)."""
    import shutil
    i, src = item["instance_id"], "docker://" + item["image"]
    tmp = f"/private/tmp/claude-501/imgs/{i}"
    err = ""
    for attempt in range(3):
        af = auth()
        if exists(i, af): return i, "exists", 0
        t = time.time()
        try:
            if not os.path.exists(tmp + "/.done"):
                shutil.rmtree(tmp, ignore_errors=True)
                p = subprocess.run(["skopeo", "copy", "--override-os", "linux", "--override-arch", "amd64", "--retry-times", "3", "--dest-shared-blob-dir", BLOBS, src, "oci:" + tmp + ":v"], capture_output=True, text=True)
                if p.returncode != 0: err = "pull: " + p.stderr[-300:]; continue
                open(tmp + "/.done", "w").close()
            p = subprocess.run(["skopeo", "copy", "--dest-authfile", af, "--retry-times", "3", "--src-shared-blob-dir", BLOBS, "oci:" + tmp + ":v", dest(i)], capture_output=True, text=True)
            if p.returncode == 0:
                shutil.rmtree(tmp, ignore_errors=True)
                return i, "copied", round(time.time() - t)
            err = "push: " + p.stderr[-300:]
        except Exception as e:
            err = repr(e)
    return i, "FAILED " + err, 0
if __name__ == "__main__":
    items = json.load(open(sys.argv[1])); jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 6
    with cf.ThreadPoolExecutor(jobs) as ex:
        for i, st, secs in ex.map(copy, items): print(i, st, secs, flush=True)
