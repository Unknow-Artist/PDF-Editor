# PDF Editor 2.0.1 - Build-Werkzeuge installieren (laeuft MIT Adminrechten)
# Gestartet von 1_INSTALLIEREN.bat. Windows fragt dabei nach dem Admin-Passwort (UAC).
# Installiert nur, was fehlt: Git (maschinenweit), Visual Studio 2022 Community mit C++, Inno Setup 6.
# Jeder Download wird vor dem Start auf eine gueltige Authenticode-Signatur geprueft (sonst Abbruch).
# Protokoll: C:\Build\logs\installieren.log
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$logDir = 'C:\Build\logs'
New-Item -ItemType Directory -Force $logDir | Out-Null
Remove-Item "$logDir\installieren_*.txt" -ErrorAction SilentlyContinue
Start-Transcript -Path "$logDir\installieren.log" -Force | Out-Null
$dl = Join-Path $env:TEMP ('pdfed-dl-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force $dl | Out-Null

function Step($t) { Write-Host ''; Write-Host "=== $t ===" -ForegroundColor Cyan }

function Get-Checked($url, $file, $signerPattern) {
    $out = Join-Path $dl $file
    Write-Host "Download: $url"
    for ($i = 1; $i -le 5; $i++) {
        try { Invoke-WebRequest -Uri $url -OutFile $out -UseBasicParsing; break }
        catch {
            if ($i -eq 5) { throw }
            Write-Host "  Versuch $i fehlgeschlagen ($($_.Exception.Message)) - neuer Versuch in 15 s" -ForegroundColor Yellow
            Start-Sleep -Seconds 15
        }
    }
    $sig = Get-AuthenticodeSignature $out
    $subj = if ($sig.SignerCertificate) { $sig.SignerCertificate.Subject } else { '(keine)' }
    Write-Host "Signatur: $($sig.Status) / $subj"
    if ($sig.Status -ne 'Valid') { throw "Signatur von $file ist nicht gueltig ($($sig.Status)) - Abbruch." }
    if ($subj -notmatch $signerPattern) { throw "Unerwarteter Herausgeber fuer ${file}: $subj - Abbruch." }
    return $out
}

$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
function Find-VS2022 {
    if (-not (Test-Path $vswhere)) { return $null }
    $p = & $vswhere -products * -version '[17.0,18.0)' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    foreach ($d in @($p)) { if ($d -and (Test-Path (Join-Path $d 'Common7\IDE\devenv.com'))) { return $d } }
    return $null
}
function Find-Iscc {
    foreach ($c in @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe")) {
        if (Test-Path $c) { return $c }
    }
    return $null
}

try {
    Step 'Bestandesaufnahme'
    Write-Host "Benutzer (erhoeht): $(whoami)"
    Write-Host "Python: $((Get-Command py -ErrorAction SilentlyContinue).Source)"
    if (Test-Path $vswhere) {
        Write-Host 'Installierte Visual-Studio-Produkte:'
        & $vswhere -products * -format text -property displayName | ForEach-Object { "  $_" }
    } else { Write-Host 'vswhere.exe fehlt (kein Visual Studio Installer vorhanden).' }

    # ---------------- Git ----------------
    Step 'Git (maschinenweit, C:\Program Files\Git)'
    $git = "$env:ProgramFiles\Git\cmd\git.exe"
    if (Test-Path $git) {
        Write-Host "Bereits vorhanden: $(& $git --version)"
    } else {
        $rel = Invoke-RestMethod -Uri 'https://api.github.com/repos/git-for-windows/git/releases/latest' -Headers @{ 'User-Agent' = 'pdfed-setup' }
        $asset = $rel.assets | Where-Object { $_.name -match '^Git-[\d\.]+-64-bit\.exe$' } | Select-Object -First 1
        if (-not $asset) { throw 'Kein 64-bit-Installer im aktuellen Git-for-Windows-Release gefunden.' }
        Write-Host "Release: $($rel.tag_name)"
        $exe = Get-Checked $asset.browser_download_url $asset.name 'Johannes Schindelin'
        $p = Start-Process $exe -ArgumentList '/VERYSILENT','/NORESTART','/NOCANCEL','/SP-','/SUPPRESSMSGBOXES','/ALLUSERS' -Wait -PassThru
        Write-Host "Git-Installer Exitcode: $($p.ExitCode)"
        if (-not (Test-Path $git)) { throw 'Git ist nach der Installation nicht unter C:\Program Files\Git zu finden.' }
        Write-Host "Installiert: $(& $git --version)"
    }

    # ---------------- Visual Studio 2022 ----------------
    Step 'Visual Studio 2022 Community mit "Desktopentwicklung mit C++"'
    $vs = Find-VS2022
    if ($vs) {
        Write-Host "Bereits vorhanden: $vs"
    } else {
        Write-Host 'Wird installiert (parallel zu einer evtl. vorhandenen neueren Version; dauert 15-45 Minuten)...'
        $exe = Get-Checked 'https://aka.ms/vs/17/release/vs_community.exe' 'vs_community_2022.exe' 'Microsoft Corporation'
        $vsArgs = @('--add','Microsoft.VisualStudio.Workload.NativeDesktop','--includeRecommended',
                  '--passive','--wait','--norestart','--nocache')
        $p = Start-Process $exe -ArgumentList $vsArgs -Wait -PassThru
        Write-Host "VS-Installer Exitcode: $($p.ExitCode)"
        if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010) { throw "Visual-Studio-Installation fehlgeschlagen (Exitcode $($p.ExitCode))." }
        $vs = Find-VS2022
        if (-not $vs) { throw 'Visual Studio 2022 mit C++ ist nach der Installation nicht auffindbar.' }
        Write-Host "Installiert: $vs"
        if ($p.ExitCode -eq 3010) { Write-Host 'HINWEIS: Visual Studio meldet, dass ein Neustart noetig ist.' -ForegroundColor Yellow }
    }

    # ---------------- MSVC v142 (VS-2019-Buildtools) in Visual Studio 2022 ----------------
    # MuPDF 1.28.7 legt in seinen Projektdateien das Plattformtoolset v142 fest. Statt die Projekte
    # umzustellen, wird genau dieses offizielle Microsoft-Toolset als Komponente nachinstalliert.
    Step 'MSVC v142 - VS 2019 C++ x64/x86-Buildtools (Komponente in VS 2022)'
    $comp = 'Microsoft.VisualStudio.ComponentGroup.VC.Tools.142.x86.x64'
    # massgebend ist, ob MSBuild das Toolset v142 fuer x64 findet
    # v142 wird in VS 2022 unter VC\v160 registriert; Compiler unter VC\Tools\MSVC\14.29.*
    $ts142 = Join-Path $vs 'MSBuild\Microsoft\VC\v160\Platforms\x64\PlatformToolsets\v142'
    function Test-142 { (Test-Path $ts142) -and (Get-ChildItem (Join-Path $vs 'VC\Tools\MSVC') -Directory -Filter '14.29.*' -ErrorAction SilentlyContinue) }
    $has142 = if (Test-142) { $ts142 } else { $null }
    if ($has142) {
        Write-Host "Bereits vorhanden in: $has142"
    } else {
        Write-Host 'Wird nachinstalliert (5-15 Minuten)...'
        $exe = Get-Checked 'https://aka.ms/vs/17/release/vs_community.exe' 'vs_community_2022.exe' 'Microsoft Corporation'
        $modArgs = @('modify','--installPath',"`"$vs`"",'--add',$comp,'--passive','--wait','--norestart','--nocache')
        $p = Start-Process $exe -ArgumentList $modArgs -Wait -PassThru
        Write-Host "VS-Installer Exitcode: $($p.ExitCode)"
        if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010) { throw "Nachinstallation von $comp fehlgeschlagen (Exitcode $($p.ExitCode))." }
        $has142 = if (Test-142) { $ts142 } else { $null }
        if (-not $has142) { throw "$comp ist nach der Installation nicht auffindbar ($ts142 fehlt)." }
        Write-Host "Installiert in: $has142"
    }

    # ---------------- Inno Setup 6 ----------------
    Step 'Inno Setup 6'
    $iscc = Find-Iscc
    if ($iscc) {
        Write-Host "Bereits vorhanden: $iscc"
    } else {
        $exe = Get-Checked 'https://github.com/jrsoftware/issrc/releases/download/is-6_7_4/innosetup-6.7.4.exe' 'innosetup-6.7.4.exe' '^CN=Pyrsys B\.V\.,'
        $p = Start-Process $exe -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-','/ALLUSERS' -Wait -PassThru
        Write-Host "Inno-Installer Exitcode: $($p.ExitCode)"
        $iscc = Find-Iscc
        if (-not $iscc) { throw 'Inno Setup 6 ist nach der Installation nicht auffindbar.' }
        Write-Host "Installiert: $iscc"
    }

    Step 'FERTIG'
    Write-Host 'Alle Werkzeuge sind vorhanden. Naechster Schritt: 2_BAUEN.bat (OHNE Adminrechte, als Benutzer Claude).' -ForegroundColor Green
    Set-Content "$logDir\installieren_OK.txt" (Get-Date -Format s)
} catch {
    Write-Host ''
    Write-Host "[FEHLER] $($_.Exception.Message)" -ForegroundColor Red
    Set-Content "$logDir\installieren_FEHLER.txt" $_.Exception.Message
} finally {
    Remove-Item $dl -Recurse -Force -ErrorAction SilentlyContinue
    Stop-Transcript | Out-Null
    Write-Host ''
    Read-Host 'Enter druecken zum Schliessen'
}
