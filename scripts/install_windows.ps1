param(
    [switch]$Pip,
    [switch]$Skill,
    [string]$SkillDir = "",
    [switch]$Plugin,
    [switch]$All,
    [string]$Target = "auto",
    [string]$Workspace = "",
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

if ($Pip) {
    $py = if (Get-Command py.exe -ErrorAction SilentlyContinue) { "py" } else { "python" }
    Write-Host "[amx install] Installing editable Python package via pip ..."
    & $py -m pip install -e $Root
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $parts = @()
    if ($userPath) { $parts = $userPath -split ";" | Where-Object { $_ -ne "" } }
    if ($parts -notcontains $Root) {
        $newPath = ($parts + $Root) -join ";"
        [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
        $env:Path = "$env:Path;$Root"
        Write-Host "[amx install] Added '$Root' to User PATH (amx.cmd is now available globally)."
        Write-Host "[amx install] Restart your terminal if running in another window."
    } else {
        Write-Host "[amx install] '$Root' is already in User PATH."
    }
}

if ($Skill -or $SkillDir -ne "") {
    $dst = if ($SkillDir -ne "") { $SkillDir } else { Join-Path $HOME ".gemini\config\skills\absentcli" }
    $parent = Split-Path -Parent $dst
    if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    if (Test-Path $dst) { Remove-Item -Recurse -Force $dst }
    Copy-Item -Recurse -Force (Join-Path $Root "skills\absentcli") $dst
    Write-Host "[amx install] Installed skill -> $dst"
}

if ($Plugin -or $All -or $Workspace -ne "" -or $Uninstall -or $Target -ne "auto") {
    $py = if (Get-Command py.exe -ErrorAction SilentlyContinue) { "py" } else { "python" }
    $effTarget = if ($All) { "all" } else { $Target }
    $pArgs = @("-m", "amx_cli", "install-plugin", "--target", $effTarget)
    if ($Workspace -ne "") { $pArgs += @("--workspace", $Workspace) }
    if ($Uninstall) { $pArgs += "--uninstall" }
    $env:PYTHONPATH = $Root
    & $py @pArgs
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "[amx install] Test: amx --version"
