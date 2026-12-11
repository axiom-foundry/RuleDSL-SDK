param(
    [Parameter(Mandatory = $true)]
    [string]$EngineBin,
    [Parameter(Mandatory = $true)]
    [string]$CompilerBin,
    [Parameter(Mandatory = $true)]
    [string]$EngineSourceSha,
    [Parameter(Mandatory = $true)]
    [string]$SdkSourceSha,
    [string]$EngineImportLib = "",
    [string]$Out = "",
    [ValidateSet("Evaluation", "Commercial")]
    [string]$BundleType = "Evaluation",
    [bool]$EmitManifests = $true
)

$ErrorActionPreference = "Stop"
$onWindows = ($env:OS -eq "Windows_NT")

function Test-DependsOnDebugRuntime {
    param([string]$BinaryPath)

    if (-not $onWindows) {
        return $false
    }

    $pattern = 'MSVCP140D\.dll|VCRUNTIME140D\.dll|VCRUNTIME140_1D\.dll|ucrtbased\.dll'
    $dumpbin = Get-Command dumpbin.exe -ErrorAction SilentlyContinue
    if ($dumpbin) {
        $output = & $dumpbin.Source /dependents $BinaryPath 2>$null
        $text = ($output -join "`n")
        return ($text -match $pattern)
    }

    # Fallback: inspect binary bytes for debug runtime import names.
    $bytes = [System.IO.File]::ReadAllBytes($BinaryPath)
    $ascii = [System.Text.Encoding]::ASCII.GetString($bytes)
    return ($ascii -match $pattern)
}

function Get-RelativePathNormalized {
    param(
        [string]$Root,
        [string]$FullPath
    )

    $rootFull = [System.IO.Path]::GetFullPath($Root)
    $pathFull = [System.IO.Path]::GetFullPath($FullPath)

    if (-not $rootFull.EndsWith([System.IO.Path]::DirectorySeparatorChar)) {
        $rootFull += [System.IO.Path]::DirectorySeparatorChar
    }

    $rootUri = [System.Uri]::new($rootFull)
    $pathUri = [System.Uri]::new($pathFull)
    $relUri = $rootUri.MakeRelativeUri($pathUri)
    $rel = [System.Uri]::UnescapeDataString($relUri.ToString())
    return $rel.Replace('\\', '/')
}

function Get-Sha256Hex {
    param([string]$Path)
    $hash = Get-FileHash -Algorithm SHA256 -Path $Path
    return $hash.Hash.ToLowerInvariant()
}

function Get-SortedOrdinal {
    param([string[]]$Items)

    $list = [System.Collections.Generic.List[string]]::new()
    foreach ($item in $Items) {
        $list.Add([string]$item)
    }
    $list.Sort([System.StringComparer]::Ordinal)
    return @($list)
}

function Assert-FullLowerCommitSha {
    param(
        [string]$Name,
        [string]$Value
    )

    if (-not [System.Text.RegularExpressions.Regex]::IsMatch(
        $Value,
        '^[0-9a-f]{40}$',
        [System.Text.RegularExpressions.RegexOptions]::CultureInvariant
    )) {
        throw "$Name must be an exact lowercase 40-hex Git commit SHA"
    }
}

function Get-VersionDefineValue {
    param(
        [string]$HeaderPath,
        [string]$DefineName
    )

    if (-not (Test-Path $HeaderPath)) {
        return "UNKNOWN"
    }

    $pattern = '^\s*#define\s+' + [regex]::Escape($DefineName) + '\s+"([^"]+)"\s*$'
    $line = Get-Content $HeaderPath | Where-Object { $_ -match $pattern } | Select-Object -First 1
    if (-not $line) {
        return "UNKNOWN"
    }

    if ($line -match $pattern) {
        return $Matches[1]
    }
    return "UNKNOWN"
}

function Get-RuledslcVersionInfo {
    param([string]$CompilerPath)

    $output = & $CompilerPath --version 2>&1
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "ruledslc --version failed with exit code $exitCode"
    }

    $lines = @($output | ForEach-Object { $_.ToString().TrimEnd() } | Where-Object { $_ -ne "" })
    if ($lines.Count -eq 0) {
        throw "ruledslc --version returned empty output"
    }

    $full = $lines -join "`n"
    $first = $lines[0]

    $langVersion = "UNKNOWN"
    $axbcVersion = "UNKNOWN"
    $abiLevel = "UNKNOWN"

    if ($first -match "lang=([^;\)]+)") {
        $langVersion = $Matches[1].Trim()
    }
    if ($first -match "axbc=([^;\)]+)") {
        $axbcVersion = $Matches[1].Trim()
    }
    if ($first -match "abi=([^;\)]+)") {
        $abiLevel = $Matches[1].Trim()
    }

    return [ordered]@{
        full         = $full
        primary_line = $first
        lang_version = $langVersion
        axbc_version = $axbcVersion
        abi_level    = $abiLevel
    }
}

function Get-GitShortHash {
    param([string]$RepoRoot)

    $git = Get-Command git -ErrorAction SilentlyContinue
    if (-not $git) {
        return "UNKNOWN"
    }
    $hash = & $git.Source -C $RepoRoot rev-parse --short HEAD 2>$null
    if ($LASTEXITCODE -ne 0) {
        return "UNKNOWN"
    }
    return $hash.Trim()
}

# Forward slashes resolve on both Windows and Unix; "..\.." would be a literal
# (non-separator) path component on PowerShell/Linux and break the build.
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
if (-not $Out) {
    $Out = Join-Path $repoRoot "bundle"
}

Assert-FullLowerCommitSha -Name "EngineSourceSha" -Value $EngineSourceSha
Assert-FullLowerCommitSha -Name "SdkSourceSha" -Value $SdkSourceSha

$EngineBin = (Resolve-Path $EngineBin).Path
$CompilerBin = (Resolve-Path $CompilerBin).Path
if ($EngineImportLib) {
    $EngineImportLib = (Resolve-Path $EngineImportLib).Path
}

if (-not (Test-Path $EngineBin)) {
    throw "Engine binary not found: $EngineBin"
}
if (-not (Test-Path $CompilerBin)) {
    throw "Compiler binary not found: $CompilerBin"
}
if ($EngineImportLib -and -not (Test-Path $EngineImportLib)) {
    throw "Engine import library not found: $EngineImportLib"
}

$debugEngine = Test-DependsOnDebugRuntime -BinaryPath $EngineBin
if ($debugEngine -eq $true) {
    throw "Engine binary appears to depend on debug runtime; provide a release binary: $EngineBin"
}
$debugCompiler = Test-DependsOnDebugRuntime -BinaryPath $CompilerBin
if ($debugCompiler -eq $true) {
    throw "Compiler binary appears to depend on debug runtime; provide a release binary: $CompilerBin"
}

$outRoot = [System.IO.Path]::GetFullPath($Out)
if (Test-Path $outRoot) {
    Remove-Item -Recurse -Force $outRoot
}

$includeOut = Join-Path $outRoot "include"
$binOut = Join-Path $outRoot "bin"
$docsOut = Join-Path $outRoot "docs"
$examplesOut = Join-Path $outRoot "examples"
$bindingsOut = Join-Path $outRoot "bindings"
$manifestsOut = Join-Path $outRoot "manifests"

New-Item -ItemType Directory -Force -Path $includeOut, $binOut, $docsOut, $examplesOut, $bindingsOut | Out-Null

Copy-Item -Recurse -Force (Join-Path $repoRoot "include/*") $includeOut
Copy-Item -Force $EngineBin (Join-Path $binOut ([System.IO.Path]::GetFileName($EngineBin)))
$compilerOutName = "ruledslc" + [System.IO.Path]::GetExtension($CompilerBin)
Copy-Item -Force $CompilerBin (Join-Path $binOut $compilerOutName)

if ($EngineImportLib) {
    Copy-Item -Force $EngineImportLib (Join-Path $binOut ([System.IO.Path]::GetFileName($EngineImportLib)))
}

$docFiles = @(
    "docs/rule_cookbook.md",
    "docs/quickstart.md",
    "docs/replay_contract.md",
    "docs/errors.md",
    "docs/troubleshooting.md",
    "docs/bytecode_workflow_v1_0.md",
    "docs/compiler/ruledslc_contract.md",
    "docs/compiler/authenticity_policy.md",
    "docs/compatibility_matrix.md",
    "docs/language/spec_v1_0.md",
    "docs/language/grammar_v1_0.md",
    "docs/language/lexical_core_v1_0.md",
    "docs/language/numeric_model_v1_0.md",
    "docs/language/status_v1_0.md"
)

foreach ($rel in $docFiles) {
    $src = Join-Path $repoRoot $rel
    if (-not (Test-Path $src)) {
        throw "Missing required doc: $src"
    }
    $dst = Join-Path $docsOut ($rel -replace '^docs[/\\]', '')
    $dstDir = Split-Path -Parent $dst
    New-Item -ItemType Directory -Force -Path $dstDir | Out-Null
    Copy-Item -Force $src $dst
}

$exampleDirs = @("01_risk_scoring", "02_threshold_gate", "03_temporal_rule", "04_kyc_compliance", "05_velocity_limit")
$exampleFiles = @("rules.rule", "main.c", "README.md", "expected_output.txt")
foreach ($name in $exampleDirs) {
    $src = Join-Path $repoRoot (Join-Path "examples" $name)
    if (-not (Test-Path $src)) {
        throw "Missing required example folder: $src"
    }
    $dstRoot = Join-Path $examplesOut $name
    New-Item -ItemType Directory -Force -Path $dstRoot | Out-Null
    foreach ($file in $exampleFiles) {
        $filePath = Join-Path $src $file
        if (-not (Test-Path $filePath)) {
            throw "Missing required example file: $filePath"
        }
        Copy-Item -Force $filePath (Join-Path $dstRoot $file)
    }
}

$exactPolicy = "02_threshold_gate/exact_minor_units.rule"
Copy-Item -Force (Join-Path $repoRoot "examples/$exactPolicy") (Join-Path $examplesOut $exactPolicy)

# --- examples/c (C API usage; quickstart.md references examples/c/minimal_eval.c) ---
# Ship the full examples/c set so a bundle-only customer can follow every documented
# C path (quickstart build + the example smoke set) against the shipped binaries.
$examplesCOut = Join-Path $examplesOut "c"
New-Item -ItemType Directory -Force -Path $examplesCOut | Out-Null
$exampleCFiles = @(
    "minimal_eval.c",
    "batch_eval.c",
    "error_handling.c",
    "output_fields.c",
    "unknown_error_code.c",
    "malformed_bytecode.c"
)
foreach ($file in $exampleCFiles) {
    $src = Join-Path $repoRoot (Join-Path "examples/c" $file)
    if (-not (Test-Path $src)) { throw "Missing required examples/c file: $src" }
    Copy-Item -Force $src (Join-Path $examplesCOut $file)
}

# --- Replay tooling (quickstart.md + replay_contract.md present these as customer-runnable) ---
# Shipped at the doc-referenced path "Tools/replay_proof/..." so those references resolve
# from the bundle root.
$replayOut = Join-Path $outRoot "Tools/replay_proof"
New-Item -ItemType Directory -Force -Path $replayOut | Out-Null
$replayFiles = @("verify_replay_proof.py", "replay_proof_schema_v1.md")
foreach ($file in $replayFiles) {
    $src = Join-Path $repoRoot (Join-Path "Tools/replay_proof" $file)
    if (-not (Test-Path $src)) { throw "Missing required replay tool file: $src" }
    Copy-Item -Force $src (Join-Path $replayOut $file)
}

# --- Bindings ---

$pythonOut = Join-Path $bindingsOut "python"
$pythonExamplesOut = Join-Path $pythonOut "examples"
New-Item -ItemType Directory -Force -Path $pythonOut, $pythonExamplesOut | Out-Null

$pythonFiles = @(
    @{ src = "bindings/python/ruledsl.py";              dst = "ruledsl.py" },
    @{ src = "bindings/python/workbench.py";            dst = "workbench.py" },
    @{ src = "bindings/python/README.md";               dst = "README.md" }
)
foreach ($f in $pythonFiles) {
    $src = Join-Path $repoRoot $f.src
    if (-not (Test-Path $src)) { throw "Missing required binding file: $src" }
    Copy-Item -Force $src (Join-Path $pythonOut $f.dst)
}

$pythonExampleFiles = @(
    @{ src = "bindings/python/examples/quick_test.py";              dst = "quick_test.py" },
    @{ src = "bindings/python/examples/risk_scoring.py";            dst = "risk_scoring.py" },
    @{ src = "bindings/python/examples/replay_proof_producer.py";   dst = "replay_proof_producer.py" }
)
foreach ($f in $pythonExampleFiles) {
    $src = Join-Path $repoRoot $f.src
    if (-not (Test-Path $src)) { throw "Missing required binding example: $src" }
    Copy-Item -Force $src (Join-Path $pythonExamplesOut $f.dst)
}

$csharpOut = Join-Path $bindingsOut "csharp"
$csharpExamplesOut = Join-Path $csharpOut "examples"
New-Item -ItemType Directory -Force -Path $csharpOut, $csharpExamplesOut | Out-Null

$csharpFiles = @(
    @{ src = "bindings/csharp/RuleDSL.cs";              dst = "RuleDSL.cs" },
    @{ src = "bindings/csharp/README.md";                dst = "README.md" }
)
foreach ($f in $csharpFiles) {
    $src = Join-Path $repoRoot $f.src
    if (-not (Test-Path $src)) { throw "Missing required binding file: $src" }
    Copy-Item -Force $src (Join-Path $csharpOut $f.dst)
}

$csharpExampleFiles = @(
    @{ src = "bindings/csharp/examples/RiskScoring.cs";     dst = "RiskScoring.cs" },
    @{ src = "bindings/csharp/examples/RiskScoring.csproj"; dst = "RiskScoring.csproj" }
)
foreach ($f in $csharpExampleFiles) {
    $src = Join-Path $repoRoot $f.src
    if (-not (Test-Path $src)) { throw "Missing required binding example: $src" }
    Copy-Item -Force $src (Join-Path $csharpExamplesOut $f.dst)
}

$utf8NoBom = New-Object System.Text.UTF8Encoding $false

if ($BundleType -eq "Commercial") {
    [System.IO.File]::WriteAllText((Join-Path $outRoot "LICENSE"), "This RuleDSL SDK delivery is licensed under your executed commercial agreement with the Licensor.`nSee that agreement for terms; contact the RuleDSL team for commercial licensing.`n", $utf8NoBom)
}
else {
    # Evaluation bundle ships the real PolyForm Free Trial license from the repo root.
    Copy-Item -Path (Join-Path $repoRoot "LICENSE") -Destination (Join-Path $outRoot "LICENSE") -Force
}
[System.IO.File]::WriteAllText((Join-Path $outRoot "NOTICE"), "RuleDSL SDK`nCopyright (c) 2025 Tanzer Cakir`nSee LICENSE for license terms.`n", $utf8NoBom)

if ($EmitManifests) {
    New-Item -ItemType Directory -Force -Path $manifestsOut | Out-Null

    $ruledslcInfo = Get-RuledslcVersionInfo -CompilerPath $CompilerBin
    $engineVersion = Get-VersionDefineValue -HeaderPath (Join-Path $repoRoot "include/axiom/version.h") -DefineName "AXIOM_VERSION_STRING"
    $bundleScriptVersion = Get-GitShortHash -RepoRoot $repoRoot

    $toolchainLines = @(
        "RULEDSLC_VERSION=$($ruledslcInfo.primary_line)",
        "ENGINE_VERSION=$engineVersion",
        "ENGINE_SOURCE_SHA=$EngineSourceSha",
        "SDK_SOURCE_SHA=$SdkSourceSha",
        "BUNDLE_SCRIPT_VERSION=$bundleScriptVersion"
    )
    $toolchainPath = Join-Path $manifestsOut "TOOLCHAIN.txt"
    [System.IO.File]::WriteAllText($toolchainPath, (($toolchainLines -join "`n") + "`n"), $utf8NoBom)

    $licenseStatusPath = Join-Path $manifestsOut "LICENSE_STATUS.txt"
    if ($BundleType -eq "Commercial") {
        $licenseStatusLines = @("LICENSE=Commercial", "TYPE=COMMERCIAL", "TERMS=See your executed commercial agreement")
    }
    else {
        $licenseStatusLines = @("LICENSE=PolyForm-Free-Trial-1.0.0", "TYPE=EVALUATION")
    }
    [System.IO.File]::WriteAllText($licenseStatusPath, (($licenseStatusLines -join "`n") + "`n"), $utf8NoBom)

    $currentFiles = @(Get-ChildItem -Path $outRoot -Recurse -File)
    $manifestList = @()
    foreach ($file in $currentFiles) {
        $rel = Get-RelativePathNormalized -Root $outRoot -FullPath $file.FullName
        if ($rel -eq "manifests/HASHES.txt") {
            continue
        }
        if ($rel -eq "manifests/MANIFEST.json") {
            continue
        }
        $manifestList += $rel
    }
    $manifestList += "manifests/MANIFEST.json"
    $manifestList = Get-SortedOrdinal -Items (@($manifestList | Select-Object -Unique))

    $manifestObject = [ordered]@{
        bundle_type      = $BundleType
        created_by       = "Tools/release_bundle/build_bundle.ps1"
        ruledslc_version  = $ruledslcInfo.primary_line
        engine_version    = $engineVersion
        engine_source_sha = $EngineSourceSha
        sdk_source_sha    = $SdkSourceSha
        lang_version      = $ruledslcInfo.lang_version
        axbc_version      = $ruledslcInfo.axbc_version
        abi_level         = $ruledslcInfo.abi_level
        file_list         = $manifestList
    }
    $manifestPath = Join-Path $manifestsOut "MANIFEST.json"
    $manifestJson = $manifestObject | ConvertTo-Json -Depth 8
    [System.IO.File]::WriteAllText($manifestPath, ($manifestJson + "`n"), $utf8NoBom)

    $hashLines = @()
    $filesForHash = @(Get-ChildItem -Path $outRoot -Recurse -File)
    $pathToFull = @{}
    foreach ($file in $filesForHash) {
        $rel = Get-RelativePathNormalized -Root $outRoot -FullPath $file.FullName
        if ($rel -eq "manifests/HASHES.txt") {
            continue
        }
        $pathToFull[$rel] = $file.FullName
    }

    $sortedHashPaths = Get-SortedOrdinal -Items @($pathToFull.Keys)
    foreach ($rel in $sortedHashPaths) {
        $sha = Get-Sha256Hex -Path $pathToFull[$rel]
        $hashLines += "$sha  $rel"
    }
    $hashesPath = Join-Path $manifestsOut "HASHES.txt"
    [System.IO.File]::WriteAllText($hashesPath, (($hashLines -join "`n") + "`n"), $utf8NoBom)
}

# Final bundle validation guardrails.
foreach ($requiredDir in @($includeOut, $binOut, $docsOut, $examplesOut, $bindingsOut)) {
    if (-not (Test-Path $requiredDir)) {
        throw "Bundle missing required directory: $requiredDir"
    }
}

if ($EmitManifests -and -not (Test-Path $manifestsOut)) {
    throw "Bundle missing required directory: $manifestsOut"
}

$forbiddenExt = @(".pdb", ".obj", ".ilk", ".idb", ".vcxproj", ".cmake")
$forbiddenFiles = Get-ChildItem -Recurse -File $outRoot | Where-Object { $forbiddenExt -contains $_.Extension.ToLowerInvariant() }
if ($forbiddenFiles) {
    $list = ($forbiddenFiles | ForEach-Object { $_.FullName }) -join "; "
    throw "Bundle contains forbidden build artifacts: $list"
}

$includeNonHeaders = Get-ChildItem -Recurse -File $includeOut | Where-Object { $_.Extension.ToLowerInvariant() -ne ".h" }
if ($includeNonHeaders) {
    $list = ($includeNonHeaders | ForEach-Object { $_.FullName }) -join "; "
    throw "Bundle include/ contains non-header files: $list"
}

# Allowed bin/ contents: known shared/static/import-lib extensions, plus
# extensionless files — on Linux the compiler ships as `ruledslc` with no
# extension, which is a legitimate executable deliverable.
$allowedBinExt = @(".exe", ".dll", ".lib", ".so", ".a", ".dylib")
$disallowedBinFiles = Get-ChildItem -Recurse -File $binOut | Where-Object {
    $_.Extension -ne "" -and $allowedBinExt -notcontains $_.Extension.ToLowerInvariant()
}
if ($disallowedBinFiles) {
    $list = ($disallowedBinFiles | ForEach-Object { $_.FullName }) -join "; "
    throw "Bundle bin/ contains disallowed files: $list"
}

$exampleBuildArtifacts = Get-ChildItem -Recurse -Directory $examplesOut | Where-Object { $_.Name -ieq "build" }
if ($exampleBuildArtifacts) {
    $list = ($exampleBuildArtifacts | ForEach-Object { $_.FullName }) -join "; "
    throw "Bundle examples include build directories: $list"
}

Write-Host "Bundle created: $outRoot"
Write-Host "- type: $BundleType"
Write-Host "- include/: $(Join-Path $outRoot 'include')"
Write-Host "- bin/: $(Join-Path $outRoot 'bin')"
Write-Host "- docs/: $(Join-Path $outRoot 'docs')"
Write-Host "- examples/: $(Join-Path $outRoot 'examples')"
Write-Host "- bindings/: $(Join-Path $outRoot 'bindings')"
if ($EmitManifests) {
    Write-Host "- manifests/: $(Join-Path $outRoot 'manifests')"
}