# ══════════════════════════════════════════════════════════════════════════════
# join.ps1 — Windows PowerShell용 파이프라인 클러스터 참여
# ══════════════════════════════════════════════════════════════════════════════
#
# 사용법 (PowerShell):
#   .\scripts\windows\join.ps1 http://192.168.1.100:4001
#   .\scripts\windows\join.ps1 http://192.168.1.100:4001 planner,implementer
#   $env:ANTHROPIC_API_KEY="sk-..."; .\scripts\windows\join.ps1 http://192.168.1.100:4001
#
# 실행 정책 오류 시:
#   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
# ══════════════════════════════════════════════════════════════════════════════

param(
    [Parameter(Mandatory=$false)] [string]$OrchestratorUrl = $env:ORCHESTRATOR_URL,
    [Parameter(Mandatory=$false)] [string]$Teams = "all"
)

# Python 확인
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python 을 찾을 수 없습니다. https://www.python.org/downloads/ 에서 설치하세요."
    exit 1
}

$scriptDir   = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = Resolve-Path (Join-Path $scriptDir "..\..")

# join.py 실행
$args = @()
if ($OrchestratorUrl) { $args += $OrchestratorUrl }
if ($Teams -and $Teams -ne "all") { $args += $Teams }

& python (Join-Path $projectRoot "scripts\join.py") @args

if ($LASTEXITCODE -ne 0) {
    Write-Error "클러스터 참여 실패"
    exit $LASTEXITCODE
}
