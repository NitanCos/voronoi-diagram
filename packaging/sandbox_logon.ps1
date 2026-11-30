# Copyright (c) 2026 NitanCos
# NSYSU Design and Analysis of Algorithms - Term Project: Voronoi Diagram (Divide-and-Conquer)
#
# Windows Sandbox LogonCommand (Phase 3A, P3-D3). packaging\sandbox_selftest.py copies this file into the
# read-only inputs folder; it runs once at logon inside the sandbox (no Python, no conda).
# 1. Records the environment (OS, whether python/conda are on PATH).
# 2. Runs the delivered exe (onedir, P3-D6) twice with --selftest: first = cold start incl. Defender scan, second = warm.
# 3. Simulates a browser download: copies the zip to the desktop and adds Zone.Identifier (ZoneId=3), extracts it
#    with the Explorer zip handler (Shell.Application, which propagates the Mark of the Web like "Extract All"),
#    records the marks on the extracted files and runs the extracted exe with --selftest.
#    That run uses CreateProcess (UseShellExecute = false), which does not show SmartScreen; the SmartScreen
#    prompt on double-click is a manual check.
# ASCII only: Windows PowerShell 5.1 reads BOM-less scripts with the ANSI code page.

param([string]$Desktop = 'C:\Users\WDAGUtilityAccount\Desktop')  # override only for a host dry run

$ErrorActionPreference = 'Continue'
$desktop = $Desktop
$result = Join-Path $desktop 'result'
$log = Join-Path $result 'logon.txt'

function Log([string]$text) { Add-Content -LiteralPath $log -Value $text -Encoding UTF8 }
function NowMs { [DateTimeOffset]::Now.ToUnixTimeMilliseconds() }
function Zone([string]$path) {
    $zone = Get-Content -LiteralPath $path -Stream Zone.Identifier -ErrorAction SilentlyContinue
    if ($zone) { return ($zone -join ';') } else { return 'none' }
}

Log ('logon_start_epoch_ms=' + (NowMs))
try {
    $os = Get-CimInstance Win32_OperatingSystem
    Log ('os=' + $os.Caption + ' ' + $os.Version)
    foreach ($name in 'python', 'python3', 'py', 'conda') {
        $found = @(Get-Command $name -All -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
        Log ($name + '_on_path=' + ($(if ($found.Count) { $found -join ';' } else { 'none' })))
    }

    $exe = Join-Path $desktop 'VoronoiDiagram\bin\VoronoiDiagram\VoronoiDiagram.exe'
    foreach ($run in 1, 2) {
        $out = Join-Path $result ($(if ($run -eq 1) { 'selftest.txt' } else { 'selftest_2.txt' }))
        Log ('run' + $run + '_launch_epoch_ms=' + (NowMs))
        $watch = [Diagnostics.Stopwatch]::StartNew()
        $process = Start-Process -FilePath $exe -ArgumentList '--selftest', ('"' + $out + '"') -Wait -PassThru
        Log ('run' + $run + '_exit=' + $process.ExitCode + ' wall_s=' + [math]::Round($watch.Elapsed.TotalSeconds, 2))
    }

    $zip = Join-Path $desktop 'VoronoiDiagram.zip'
    Copy-Item -LiteralPath (Join-Path $desktop 'inputs\VoronoiDiagram.zip') -Destination $zip -Force
    Set-Content -LiteralPath $zip -Stream Zone.Identifier -Value @('[ZoneTransfer]', 'ZoneId=3', 'HostUrl=about:internet')
    Log ('zip_zone_identifier=' + (Zone $zip))

    $extract = Join-Path $desktop 'downloaded'
    New-Item -ItemType Directory -Path $extract -Force | Out-Null
    $expected = 0
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [IO.Compression.ZipFile]::OpenRead($zip)
    try { $expected = @($archive.Entries | Where-Object { $_.Name -ne '' }).Count } finally { $archive.Dispose() }
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $shell = New-Object -ComObject Shell.Application
    $shell.NameSpace($extract).CopyHere($shell.NameSpace($zip).Items(), 0x14)  # 0x4 no progress UI, 0x10 yes to all
    $count = 0
    while ($watch.Elapsed.TotalSeconds -lt 300) {
        $count = @(Get-ChildItem -LiteralPath $extract -Recurse -File -ErrorAction SilentlyContinue).Count
        if ($count -ge $expected) { break }
        Start-Sleep -Milliseconds 500
    }
    Start-Sleep -Seconds 2
    Log ('extract_files=' + $count + '/' + $expected + ' extract_s=' + [math]::Round($watch.Elapsed.TotalSeconds, 2))
    $root = Join-Path $extract 'VoronoiDiagram'
    $downloadedExe = Join-Path $root 'bin\VoronoiDiagram\VoronoiDiagram.exe'
    Log ('extracted_exe_zone=' + (Zone $downloadedExe))
    Log ('extracted_run_bat_zone=' + (Zone (Join-Path $root 'run.bat')))

    $out = Join-Path $result 'selftest_download.txt'
    $info = New-Object Diagnostics.ProcessStartInfo
    $info.FileName = $downloadedExe
    $info.Arguments = '--selftest "' + $out + '"'
    $info.UseShellExecute = $false
    Log ('run3_launch_epoch_ms=' + (NowMs))
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $process = [Diagnostics.Process]::Start($info)
    if ($process.WaitForExit(180000)) {
        Log ('run3_exit=' + $process.ExitCode + ' wall_s=' + [math]::Round($watch.Elapsed.TotalSeconds, 2))
    } else {
        Log 'run3_exit=timeout'
        $process.Kill()
    }
}
catch {
    Log ('error=' + $_)
}
Log 'done'
