@echo off
rem Phase 3A build: PyInstaller onedir app (P3-D6), delivery folder, zip and local selftest.
rem Usage (from repo root): packaging\build.bat
rem Requires the Conda environment .\envs (environment.yml, includes pyinstaller=6.22.3).
rem Output goes OUTSIDE the repo (F-P1): %VORONOI_DIST_DIR% if set, otherwise ..\Voronoi-Algorithm-dist
rem (same rule as default_output_dir() in packaging\make_delivery.py; exported so the Python steps agree).
rem No goto labels: the repo stores this file with LF line endings (.gitattributes eol=lf).
setlocal
cd /d "%~dp0.."
if defined VORONOI_DIST_DIR (
  set "OUT=%VORONOI_DIST_DIR%"
) else (
  for %%I in ("%CD%\..") do set "OUT=%%~fI\Voronoi-Algorithm-dist"
)
set "VORONOI_DIST_DIR=%OUT%"
echo [build] start %DATE% %TIME%
echo [build] output: %OUT%

echo [1/3] PyInstaller (onedir): %OUT%\pyinstaller\VoronoiDiagram\VoronoiDiagram.exe
call conda run --no-capture-output --prefix .\envs python -X utf8 -m PyInstaller --noconfirm --clean --distpath "%OUT%\pyinstaller" --workpath "%OUT%\build" packaging\VoronoiDiagram.spec
if errorlevel 1 (echo [build] FAILED at PyInstaller & exit /b 1)

echo [2/3] delivery folder and zip: %OUT%\VoronoiDiagram\, %OUT%\VoronoiDiagram.zip
call conda run --no-capture-output --prefix .\envs python -X utf8 packaging\make_delivery.py
if errorlevel 1 (echo [build] FAILED at make_delivery & exit /b 1)

echo [3/3] selftest of the delivered exe: %OUT%\selftest_local.txt
start "" /wait "%OUT%\VoronoiDiagram\bin\VoronoiDiagram\VoronoiDiagram.exe" --selftest "%OUT%\selftest_local.txt"
if errorlevel 1 (type "%OUT%\selftest_local.txt" & echo [build] FAILED at selftest & exit /b 1)
type "%OUT%\selftest_local.txt"

echo [build] done %DATE% %TIME%
exit /b 0
