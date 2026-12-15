param(
    [int]$Jobs = [Environment]::ProcessorCount,
    [ValidateSet("x64", "arm64")]
    [string]$Arch = $(if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { "arm64" } else { "x64" }),
    [switch]$Force
)

$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Upstream = if ($env:AMX_UPSTREAM_DIR) { $env:AMX_UPSTREAM_DIR } else { Join-Path $Root "..\AbsentMotion" }
$Skia = if ($env:SKIA_DIR) { $env:SKIA_DIR } else { Join-Path $Upstream "third_party\skia" }

# Auto-fetch pinned Skia commit + minimal externals via upstream tools/skia_sync.py
if (-not (Test-Path (Join-Path $Skia "BUILD.gn"))) {
    $bs = Get-Content (Join-Path $Upstream "tools\build_skia.sh") -ErrorAction SilentlyContinue
    $branch = (($bs | Select-String '^BRANCH=' | Select-Object -First 1) -replace '^BRANCH=', '').Trim()
    $commit = (($bs | Select-String '^COMMIT=' | Select-Object -First 1) -replace '^COMMIT=', '').Trim()
    if (-not $branch) { $branch = "chrome/m156" }
    Write-Host "[build_skia_windows] Fetching Skia (branch=$branch, commit=$commit) into $Skia ..."
    if (Test-Path $Skia) { Remove-Item -Recurse -Force $Skia }
    $fetched = $false
    if ($commit) {
        & git init -q $Skia
        & git -C $Skia remote add origin https://skia.googlesource.com/skia
        & git -C $Skia fetch -q --depth 1 origin $commit
        if ($LASTEXITCODE -eq 0) {
            & git -C $Skia checkout -q FETCH_HEAD
            if ($LASTEXITCODE -eq 0) { $fetched = $true }
        }
    }
    if (-not $fetched) {
        if (Test-Path $Skia) { Remove-Item -Recurse -Force $Skia }
        & git clone --depth 1 --branch $branch https://skia.googlesource.com/skia $Skia
        if ($LASTEXITCODE -ne 0) { throw "Failed to clone Skia." }
    }
}

if (-not (Test-Path (Join-Path $Skia "third_party\externals\icu")) -or -not (Test-Path (Join-Path $Skia "third_party\externals\harfbuzz"))) {
    Write-Host "[build_skia_windows] Syncing minimal Skia externals via tools/skia_sync.py ..."
    $py = if (Get-Command python.exe -ErrorAction SilentlyContinue) { "python.exe" } else { "py" }
    & $py (Join-Path $Upstream "tools\skia_sync.py") $Skia
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

$Out = if ($env:SKIA_OUT) { $env:SKIA_OUT } else { Join-Path $Skia "out\win-ft-$Arch" }
$ForceRebuild = $Force.IsPresent -or ($env:FORCE_REBUILD -eq "1")

function Get-StringSha256([string]$Text) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($Text)
    return ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace("-", "").ToLowerInvariant()
}

# Compute content hash (Skia commit + windows/skia-args.gn + skia patches + arch)
$skiaHead = (& git -C $Skia rev-parse HEAD 2>$null)
if (-not $skiaHead) { $skiaHead = "no-git" }
$hashInput = "$skiaHead`n$Arch`n"
$winArgsGn = Join-Path $Upstream "windows\skia-args.gn"
if (Test-Path $winArgsGn) { $hashInput += (Get-Content $winArgsGn -Raw) }
$patchDir = Join-Path $Upstream "tools\skia-patches"
if (Test-Path $patchDir) {
    Get-ChildItem $patchDir -Filter "*.patch" | Sort-Object Name | ForEach-Object {
        $hashInput += (Get-Content $_.FullName -Raw)
    }
}
$SkiaHash = Get-StringSha256 $hashInput
$HashMarker = Join-Path $Out ".amx_skia_hash"

if (-not $ForceRebuild -and (Test-Path (Join-Path $Out "skia.lib")) -and (Test-Path (Join-Path $Out "pathops.lib")) -and (Test-Path $HashMarker)) {
    if ((Get-Content $HashMarker -Raw).Trim() -eq $SkiaHash) {
        Write-Host "[build_skia_windows] Cache HIT - Skia static libs already built ($Out)"
        Get-Item (Join-Path $Out "skia.lib"), (Join-Path $Out "pathops.lib"), (Join-Path $Out "skparagraph.lib") -ErrorAction SilentlyContinue | Format-Table Name, Length
        exit 0
    }
}

# Locate Visual Studio Build Tools & LLVM clang-cl
$vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) {
    throw "Visual Studio Installer (vswhere.exe) not found. Install Visual Studio 2022 Build Tools with 'Desktop development with C++'."
}
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vs) { throw "Visual C++ Build Tools (VC.Tools.x86.x64) not found." }
$WinVc = Join-Path $vs "VC"

$ClangWin = $env:CLANG_WIN
if (-not $ClangWin) {
    $llvmDefault = Join-Path $env:ProgramFiles "LLVM"
    if (Test-Path (Join-Path $llvmDefault "bin\clang-cl.exe")) {
        $ClangWin = $llvmDefault
    } else {
        $clCmd = Get-Command clang-cl.exe -ErrorAction SilentlyContinue
        if ($clCmd) { $ClangWin = Split-Path -Parent (Split-Path -Parent $clCmd.Source) }
    }
}
if (-not $ClangWin -or -not (Test-Path (Join-Path $ClangWin "bin\clang-cl.exe"))) {
    throw "LLVM clang-cl.exe not found. Install via: winget install LLVM.LLVM"
}

# Locate gn.exe and ninja.exe
$GnExe = if ($env:GN) { $env:GN } else {
    $c = Get-Command gn.exe -ErrorAction SilentlyContinue
    if ($c) { $c.Source } elseif (Test-Path (Join-Path $Skia "bin\gn.exe")) { Join-Path $Skia "bin\gn.exe" } else { $null }
}
if (-not $GnExe) {
    Write-Host "[build_skia_windows] Fetching gn via Skia tools/git-sync-deps ..."
    Push-Location $Skia
    try {
        & python3 tools/git-sync-deps
        if ($LASTEXITCODE -ne 0) { & python tools/git-sync-deps }
    } finally { Pop-Location }
    if (Test-Path (Join-Path $Skia "bin\gn.exe")) { $GnExe = Join-Path $Skia "bin\gn.exe" }
}
if (-not $GnExe) { throw "gn.exe not found. Put gn.exe on PATH or set `$env:GN." }

$NinjaExe = (Get-Command ninja.exe -ErrorAction SilentlyContinue).Source
if (-not $NinjaExe) { throw "ninja.exe not found. Install via: winget install Ninja-build.Ninja" }

# Apply upstream Skia patches idempotently
if (Test-Path $patchDir) {
    Get-ChildItem $patchDir -Filter "*.patch" | Sort-Object Name | ForEach-Object {
        $p = $_.FullName
        & git -C $Skia apply --check $p 2>$null
        if ($LASTEXITCODE -eq 0) {
            & git -C $Skia apply $p
            if ($LASTEXITCODE -ne 0) { throw "Failed to apply patch $($_.Name)" }
        } else {
            & git -C $Skia apply --reverse --check $p 2>$null
            if ($LASTEXITCODE -ne 0) { throw "Cannot apply Skia patch $($_.Name)" }
        }
    }
}

New-Item -ItemType Directory -Force -Path $Out | Out-Null

# Optional sccache / ccache compiler wrapper
$wrapperLine = ""
if (Get-Command sccache.exe -ErrorAction SilentlyContinue) {
    $wrapperLine = 'cc_wrapper = "sccache"'
} elseif (Get-Command ccache.exe -ErrorAction SilentlyContinue) {
    $wrapperLine = 'cc_wrapper = "ccache"'
}

$clangEsc = $ClangWin.Replace("\", "/")
$vcEsc = $WinVc.Replace("\", "/")
$argsContent = @"
target_os = "win"
target_cpu = "$Arch"
clang_win = "$clangEsc"
win_vc = "$vcEsc"
$wrapperLine
$(Get-Content $winArgsGn -Raw)
"@
Set-Content -Path (Join-Path $Out "args.gn") -Value $argsContent -Encoding ASCII

Write-Host "[build_skia_windows] Generating ninja files in $Out ..."
& $GnExe gen $Out "--root=$Skia"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[build_skia_windows] Building Skia static libs with -j$Jobs ..."
& $NinjaExe -j $Jobs -C $Out skia pathops skparagraph skshaper skunicode_core skunicode_icu
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# Pack pathops.lib if ninja produced object files without an archive
$pathopsLib = Join-Path $Out "pathops.lib"
$pathopsObjs = Get-ChildItem (Join-Path $Out "obj\src\pathops") -Filter "*.obj" -ErrorAction SilentlyContinue
if (-not (Test-Path $pathopsLib) -and $pathopsObjs) {
    $llvmLib = Join-Path $ClangWin "bin\llvm-lib.exe"
    $archiver = if (Test-Path $llvmLib) { $llvmLib } else { "lib.exe" }
    & $archiver "/OUT:$pathopsLib" ($pathopsObjs | ForEach-Object { $_.FullName })
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Set-Content -Path $HashMarker -Value $SkiaHash -Encoding ASCII -NoNewline
Get-Item (Join-Path $Out "skia.lib"), (Join-Path $Out "pathops.lib"), (Join-Path $Out "skparagraph.lib") -ErrorAction SilentlyContinue | Format-Table Name, Length
Write-Host "[build_skia_windows] Done -> $Out"
