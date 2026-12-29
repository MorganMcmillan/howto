"""Check --run-previous without calling Claude: python3 test_howto.py"""
import os
import subprocess
import tempfile
import time
from pathlib import Path

with tempfile.TemporaryDirectory() as cache:
    env = {**os.environ, "XDG_CACHE_HOME": cache}
    run = lambda: subprocess.run(["howto", "--run-previous"], env=env, capture_output=True, text=True)
    assert "no saved commands" in run().stderr

    saved = Path(cache, "howto", "previous.sh")
    saved.parent.mkdir()
    saved.write_text("echo ran\n")
    assert run().stdout == "ran\n"

    saved.write_text("false\necho ran\n")
    result = run()
    assert result.returncode != 0 and result.stdout == ""  # stops at the first failure

    saved.write_text("echo ran\n")
    old = time.time() - 301
    os.utime(saved, (old, old))
    result = run()
    assert result.returncode != 0 and result.stdout == "" and "5 minutes" in result.stderr
print("ok")
