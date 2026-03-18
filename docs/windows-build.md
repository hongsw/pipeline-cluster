# Windows 바이너리 빌드 가이드

PyInstaller는 크로스 컴파일을 지원하지 않습니다.
`pipeline-worker-windows.exe`는 **Windows 머신에서 직접** 빌드해야 합니다.

---

## 사전 준비

1. **Python 3.11+** 설치 — https://www.python.org/downloads/windows/
   - "Add Python to PATH" 체크 필수
2. **Git for Windows** (선택) — 코드 클론용

---

## 빌드 순서

### 1. 코드 가져오기

```powershell
# Git 사용 시
git clone <저장소-URL>
cd study_claude_sdk

# 또는 ZIP으로 받아서 압축 해제 후 해당 폴더로 이동
```

### 2. 가상환경 및 의존성 설치

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install pyinstaller
```

### 3. 빌드

```powershell
pyinstaller pipeline-worker.spec `
    --distpath dist `
    --workpath C:\Temp\pw_build `
    --noconfirm
```

빌드가 완료되면 `dist\pipeline-worker.exe` 생성됨.

### 4. 이름 변경 (선택)

```powershell
Rename-Item dist\pipeline-worker.exe dist\pipeline-worker-windows.exe
```

---

## 빌드 결과물 배포

`dist\pipeline-worker-windows.exe` 파일 하나만 복사하면 됩니다.
Python 설치 없이 실행 가능합니다.

```powershell
# 다른 Windows 머신에서
.\pipeline-worker-windows.exe join http://192.168.1.100:4001
.\pipeline-worker-windows.exe status http://192.168.1.100:4001
.\pipeline-worker-windows.exe leave
```

---

## 알려진 주의사항

| 항목 | 내용 |
|------|------|
| 크로스 빌드 | 불가 — macOS/Linux에서 `.exe` 빌드 불가능 |
| 안티바이러스 | PyInstaller 바이너리가 오탐될 수 있음. 방화벽/AV 예외 추가 필요 |
| Windows Defender | 첫 실행 시 SmartScreen 경고 → "추가 정보" → "실행" |
| 포트 방화벽 | 워커 포트 5001~5005 인바운드 허용 필요 (Windows 방화벽) |

### Windows 방화벽 포트 허용 (관리자 PowerShell)

```powershell
5001..5005 | ForEach-Object {
    New-NetFirewallRule -DisplayName "pipeline-worker-$_" `
        -Direction Inbound -Protocol TCP -LocalPort $_ -Action Allow
}
```

---

## GitHub Actions로 자동화 (선택)

Windows 빌드를 CI에서 자동화하려면 저장소에 아래 워크플로우를 추가합니다.

`.github/workflows/build-windows.yml`:

```yaml
name: Build Windows Binary

on:
  push:
    tags: ['v*']
  workflow_dispatch:

jobs:
  build-windows:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          pip install pyinstaller

      - name: Build
        run: |
          pyinstaller pipeline-worker.spec `
            --distpath dist --workpath C:\Temp\pw_build --noconfirm

      - name: Rename
        run: Rename-Item dist\pipeline-worker.exe dist\pipeline-worker-windows.exe

      - name: Upload artifact
        uses: actions/upload-artifact@v4
        with:
          name: pipeline-worker-windows
          path: dist/pipeline-worker-windows.exe
```

`make dist-all`과 함께 실행하면 전체 플랫폼 바이너리를 한 번에 수집할 수 있습니다.
