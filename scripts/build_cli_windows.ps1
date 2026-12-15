param(
    [int]$Jobs = [Environment]::ProcessorCount,
    [ValidateSet("x64", "arm64")]
    [string]$Arch = $(if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { "arm64" } else { "x64" }),
    [switch]$Force
)

$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Upstream = if ($env:AMX_UPSTREAM_DIR) { $env:AMX_UPSTREAM_DIR } else { Join-Path $Root "..\AbsentMotion" }
$Src = Join-Path $Upstream "shared\cpp"
$WinCompat = Join-Path $Upstream "windows\native\compat"
$Skia = if ($env:SKIA_DIR) { $env:SKIA_DIR } else { Join-Path $Upstream "third_party\skia" }
$Out = Join-Path $Root "build"
$ObjDir = Join-Path $Out "obj"
$HashDir = Join-Path $Out ".hash_cache"
$ForceRebuild = $Force.IsPresent -or ($env:FORCE_REBUILD -eq "1")

# Locate Skia static lib output directory (supports both win-ft-x64 and win-x64)
$SkiaOut = $env:SKIA_OUT
if (-not $SkiaOut) {
    foreach ($cand in @(
        (Join-Path $Skia "out\win-ft-$Arch"),
        (Join-Path $Skia "out\win-$Arch")
    )) {
        if (Test-Path (Join-Path $cand "skia.lib")) {
            $SkiaOut = $cand
            break
        }
    }
}
if (-not $SkiaOut -or -not (Test-Path (Join-Path $SkiaOut "skia.lib"))) {
    throw "Skia Windows static libs not found (skia.lib). Run .\scripts\build_skia_windows.ps1 first or set `$env:SKIA_OUT."
}

# Import Visual Studio x64/arm64 toolchain environment (Windows SDK + MSVC linker/libs)
$vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) {
    throw "Visual Studio Installer (vswhere.exe) not found. Install Visual Studio 2022 Build Tools with 'Desktop development with C++'."
}
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vs) { throw "Visual C++ Build Tools were not found." }
$vcvars = Join-Path $vs (if ($Arch -eq "arm64") { "VC\Auxiliary\Build\vcvarsarm64.bat" } else { "VC\Auxiliary\Build\vcvars64.bat" })
if (-not (Test-Path $vcvars)) { $vcvars = Join-Path $vs "VC\Auxiliary\Build\vcvars64.bat" }
cmd /c "`"$vcvars`" >nul && set" | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') {
        [Environment]::SetEnvironmentVariable($matches[1], $matches[2], 'Process')
    }
}

# Locate clang-cl.exe (matches upstream windows/build.ps1)
$ClangCl = Join-Path $env:ProgramFiles "LLVM\bin\clang-cl.exe"
if (-not (Test-Path $ClangCl)) {
    $cmd = Get-Command clang-cl.exe -ErrorAction SilentlyContinue
    if ($cmd) { $ClangCl = $cmd.Source }
}
if (-not (Test-Path $ClangCl)) {
    throw "LLVM clang-cl.exe not found. Install via: winget install LLVM.LLVM"
}

$CacheWrapper = $null
if (Get-Command sccache.exe -ErrorAction SilentlyContinue) {
    $CacheWrapper = (Get-Command sccache.exe).Source
    Write-Host "[build_cli_windows] Build cache: sccache + SHA-256 object hash cache"
} elseif (Get-Command ccache.exe -ErrorAction SilentlyContinue) {
    $CacheWrapper = (Get-Command ccache.exe).Source
    Write-Host "[build_cli_windows] Build cache: ccache + SHA-256 object hash cache"
} else {
    Write-Host "[build_cli_windows] Build cache: SHA-256 object hash cache (tip: install sccache or ccache for cross-branch speed)"
}

New-Item -ItemType Directory -Force -Path $ObjDir, $HashDir | Out-Null

$Flags = @(
    "/std:c++20", "/O2", "/MD", "/GR-", "/EHs-c-", "/utf-8", "/w",
    "/DNDEBUG", "/DSK_DISABLE_TRACING", "/DSK_R32_SHIFT=16",
    "/DXML_STATIC", "/DU_DISABLE_RENAMING=1", "/DU_STATIC_IMPLEMENTATION", "/DU_USING_ICU_NAMESPACE=0",
    "/DAM_FREETYPE_FILES=1", "/D_USE_MATH_DEFINES", "/DNOMINMAX",
    "/I$Src",
    "/I$WinCompat",
    "/I$Skia",
    "/I$Skia\third_party\externals\expat\expat\lib",
    "/I$Skia\third_party\externals\icu\source\common"
)

function Get-StringSha256([string]$Text) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($Text)
    return ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace("-", "").ToLowerInvariant()
}

# Hash compiler version + flags + shared headers once so header edits invalidate cleanly
$compilerVer = (& $ClangCl --version | Select-Object -First 1)
$hdrBuilder = New-Object System.Text.StringBuilder
[void]$hdrBuilder.AppendLine("$compilerVer")
[void]$hdrBuilder.AppendLine(($Flags -join "`n"))
Get-ChildItem $Src -Filter "*.h" | Sort-Object Name | ForEach-Object {
    [void]$hdrBuilder.AppendLine("$($_.Name):$((Get-FileHash $_.FullName -Algorithm SHA256).Hash)")
}
$HdrHash = Get-StringSha256 $hdrBuilder.ToString()

function Test-UnitNeedsBuild([string]$SrcFile, [string]$ObjFile, [string]$HashFile) {
    $srcHash = (Get-FileHash $SrcFile -Algorithm SHA256).Hash
    $cur = Get-StringSha256 "$HdrHash`n$srcHash"
    if (-not $ForceRebuild -and (Test-Path $ObjFile) -and (Test-Path $HashFile)) {
        if ((Get-Content $HashFile -Raw).Trim() -eq $cur) {
            return $null
        }
    }
    return $cur
}

function Invoke-Compile([string]$SrcFile, [string]$ObjFile) {
    $compileArgs = $Flags + @("/c", $SrcFile, "/Fo$ObjFile")
    if ($CacheWrapper) {
        & $CacheWrapper $ClangCl @compileArgs
    } else {
        & $ClangCl @compileArgs
    }
    if ($LASTEXITCODE -ne 0) { throw "Compilation failed for $SrcFile (exit=$LASTEXITCODE)" }
}

$EngineUnits = @(
    "camera", "depth", "drawing", "easing", "effects", "model", "motion", "particles",
    "pieces3d", "scene", "shapes", "styles", "text", "textanim", "warp", "xml"
)

$ToCompile = @()
$Skipped = 0
foreach ($unit in $EngineUnits) {
    $srcFile = Join-Path $Src "$unit.cpp"
    if (-not (Test-Path $srcFile)) { continue }
    $objFile = Join-Path $ObjDir "$unit.obj"
    $hashFile = Join-Path $HashDir "$unit.sha256"
    $nextHash = Test-UnitNeedsBuild $srcFile $objFile $hashFile
    if ($nextHash) {
        $ToCompile += [pscustomobject]@{ Src = $srcFile; Obj = $objFile; HashFile = $hashFile; NextHash = $nextHash }
    } else {
        $Skipped++
    }
}

$Compiled = 0
if ($ToCompile.Count -gt 0) {
    # Throttled parallel compile via Start-Process (works in PowerShell 5.1 & 7+)
    $running = New-Object System.Collections.ArrayList
    foreach ($item in $ToCompile) {
        while ($running.Count -ge [Math]::Max(1, $Jobs)) {
            $doneIdx = -1
            for ($i = 0; $i -lt $running.Count; $i++) {
                if ($running[$i].Proc.HasExited) { $doneIdx = $i; break }
            }
            if ($doneIdx -ge 0) {
                $entry = $running[$doneIdx]
                $running.RemoveAt($doneIdx)
                if ($entry.Proc.ExitCode -ne 0) {
                    throw "Compilation failed for $($entry.Item.Src) (exit=$($entry.Proc.ExitCode))"
                }
                Set-Content -Path $entry.Item.HashFile -Value $entry.Item.NextHash -Encoding ASCII -NoNewline
            } else {
                Start-Sleep -Milliseconds 50
            }
        }
        $exe = if ($CacheWrapper) { $CacheWrapper } else { $ClangCl }
        $argList = if ($CacheWrapper) {
            @($ClangCl) + $Flags + @("/c", $item.Src, "/Fo$($item.Obj)")
        } else {
            $Flags + @("/c", $item.Src, "/Fo$($item.Obj)")
        }
        $proc = Start-Process -FilePath $exe -ArgumentList $argList -NoNewWindow -PassThru
        [void]$running.Add([pscustomobject]@{ Proc = $proc; Item = $item })
        $Compiled++
    }
    foreach ($entry in $running) {
        $entry.Proc.WaitForExit()
        if ($entry.Proc.ExitCode -ne 0) {
            throw "Compilation failed for $($entry.Item.Src) (exit=$($entry.Proc.ExitCode))"
        }
        Set-Content -Path $entry.Item.HashFile -Value $entry.Item.NextHash -Encoding ASCII -NoNewline
    }
}
Write-Host "[build_cli_windows] Engine units: compiled=$Compiled, cached=$Skipped"

$AmxSrc = Join-Path $Root "src\amx_render.cpp"
$AmxObj = Join-Path $Out "amx_render.obj"
$AmxHashFile = Join-Path $HashDir "amx_render.sha256"
$AmxNext = Test-UnitNeedsBuild $AmxSrc $AmxObj $AmxHashFile
if ($AmxNext) {
    Write-Host "[build_cli_windows] Compiling src\amx_render.cpp ..."
    Invoke-Compile $AmxSrc $AmxObj
    Set-Content -Path $AmxHashFile -Value $AmxNext -Encoding ASCII -NoNewline
    $Compiled++
} else {
    Write-Host "[build_cli_windows] Cache HIT: src\amx_render.cpp"
}

$OutExe = Join-Path $Out "amx_render.exe"
if (-not $ForceRebuild -and $Compiled -eq 0 -and (Test-Path $OutExe)) {
    Write-Host "[build_cli_windows] Cache HIT: $OutExe is already up to date (skipped link)"
} else {
    $SkiaLibs = Get-ChildItem $SkiaOut -Filter "*.lib" | ForEach-Object { $_.FullName }
    $AllObjs = @($AmxObj) + (Get-ChildItem $ObjDir -Filter "*.obj" | ForEach-Object { $_.FullName })
    $WinLibs = @(
        "dwrite.lib", "d2d1.lib", "dxgi.lib", "d3d11.lib", "opengl32.lib",
        "windowscodecs.lib", "ole32.lib", "oleaut32.lib", "uuid.lib", "usp10.lib",
        "user32.lib", "gdi32.lib", "advapi32.lib", "shell32.lib", "shlwapi.lib"
    )
    $TmpExe = Join-Path $Out "amx_render.tmp.exe"
    Write-Host "[build_cli_windows] Linking $OutExe ..."
    $rsp = Join-Path $Out "link.rsp"
    $rspLines = @("/NOLOGO", "/OPT:REF", "/OPT:ICF", "/OUT:$TmpExe") +
        ($AllObjs | ForEach-Object { "`"$_`"" }) +
        ($SkiaLibs | ForEach-Object { "`"$_`"" }) +
        $WinLibs
    Set-Content -Path $rsp -Value $rspLines -Encoding ASCII
    & link.exe "@$rsp"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Move-Item -Force $TmpExe $OutExe
}

# Copy icudtl.dat next to amx_render.exe (required by Skia ICU text shaping on Windows)
foreach ($icuCand in @(
    (Join-Path $SkiaOut "icudtl.dat"),
    (Join-Path $Skia "out\win-$Arch\icudtl.dat"),
    (Join-Path $Skia "third_party\externals\icu\common\icudtl.dat")
)) {
    if (Test-Path $icuCand) {
        $dstIcu = Join-Path $Out "icudtl.dat"
        $srcItem = Get-Item $icuCand
        $dstItem = Get-Item $dstIcu -ErrorAction SilentlyContinue
        if (-not $dstItem -or $dstItem.Length -ne $srcItem.Length) {
            Copy-Item -Force $icuCand $dstIcu
            Write-Host "[build_cli_windows] Copied icudtl.dat -> $dstIcu"
        }
        break
    }
}

# Generate effects.txt with SHA-256 content-hash cache
$FxDir = Join-Path $Upstream "shared\assets\effects"
$FxHashFile = Join-Path $HashDir "effects_bundle.sha256"
$FxOut = Join-Path $Out "effects.txt"
$fxBuilder = New-Object System.Text.StringBuilder
Get-ChildItem $FxDir -File -Recurse -Depth 1 | Sort-Object FullName | ForEach-Object {
    [void]$fxBuilder.AppendLine("$($_.Name):$((Get-FileHash $_.FullName -Algorithm SHA256).Hash)")
}
$CurFxHash = Get-StringSha256 $fxBuilder.ToString()
if (-not $ForceRebuild -and (Test-Path $FxOut) -and (Test-Path $FxHashFile) -and ((Get-Content $FxHashFile -Raw).Trim() -eq $CurFxHash)) {
    Write-Host "[build_cli_windows] Cache HIT: $FxOut is up to date"
} else {
    Write-Host "[build_cli_windows] Generating effects bundle -> $FxOut ..."
    $py = if (Get-Command python.exe -ErrorAction SilentlyContinue) { "python.exe" } else { "py" }
    & $py (Join-Path $Root "amx") effects --bundle $FxOut
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Set-Content -Path $FxHashFile -Value $CurFxHash -Encoding ASCII -NoNewline
}

Get-Item $OutExe, $FxOut | Format-Table Name, Length
