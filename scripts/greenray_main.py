"""Entry point for the packaged build (PyInstaller runs this file).

A windowed Windows build has no console: sys.stdout is None. For
`GreenRay.exe --headless ...` the console output then goes to
logs/headless_output.txt next to the exe, so the packaged smoke test (and a
person) can read it.
"""
import sys


def _redirect_headless_output() -> None:
    if sys.stdout is not None or "--headless" not in sys.argv:
        return
    from greenray import config
    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    out = open(config.LOGS_DIR / "headless_output.txt", "w", encoding="utf-8")  # noqa: SIM115
    sys.stdout = sys.stderr = out


if __name__ == "__main__":
    _redirect_headless_output()
    from greenray.app import main
    code = main()
    if sys.stdout is not None:
        sys.stdout.flush()
    sys.exit(code)
