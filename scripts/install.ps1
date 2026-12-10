# Private Windows runtime, without administrator access or system Python.
param([switch]$Launch,[switch]$Core,[switch]$RuntimeOnly)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Runtime = Join-Path $Root '.relay-runtime'
$Version = '0.13.13'
$Architecture = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()
switch ($Architecture) {
  'X64' { $Target='x86_64-pc-windows-msvc'; $Digest='b656d0fee47bfac6d2656743c74131b248aaadcfa7359fa0b0c05b07d8ed576a' }
  'Arm64' {
    if (-not $Core -and -not $RuntimeOnly) { throw 'Native Windows ARM speech wheels are not supported. Use -Core for text formatting or the browser version.' }
    $Target='aarch64-pc-windows-msvc'; $Digest='c01879cbb34ff21add63abe9a3ff44ce164eebf630b559b9a0fc3776604a86b9'
  }
  default { throw 'This application requires a supported 64-bit Windows system.' }
}
$Tools=Join-Path $Runtime "tools/$Version/$Target"
New-Item -ItemType Directory -Force -Path $Tools | Out-Null
$Uv=Join-Path $Tools 'uv.exe'
if (-not (Test-Path -LiteralPath $Uv -PathType Leaf)) {
  $Tmp=Join-Path $Runtime ('.download-'+[Guid]::NewGuid().ToString('N'))
  New-Item -ItemType Directory -Path $Tmp | Out-Null
  try {
    $Archive=Join-Path $Tmp 'uv.zip'
    Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/astral-sh/uv/releases/download/$Version/uv-$Target.zip" -OutFile $Archive
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $Archive).Hash.ToLowerInvariant() -ne $Digest) { throw 'Runtime download checksum mismatch.' }
    Expand-Archive -LiteralPath $Archive -DestinationPath $Tmp
    $MatchesFound=@(Get-ChildItem -LiteralPath $Tmp -Recurse -File -Filter uv.exe)
    if ($MatchesFound.Count -ne 1) { throw 'Unexpected runtime archive layout.' }
    Move-Item -LiteralPath $MatchesFound[0].FullName -Destination $Uv -Force
  } finally { Remove-Item -LiteralPath $Tmp -Recurse -Force }
}
$env:UV_PYTHON_INSTALL_DIR=Join-Path $Runtime 'python'
$env:UV_CACHE_DIR=Join-Path $Runtime 'cache'
$env:UV_PYTHON_BIN_DIR=Join-Path $Runtime 'bin'
$env:UV_PYTHON_INSTALL_BIN='0'
$env:UV_NO_CONFIG='1'
$env:UV_NO_PROGRESS='1'
& $Uv python install 3.12 --no-bin | Out-Host
if ($LASTEXITCODE -ne 0) { throw 'Could not provision the private Python runtime.' }
$Python=(& $Uv python find --managed-python --system 3.12 | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or -not $Python.StartsWith($env:UV_PYTHON_INSTALL_DIR+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) { throw 'Private interpreter path validation failed.' }
if ($RuntimeOnly) { Write-Output $Python; exit 0 }
$Arguments=@((Join-Path $Root 'scripts/install.py'))
if ($Launch) { $Arguments+='--launch' }
if ($Core) { $Arguments+='--core' }
Push-Location $Root
try { & $Python @Arguments; exit $LASTEXITCODE } finally { Pop-Location }
