"""Launch a packaged helper on a temporary port and check all page dependencies."""
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
url = f"http://127.0.0.1:{port}"
proc = subprocess.Popen([str(Path(sys.argv[1]).resolve())], env=dict(os.environ, HELPER_PORT=str(port), ROSTER_HEADLESS="1"))
try:
    for attempt in range(60):
        if proc.poll() is not None:
            raise RuntimeError("Helper exited early")
        try:
            with urllib.request.urlopen(url+"/ping", timeout=1) as r:
                assert b'"helper": true' in r.read()
            break
        except OSError:
            time.sleep(.5)
    else:
        raise RuntimeError("Helper did not start")
    for path in ["index.html","af-sets-data.js","backup-format.js","sync-policy.js","allocation-search.js"]:
        with urllib.request.urlopen(url+"/"+path, timeout=3) as r:
            assert r.read()==Path(path).read_bytes(),path
    urllib.request.urlopen(url+"/shutdown",data=b"",timeout=3).close()
    assert proc.wait(timeout=10)==0
finally:
    if proc.poll() is None:
        proc.terminate()
print("Package checks passed")
