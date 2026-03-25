# ══════════════════════════════════════════════════════════════════════════════
# Makefile — 파이프라인 클러스터 빌드/관리 명령어
# macOS · Linux 지원  |  Windows → scripts\join.bat 사용
# ══════════════════════════════════════════════════════════════════════════════

.DEFAULT_GOAL := help
SHELL         := /bin/bash

# ── 설정 변수 (오버라이드 가능) ───────────────────────────────────────────────
ORCH      ?= http://localhost:4001  ## 오케스트레이터 URL
TEAMS     ?= all                   ## 팀 목록 (all | planner,implementer,...)
REGISTRY  ?=                       ## Docker 레지스트리 주소 (예: 192.168.1.100:5000)
IMAGE     ?= pipeline-worker                    ## Docker 이미지 이름
TAG       ?= latest                             ## Docker 이미지 태그
PLATFORMS ?= linux/amd64,linux/arm64            ## 빌드 대상 플랫폼
GOAL      ?= 마이크로서비스 아키텍처 설계  ## 파이프라인 목표

.PHONY: join leave status run orchestrator workers \
        build build-multiarch push save load \
        dist dist-mac dist-linux dist-rpi dist-all dist-clean \
        install clean help

# ── 🌐 클러스터 관리 ──────────────────────────────────────────────────────────

join: ## 이 머신을 클러스터에 참여  [ORCH=url] [TEAMS=all]
	@python3 scripts/join.py "$(ORCH)" "$(TEAMS)"

deploy: ## 원격 머신에 파일 전송 후 조인  [HOST=user@ip] [PORT=22] [ORCH=url] [TEAMS=all]
	@test -n "$(HOST)" || { echo "❌ HOST 필수: make deploy HOST=martin@192.168.1.100"; exit 1; }
	@SSH_PORT=$${PORT:-22}; \
	echo "📦 $(HOST) 으로 파일 전송 중..."; \
	ssh -p $$SSH_PORT $(HOST) "mkdir -p ~/pipeline-worker/scripts ~/pipeline-worker/pipeline"; \
	rsync -az --exclude='__pycache__' --exclude='*.pyc' \
		-e "ssh -p $$SSH_PORT" \
		pipeline/ $(HOST):~/pipeline-worker/pipeline/; \
	rsync -az -e "ssh -p $$SSH_PORT" \
		scripts/join.py scripts/leave.py \
		$(HOST):~/pipeline-worker/scripts/; \
	rsync -az -e "ssh -p $$SSH_PORT" \
		requirements.txt \
		$(HOST):~/pipeline-worker/; \
	echo "✅ 전송 완료"; \
	echo "🚀 클러스터 조인 중..."; \
	ssh -p $$SSH_PORT $(HOST) "cd ~/pipeline-worker && python3 scripts/join.py $(ORCH) $(TEAMS)"

leave: ## 이 머신 워커 종료 (클러스터 이탈)
	@python3 scripts/leave.py

status: ## 클러스터 워커 상태 확인  [ORCH=url]
	@echo "클러스터 상태: $(ORCH)"
	@curl -sf "$(ORCH)/workers" | python3 -m json.tool 2>/dev/null \
		|| echo "  ⚠️  오케스트레이터에 연결할 수 없음: $(ORCH)"

run: ## 파이프라인 실행  [GOAL="목표"] [ORCH=url]
	@echo "파이프라인 실행: $(GOAL)"
	@curl -sf -X POST "$(ORCH)/run" \
		-H "Content-Type: application/json" \
		-d "{\"goal\":\"$(GOAL)\"}" \
		--max-time 120 | python3 -m json.tool

# ── 🚀 로컬 실행 ──────────────────────────────────────────────────────────────

orchestrator: ## Elixir 오케스트레이터 시작 (포트 4001)
	cd elixir_pipeline && mix deps.get --quiet && mix run --no-halt

workers: ## Docker 워커 5개 시작  [ORCH=url]
	@ANTHROPIC_API_KEY="" ORCHESTRATOR_URL="$(ORCH)" \
		docker-compose -f docker-compose.worker.yml up

workers-down: ## Docker 워커 종료
	@docker-compose -f docker-compose.worker.yml down

# ── 🐳 Docker 빌드 ─────────────────────────────────────────────────────────────

build: ## 로컬 아키텍처 Docker 이미지 빌드
	@echo "빌드 중: $(IMAGE):$(TAG) ($(shell uname -m))"
	docker-compose -f docker-compose.worker.yml build

build-multiarch: ## 멀티 아키텍처 빌드 (amd64 + arm64)  [REGISTRY=host:port]
	@# 지원 아키텍처:
	@#   linux/amd64   — Intel/AMD PC, 서버, Windows WSL2
	@#   linux/arm64   — Apple Silicon, Raspberry Pi 4/5 (64-bit OS), AWS Graviton
	@#   linux/arm/v7  — Raspberry Pi 3 32-bit OS (REGISTRY 지정 + QEMU 설치 필요시 PLATFORMS 오버라이드)
	@echo "멀티 아키텍처 빌드: $(PLATFORMS)"
	@echo "타겟: $(if $(REGISTRY),$(REGISTRY)/$(IMAGE):$(TAG),로컬 (현재 아치만, --load))"
	@docker buildx version > /dev/null 2>&1 || \
		{ echo "❌ docker buildx 필요. Docker Desktop 또는 'docker buildx install' 실행"; exit 1; }
	docker buildx create --name pipeline-builder --bootstrap --use 2>/dev/null || \
		docker buildx use pipeline-builder
	docker buildx build \
		--platform $(PLATFORMS) \
		--file Dockerfile.python \
		$(if $(REGISTRY),\
			--tag "$(REGISTRY)/$(IMAGE):$(TAG)" --push,\
			--tag "$(IMAGE):$(TAG)" --load --platform linux/$(shell uname -m | sed 's/x86_64/amd64/')) \
		.
	@echo "✅ 빌드 완료"

# Raspberry Pi 3 (arm/v7) 포함 전체 빌드 — REGISTRY 필수 (--push)
build-rpi: ## RPi 3 포함 전체 빌드 (amd64 + arm64 + arm/v7)  [REGISTRY=host:port]
	@test -n "$(REGISTRY)" || { echo "❌ REGISTRY 필수: make build-rpi REGISTRY=192.168.1.100:5000"; exit 1; }
	$(MAKE) build-multiarch REGISTRY=$(REGISTRY) PLATFORMS="linux/amd64,linux/arm64,linux/arm/v7"

push: ## 레지스트리에 이미지 푸시  [REGISTRY=host:port]
	@test -n "$(REGISTRY)" || { echo "❌ REGISTRY 필요: make push REGISTRY=192.168.1.100:5000"; exit 1; }
	docker tag "$(IMAGE):$(TAG)" "$(REGISTRY)/$(IMAGE):$(TAG)"
	docker push "$(REGISTRY)/$(IMAGE):$(TAG)"
	@echo "✅ 푸시 완료: $(REGISTRY)/$(IMAGE):$(TAG)"

save: ## 오프라인 배포용 이미지 파일 저장 (pipeline-worker.tar)
	@echo "이미지 저장 중..."
	docker save "$(IMAGE):$(TAG)" | gzip > pipeline-worker.tar.gz
	@echo "✅ 저장됨: pipeline-worker.tar.gz ($(shell du -sh pipeline-worker.tar.gz | cut -f1))"
	@echo "   다른 머신에서: make load && make workers ORCH=http://오케스트레이터:4001"

load: ## 파일에서 이미지 로드 (pipeline-worker.tar.gz)
	@test -f pipeline-worker.tar.gz || { echo "❌ pipeline-worker.tar.gz 파일 없음"; exit 1; }
	@echo "이미지 로드 중..."
	docker load < pipeline-worker.tar.gz
	@echo "✅ 로드 완료"

# ── 📦 바이너리 배포 (PyInstaller) ────────────────────────────────────────────
#
# 컴파일된 단일 실행 파일 — Python 설치 불필요
# dist/ 디렉토리에 플랫폼별 바이너리 생성
#
#   dist/pipeline-worker-linux-amd64   — PC/서버/WSL2
#   dist/pipeline-worker-linux-arm64   — RPi4/5 (64-bit), Apple Silicon Docker
#   dist/pipeline-worker-linux-arm     — RPi3/4 (32-bit OS)
#   dist/pipeline-worker-darwin-arm64  — Apple Silicon (네이티브)
#   dist/pipeline-worker-darwin-amd64  — Intel Mac
#   dist/pipeline-worker-windows.exe   — Windows (cross-build 미지원, 별도 빌드 필요)

_BUILDER := pipeline-builder-pyinstaller
_BUILDX  := docker buildx build --file Dockerfile.build \
              --target export --output type=local,dest=./dist/_tmp \
              --builder $(_BUILDER)

_ensure-builder:
	@docker buildx inspect $(_BUILDER) >/dev/null 2>&1 \
		|| docker buildx create --name $(_BUILDER) --bootstrap --use

dist: dist-mac ## 현재 macOS 머신에서 네이티브 바이너리 빌드

dist-mac: ## macOS 네이티브 빌드 (Python + pyinstaller 직접 사용)
	@echo "🔨 macOS 바이너리 빌드 중..."
	@mkdir -p dist
	@.venv/bin/pip install -q pyinstaller 2>/dev/null \
		|| pip3 install -q pyinstaller
	@ARCH=$$(uname -m | sed 's/x86_64/amd64/;s/arm64/arm64/'); \
		pip3 install -q -r requirements.txt 2>/dev/null; \
		pyinstaller pipeline-worker.spec \
			--distpath dist/_tmp --workpath /tmp/pw_build --noconfirm -q; \
		mv dist/_tmp/pipeline-worker dist/pipeline-worker-darwin-$$ARCH; \
		rm -rf dist/_tmp; \
		echo "✅ dist/pipeline-worker-darwin-$$ARCH"

dist-linux: _ensure-builder ## linux/amd64 + linux/arm64 바이너리 빌드 (Docker buildx)
	@echo "🔨 Linux 바이너리 빌드 중 (amd64 + arm64)..."
	@mkdir -p dist
	@# amd64
	@mkdir -p dist/_tmp && \
		docker buildx build --file Dockerfile.build \
			--target export --output type=local,dest=dist/_tmp \
			--platform linux/amd64 \
			--builder $(_BUILDER) . && \
		mv dist/_tmp/pipeline-worker dist/pipeline-worker-linux-amd64 && \
		rm -rf dist/_tmp && \
		echo "  ✅ dist/pipeline-worker-linux-amd64"
	@# arm64
	@mkdir -p dist/_tmp && \
		docker buildx build --file Dockerfile.build \
			--target export --output type=local,dest=dist/_tmp \
			--platform linux/arm64 \
			--builder $(_BUILDER) . && \
		mv dist/_tmp/pipeline-worker dist/pipeline-worker-linux-arm64 && \
		rm -rf dist/_tmp && \
		echo "  ✅ dist/pipeline-worker-linux-arm64"

dist-rpi: _ensure-builder ## linux/arm/v7 바이너리 빌드 (Raspberry Pi 3/4 32-bit)
	@echo "🔨 Raspberry Pi (arm/v7) 바이너리 빌드 중..."
	@mkdir -p dist/_tmp && \
		docker buildx build --file Dockerfile.build \
			--target export --output type=local,dest=dist/_tmp \
			--platform linux/arm/v7 \
			--builder $(_BUILDER) . && \
		mv dist/_tmp/pipeline-worker dist/pipeline-worker-linux-armv7 && \
		rm -rf dist/_tmp && \
		echo "✅ dist/pipeline-worker-linux-armv7"

dist-pizero: _ensure-builder ## linux/arm/v6 바이너리 빌드 (Raspberry Pi Zero W / Pi 1)
	@echo "🔨 Raspberry Pi Zero W (arm/v6) 바이너리 빌드 중..."
	@echo "⚠️  QEMU armv6 에뮬레이션 — 빌드에 10~20분 소요됩니다"
	@mkdir -p dist/_tmp && \
		docker buildx build --file Dockerfile.build \
			--target export --output type=local,dest=dist/_tmp \
			--platform linux/arm/v6 \
			--builder $(_BUILDER) . && \
		mv dist/_tmp/pipeline-worker dist/pipeline-worker-linux-armv6 && \
		rm -rf dist/_tmp && \
		echo "✅ dist/pipeline-worker-linux-armv6  (Pi Zero W / Pi 1 전용)"

dist-all: dist-mac dist-linux dist-rpi dist-pizero ## 모든 플랫폼 바이너리 빌드
	@echo ""
	@echo "✅ 전체 빌드 완료:"
	@ls -lh dist/pipeline-worker-* 2>/dev/null | awk '{print "  " $$5 "\t" $$9}'

dist-clean: ## dist/ 디렉토리 삭제
	@rm -rf dist/ /tmp/pw_build
	@echo "✅ dist/ 삭제됨"

# ── 🔧 설정 ───────────────────────────────────────────────────────────────────

install: ## Python 의존성 설치
	@python3 -m venv .venv
	@.venv/bin/pip install -q -r requirements.txt
	@echo "✅ 의존성 설치됨 (.venv/)"
	@echo "   활성화: source .venv/bin/activate"

clean: ## 로그, PID 파일, 임시 파일 삭제
	@rm -f .worker_pids.json
	@rm -rf logs/*.log __pycache__ pipeline/__pycache__ pipeline/**/__pycache__
	@echo "✅ 정리 완료"

# ── ❓ 도움말 ─────────────────────────────────────────────────────────────────

help: ## 이 도움말 출력
	@echo ""
	@echo "$(BOLD)파이프라인 클러스터 관리$(NC)"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "예시:"
	@echo "  make join ORCH=http://192.168.1.100:4001"
	@echo "  make join ORCH=http://192.168.1.100:4001 TEAMS=planner,implementer"
	@echo "  make run  ORCH=http://192.168.1.100:4001 GOAL='마이크로서비스 설계'"
	@echo "  make build-multiarch REGISTRY=192.168.1.100:5000"
	@echo "  make save  # 오프라인 배포용 tar.gz 생성"
	@echo ""
	@echo "바이너리 빌드 (Python 없이 실행 가능한 단일 파일):"
	@echo "  make dist          # 현재 macOS 바이너리"
	@echo "  make dist-linux    # linux amd64 + arm64 (Docker)"
	@echo "  make dist-rpi      # Raspberry Pi arm/v7 (Docker)"
	@echo "  make dist-all      # 전체 플랫폼"
	@echo ""

BOLD := \033[1m
NC   := \033[0m
