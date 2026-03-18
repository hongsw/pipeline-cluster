# -*- mode: python ; coding: utf-8 -*-
# pipeline-worker.spec — PyInstaller 빌드 명세
#
# 사용법:
#   pyinstaller pipeline-worker.spec
#
# 또는 Makefile:
#   make dist-mac      (현재 플랫폼)
#   make dist          (모든 플랫폼 — Docker buildx 사용)

import sys
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

# pipeline 패키지 전체 하위 모듈 (workers.*, teams.*)
hiddenimports = (
    collect_submodules('pipeline') +
    collect_submodules('aiohttp') +
    collect_submodules('anthropic') +
    [
        'pipeline.cli',
        'pipeline.worker_base',
        'pipeline.pipeline_types',
        'pipeline.claude_client',
        'pipeline.workers.planner_worker',
        'pipeline.workers.implementer_worker',
        'pipeline.workers.validator_worker',
        'pipeline.workers.demo_worker',
        'pipeline.workers.analyzer_worker',
        'pipeline.teams.planner_agent',
        'pipeline.teams.implementer_agent',
        'pipeline.teams.validator_agent',
        'pipeline.teams.demo_agent',
        'pipeline.teams.analyzer_agent',
        # aiohttp 내부 의존성
        'aiohttp._helpers',
        'aiohttp._http_parser',
        'aiohttp.web_runner',
        'multidict._multidict',
        'yarl',
        'frozenlist',
        'async_timeout',
        # anthropic 내부
        'httpx',
        'httpcore',
        'anyio',
        'certifi',
    ]
)

datas = collect_data_files('anthropic') + collect_data_files('certifi')

a = Analysis(
    ['pipeline/cli.py'],
    pathex=['.'],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'numpy', 'pandas', 'scipy'],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='pipeline-worker',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,   # macOS: False 권장 (CLI 도구)
    target_arch=None,       # None = 현재 아치
    codesign_identity=None,
    entitlements_file=None,
)
