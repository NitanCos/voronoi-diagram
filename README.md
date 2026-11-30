# Voronoi Diagram — Divide-and-Conquer

English | [繁體中文](README.zh-TW.md)

A Python implementation of the planar Voronoi diagram built by divide-and-conquer, with a tkinter GUI that lets you step through every merge.
Term project for Design and Analysis of Algorithms at National Sun Yat-sen University.

## Features

- Two interchangeable engines that produce identical results:
  - **DCEL** (default): keeps each sub-diagram in a DCEL and only visits local structure during a merge. Overall O(n log n · log max(2, K)), where K is the number of cocircular sites at a single event; O(n log n) for points in general position.
  - **Baseline**: a direct implementation with O(n²) per merge, kept as a reference for comparison and testing.
- All topological decisions use exact integer arithmetic with no floating-point tolerance, so collinear, cocircular and duplicate points are handled correctly.
- Step-by-step view of each merge: the left and right sub-diagrams with their convex hulls, the hyperplane, and the result after the extra edges are erased.
- Reads multi-case input files; writes and reads result files.
- The program uses only the Python standard library at runtime.

## Requirements

- Python 3.14 and Tk 8.6 (an environment created with [Conda](https://docs.conda.io/) from `environment.yml` is recommended)
- pytest, numpy and scipy for the tests; PyInstaller for Windows packaging

```sh
conda env create --prefix ./envs --file environment.yml
conda activate ./envs
```

## Running

```sh
python main.py
```

The interface is in Traditional Chinese. Controls:

| Control | Description |
|---|---|
| Click the canvas | Add a point with integer coordinates (600×600, y axis points down) |
| Engine | Switch between 改良 (DCEL) and Baseline |
| 載入測資檔 (load input) / 下一組 (next case) | Load the first case of an input file; each press of 下一組 loads the next case, stopping at a case with 0 points |
| Step by step | Each merge pauses three times: before merging, with the hyperplane drawn, and after erasing |
| Run | Run to the end; press Clear to abort |
| Clear | Remove the points and reset the construction |
| 儲存輸出檔 (save output) | Save the result once construction is complete |
| 載入輸出檔（顯示） (load output) | Draw a result file directly without recomputing it |

On Linux a display is required (for example `DISPLAY=:0` under WSLg).

## File formats

**Input file**: each case starts with the number of points n, followed by n lines of `x y` (integers from 0 to 600). Lines starting with `#` are comments and blank lines are ignored; n = 0 ends the file.

```text
3
100 100
300 200
200 400
0
```

**Output file**:

- `P x y`: an input point, sorted by x, then y.
- `E x1 y1 x2 y2`: a Voronoi edge clipped to [0, 600]², with coordinates floored; each segment has x1 ≤ x2 (y1 ≤ y2 when x is equal), and segments are sorted by their coordinates.
  Collinear segments that meet end to end are merged into one.

See `data/official/` for examples.

## Testing

```sh
python -m pytest -q              # full suite (skips slow tests)
python -m pytest -q --run-slow   # include slow tests
DISPLAY=:0 python -m pytest -q tests/gui   # include GUI tests that open a window
```

The tests check results against an exact reference solution built with `fractions` and against scipy, and compare the two engines event by event.
`tests/gui/test_*_e2e_windows.py` runs on Windows only.

## Windows packaging

From the repository root on Windows:

```bat
packaging\build.bat
```

This uses PyInstaller to build a onedir executable plus a ready-to-distribute folder and zip in `Voronoi-Algorithm-dist\` next to the repository
(set the `VORONOI_DIST_DIR` environment variable to change it). The packaged program can check itself:

```bat
VoronoiDiagram.exe --selftest selftest.txt
```

The last line is `SELFTEST PASS` or `SELFTEST FAIL: <reason>`.

## Project structure

```text
main.py              entry point (--selftest runs the self-check)
voronoi/
  model.py           data types (Edge, VoronoiDiagram, merge events)
  geometry.py        vector and bisector operations
  exact.py           exact integer predicates
  hull.py            convex hull and bridges
  clip.py            canvas clipping and output segment merging
  io_formats.py      input and output file reading and writing
  engines/
    baseline.py      Baseline engine
    dcel.py          DCEL engine (_dcel_*.py are its internal modules)
gui/
  controller.py      interface state and actions (no tkinter dependency)
  app.py             tkinter interface
  theme.py           color and layout constants
tests/               unit, comparison and GUI tests
data/
  official/          input and output samples provided by the course (not MIT-licensed)
  custom/            degenerate and random test cases
  phase2/            named test cases for the DCEL engine
packaging/           PyInstaller configuration and build scripts
```

## API

```python
from voronoi.engines import dcel
from voronoi.io_formats import build_output, serialize_output

result = dcel.construct([(100, 100), (300, 200), (200, 400)])
print(serialize_output(build_output(result.diagram)), end="")
```

```text
P 100 100
P 200 400
P 300 200
E 0 300 150 250
E 150 250 275 0
E 150 250 600 475
```

`iter_construct(points)` returns a generator that yields a `BeforeMerge` and an `AfterMerge` event around each merge and returns a `VoronoiResult` at the end;
`construct(points)` returns the result directly. Both engines share the same interface.

## License

Released under the [MIT License](LICENSE). Copyright (c) 2026 [NitanCos](https://github.com/NitanCos).

The files in `data/official/` (sample inputs and outputs) were provided by the course and are not covered by this license.
