<#
.SYNOPSIS
  폴더(하위 폴더 포함) 안의 오피스 문서를 PDF로 일괄 변환한다. PDF는 원본 옆에 만든다.
  대상: docx, doc, pptx, ppt, xlsx, xls  (변환기: LibreOffice)

.DESCRIPTION
  - 기본 대상 폴더는 이 스크립트가 있는 deliverables 폴더다.
  - PDF가 원본보다 새것이면 건너뛴다 (-Force 로 다시 변환).
  - 열려 있는 문서의 잠금 파일(~$*, .~lock*)은 제외한다.
  - 엑셀은 office2pdf_calc.py(같은 폴더)로 변환한다: 내용 폭이 세로 A4를 넘는 시트는
    가로 방향 + 너비 1페이지 맞춤으로 바꿔 PDF로 만든다. 원본 엑셀 파일은 수정하지 않는다.
  - 그 밖의 문서는 임시 폴더에 변환한 뒤 PDF 머리(%PDF-)를 확인하고 옮긴다 → 실패해도 기존 PDF가 깨지지 않는다.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\deliverables\doc2pdf.ps1
  powershell -ExecutionPolicy Bypass -File .\deliverables\doc2pdf.ps1 -Root .\deliverables\400_테스트
  powershell -ExecutionPolicy Bypass -File .\deliverables\doc2pdf.ps1 -Force       # 최신 PDF도 다시 변환
  powershell -ExecutionPolicy Bypass -File .\deliverables\doc2pdf.ps1 -NoExcelFit  # 엑셀 페이지 맞춤 끄기
#>
param(
    [string]$Root = $PSScriptRoot,
    [switch]$Force,
    [switch]$NoExcelFit,     # 엑셀 가로/너비 맞춤을 끄고 그대로 변환
    [int]$Timeout = 180      # 문서 1개 변환 제한 시간(초)
)

$ErrorActionPreference = "Stop"

# 1) 변환기 찾기
function Find-Soffice {
    foreach ($base in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if ($base) {
            $p = Join-Path $base "LibreOffice\program\soffice.exe"
            if (Test-Path $p) { return $p }
        }
    }
    $cmd = Get-Command soffice.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

if (-not (Test-Path $Root)) {
    Write-Host "폴더가 없습니다: $Root" -ForegroundColor Red
    exit 1
}

# 2) 변환할 파일 고르기
$officeExt = @('.docx', '.doc', '.pptx', '.ppt', '.xlsx', '.xls')
$files = @(Get-ChildItem $Root -Recurse -File -Include *.docx, *.doc, *.pptx, *.ppt, *.xlsx, *.xls |
    Where-Object { $_.Name -notlike '~$*' -and $_.Name -notlike '.~lock*' })     # 열려 있는 문서의 임시·잠금 파일 제외

function Test-OfficeHeader([IO.FileInfo]$f) {
    # 확장자에 맞는 파일 머리인지: docx·xlsx·pptx = ZIP(PK), doc·xls·ppt = OLE(D0 CF 11 E0).
    # LibreOffice는 손상된 파일을 일반 텍스트로 읽어 PDF를 만들어 버리므로 변환 전에 걸러 낸다.
    $head = New-Object byte[] 4
    $fs = [IO.File]::OpenRead($f.FullName)
    try { $n = $fs.Read($head, 0, 4) } finally { $fs.Close() }
    if ($n -lt 4) { return $false }
    if ($f.Extension.ToLower() -in '.docx', '.xlsx', '.pptx') { return ($head[0] -eq 0x50 -and $head[1] -eq 0x4B) }
    return ($head[0] -eq 0xD0 -and $head[1] -eq 0xCF -and $head[2] -eq 0x11 -and $head[3] -eq 0xE0)
}

$skip = 0
$todo = @()      # @{ File; Pdf; Before }
$reason = @{}    # 원본 경로 → 실패 사유
foreach ($f in $files) {
    $pdf = [IO.Path]::ChangeExtension($f.FullName, "pdf")
    if (-not $Force -and (Test-Path -LiteralPath $pdf) -and ((Get-Item -LiteralPath $pdf).LastWriteTime -ge $f.LastWriteTime)) {
        Write-Host "건너뜀(최신): $($f.Name)" -ForegroundColor DarkGray
        $skip++; continue
    }
    $before = if (Test-Path -LiteralPath $pdf) { (Get-Item -LiteralPath $pdf).LastWriteTime } else { $null }
    $todo += [pscustomobject]@{ File = $f; Pdf = $pdf; Before = $before }
    if (-not (Test-OfficeHeader $f)) { $reason[$f.FullName] = "오피스 문서 형식이 아님 (손상된 파일이거나 확장자가 잘못됨)" }
}

# 3) 문서 1개 변환 (워드·파워포인트, 엑셀 맞춤을 쓰지 않을 때의 엑셀)
function Convert-Office([string]$exe, [string]$profileUri, [string]$src, [string]$dst, [int]$timeoutSec) {
    # 반환: $null(성공) 또는 실패 사유
    $outDir = Join-Path $env:TEMP ("doc2pdf_" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $outDir | Out-Null
    $psi = New-Object Diagnostics.ProcessStartInfo
    $psi.FileName = $exe
    $psi.Arguments = "`"-env:UserInstallation=$profileUri`" --headless --norestore --convert-to pdf --outdir `"$outDir`" `"$src`""
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    try {
        $p = [Diagnostics.Process]::Start($psi)
        $outTask = $p.StandardOutput.ReadToEndAsync()      # 출력 버퍼가 차서 멈추지 않도록 비동기로 읽음
        $errTask = $p.StandardError.ReadToEndAsync()
        if (-not $p.WaitForExit($timeoutSec * 1000)) {
            try { $p.Kill() } catch {}
            return "제한 시간(${timeoutSec}초) 초과"
        }
        $p.WaitForExit()
        $tmp = Join-Path $outDir ([IO.Path]::GetFileNameWithoutExtension($src) + ".pdf")
        if ($p.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $tmp)) {
            $msg = ($errTask.Result.Trim(), $outTask.Result.Trim() | Where-Object { $_ }) -join " "
            if (-not $msg) { $msg = "종료 코드 $($p.ExitCode), 결과 파일 없음 (손상되었거나 암호가 걸린 문서일 수 있음)" }
            return $msg.Substring([Math]::Max(0, $msg.Length - 300))
        }
        $head = New-Object byte[] 5
        $fs = [IO.File]::OpenRead($tmp)
        try { [void]$fs.Read($head, 0, 5) } finally { $fs.Close() }
        if ([Text.Encoding]::ASCII.GetString($head) -ne "%PDF-") { return "결과가 PDF가 아님" }
        try { Move-Item -LiteralPath $tmp -Destination $dst -Force }
        catch { return "PDF를 저장하지 못함 (PDF가 다른 프로그램에서 열려 있을 수 있음)" }
        return $null
    } finally {
        Remove-Item -LiteralPath $outDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

# 4) 변환 (LibreOffice)
if ($todo.Count -gt 0) {
    $soffice = Find-Soffice
    if (-not $soffice) {
        Write-Host "LibreOffice(soffice.exe)를 찾지 못해 오피스 파일 $($todo.Count)개를 건너뜁니다. 설치:" -ForegroundColor Red
        Write-Host "  winget install --id TheDocumentFoundation.LibreOffice -e"
        foreach ($t in $todo) { $reason[$t.File.FullName] = "LibreOffice 없음" }
    } else {
        # LibreOffice 창이 열려 있으면 변환이 조용히 건너뛰어질 수 있어 별도 프로필로 실행한다.
        if (Get-Process soffice* -ErrorAction SilentlyContinue) {
            Write-Host "참고: LibreOffice가 실행 중입니다. 별도 프로필로 변환하지만, 문제가 생기면 창을 닫고 다시 실행하세요." -ForegroundColor Yellow
        }
        # 프로필 경로는 올바른 file URI로 (한글 사용자 폴더를 그대로 붙이면 soffice가 바로 끝날 수 있음)
        $profileUri = ([Uri](Join-Path $env:TEMP "office2pdf_profile")).AbsoluteUri

        # 엑셀: LibreOffice 내장 Python으로 넓은 시트를 가로 + 너비 1페이지 맞춤 후 변환 (원본은 수정 안 함)
        $lopython = Join-Path (Split-Path $soffice) "python.exe"
        $calcScript = Join-Path $PSScriptRoot "office2pdf_calc.py"
        $useCalcFit = (-not $NoExcelFit) -and (Test-Path $lopython) -and (Test-Path $calcScript)
        if (-not $NoExcelFit -and -not $useCalcFit) {
            Write-Host "참고: LibreOffice python.exe 또는 office2pdf_calc.py가 없어 엑셀은 페이지 맞춤 없이 변환합니다." -ForegroundColor Yellow
        }
        $valid = @($todo | Where-Object { -not $reason.ContainsKey($_.File.FullName) })
        $excel = @($valid | Where-Object { $useCalcFit -and ($_.File.Extension.ToLower() -in '.xlsx', '.xls') })
        $others = @($valid | Where-Object { $excel -notcontains $_ })

        foreach ($t in $others) {
            Write-Host "변환 중: $($t.File.FullName)"
            $err = Convert-Office $soffice $profileUri $t.File.FullName $t.Pdf $Timeout
            if ($err) { $reason[$t.File.FullName] = $err }
        }
        if ($excel.Count -gt 0) {
            Write-Host "엑셀 변환 중 ($($excel.Count)개, 넓은 시트는 가로 + 너비 1페이지 맞춤)"
            $listFile = Join-Path $env:TEMP "office2pdf_excel_list.txt"
            [IO.File]::WriteAllLines($listFile, [string[]]($excel | ForEach-Object { $_.File.FullName }), (New-Object Text.UTF8Encoding $false))
            $env:PYTHONIOENCODING = "utf-8"
            $prevEnc = [Console]::OutputEncoding
            [Console]::OutputEncoding = [Text.Encoding]::UTF8
            try { & $lopython $calcScript $soffice $listFile | ForEach-Object { Write-Host $_ } }
            finally { [Console]::OutputEncoding = $prevEnc; Remove-Item $listFile -ErrorAction SilentlyContinue }
        }
    }
}

# 5) 결과 확인: PDF가 새로 생기거나 갱신됐는지
$ok = 0; $fail = @()
foreach ($t in $todo) {
    $why = $reason[$t.File.FullName]
    if (-not $why -and (Test-Path -LiteralPath $t.Pdf) -and ($null -eq $t.Before -or (Get-Item -LiteralPath $t.Pdf).LastWriteTime -gt $t.Before)) {
        $ok++
    } else {
        $line = $t.File.FullName + $(if ($why) { "  ($why)" } else { "" })
        Write-Host "  실패: $($t.File.Name)" -ForegroundColor Red
        $fail += $line
    }
}

Write-Host ""
Write-Host "완료 — 변환 $ok, 건너뜀 $skip, 실패 $($fail.Count) (전체 $($files.Count))" -ForegroundColor Green
if ($fail.Count -gt 0) {
    $fail | ForEach-Object { Write-Host "  - $_" -ForegroundColor Red }
    exit 1
}
