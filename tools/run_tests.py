"""Run the framework's tests on PostgreSQL.

    python tools/run_tests.py            # every package
    python tools/run_tests.py test_pipeline
"""
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TESTS = ROOT / "packages" / "kernel" / "tests"


def main() -> int:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "tools"), str(TESTS), env.get("PYTHONPATH", "")])
    labels = sys.argv[1:] or [str(TESTS)]
    cmd = [sys.executable, "-m", "django", "test", "--settings=testproject.settings", "--noinput",
           "--top-level-directory", str(TESTS), *labels]
    return subprocess.run(cmd, env=env, cwd=ROOT).returncode


if __name__ == "__main__":
    sys.exit(main())
