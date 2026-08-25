# AGENTS.md

## Cursor Cloud specific instructions

This repo (`Adafruit_Learning_System_Guides`) is a large collection of standalone
CircuitPython / Python / Arduino example programs, one per subdirectory. There is
no single "app"; the developer-facing workflows are (1) Pylint linting of Python
code and (2) individual host-side Python tools such as `Pixel_Enhance/`.

### Tooling / dependencies

- Python 3 (3.12 in this environment). Dev deps are installed with `pip --user`
  (`pylint`, `Pillow`); `~/.local/bin` is on `PATH` in login shells. If `pylint`
  is ever not found on `PATH`, invoke it as `python3 -m pylint` instead.
- CI (`.github/workflows/githubci.yml`) pins `pylint==2.7.1`, but that version
  does not install on Python 3.12, so a modern pylint (4.x) is used locally.
  Consequence: modern pylint prints `useless/unknown-option-value` warnings for
  a few removed message IDs in `.pylintrc`, and may flag newer checks
  (e.g. `too-many-positional-arguments`) that 2.7.1 would not. These are tooling
  drift, not real regressions.

### Lint (primary CI check)

- Repo-wide entrypoint: `./pylint_check.sh` (optionally scoped to a dir, e.g.
  `./pylint_check.sh Pixel_Enhance`). It lints all `*.py` under the given paths
  and skips any directory containing a `.circuitpython.skip` marker file.
- License headers are checked separately by `python3 SPDX.py` (SPDX job in CI).
- Arduino compilation (the `arduino` CI job) requires the external
  `adafruit/ci-arduino` repo + `arduino-cli` + board packages and is not set up
  here; it is heavy and hardware-toolchain specific.

### Pixel_Enhance (representative runnable Python tool)

- Host-side Pillow tool that enhances an image without changing its dimensions.
- It carries a `.circuitpython.skip`, so `pylint_check.sh` does NOT lint it; lint
  it explicitly with `python3 -m pylint Pixel_Enhance/*.py` if needed.
- Run tests: `cd Pixel_Enhance && python3 test_pixel_enhance.py` (unittest).
- Run the app: `cd Pixel_Enhance && python3 enhance.py demo` or
  `python3 enhance.py <input.png> --compare out_compare.png -o out.png`.
- Pillow 12 prints `Image.getdata deprecated` warnings; harmless.
