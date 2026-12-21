# claude-code-skills — developer tasks.
# Run `make` or `make help` to see available targets.

SHELL := bash
.DEFAULT_GOAL := help
.PHONY: help validate validate-skills lint list clean check ci test-browsing test-pr-evidence

# --- Colors (disabled when not a TTY, e.g. in CI logs) ----------------------
ifneq (,$(findstring xterm,$(TERM))$(findstring color,$(TERM)))
  CYAN  := \033[36m
  BOLD  := \033[1m
  DIM   := \033[2m
  RESET := \033[0m
else
  CYAN  :=
  BOLD  :=
  DIM   :=
  RESET :=
endif

PIXI_VERSION := v0.87.0
SHUX_VERSION := v0.57.2
SHELLCHECK_VERSION := v0.11.0
PIXI := .local/bin/$(PIXI_VERSION)/pixi
SHUX := .local/bin/$(SHUX_VERSION)/shux
SHELLCHECK := .local/bin/$(SHELLCHECK_VERSION)/shellcheck
RUN := "$(PIXI)" run --locked
EVIDENCE_PYTHON := $(abspath .pixi/envs/evidence/bin/python3)
# Match the CI shellcheck job (ludeeus/action-shellcheck severity: warning).
SHELLCHECK_SEVERITY ?= warning

help: ## Show this help
	@printf "$(BOLD)claude-code-skills$(RESET) $(DIM)— make targets$(RESET)\n\n"
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| sort \
		| awk 'BEGIN{FS=":.*?## "}{printf "  $(CYAN)%-16s$(RESET) %s\n", $$1, $$2}'
	@printf "\n"

check: tools-pin-check lint validate test-browsing test-pr-evidence ## Run everything CI runs (lint + validate + tests)
ci: check ## Alias for `check`

validate: validate-skills ## Run all validation

test-browsing: $(PIXI) ## Run offline tests for the browsing-as-you gh-attach helper
	@$(RUN) -e browsing python3 skills/browsing-as-you/scripts/test_gh_attach.py

test-pr-evidence: $(PIXI) $(SHUX) ## Run the pr-evidence script tests
	@PATH="$(abspath $(dir $(SHUX))):$$PATH" SHUX_BIN="$(abspath $(SHUX))" REQUIRE_SHUX=1 \
		UV_CONSTRAINT="$(abspath tests/pr-evidence/constraints.txt)" UV_PYTHON="$(EVIDENCE_PYTHON)" \
		UV_PYTHON_DOWNLOADS=never $(RUN) -e evidence bash tests/pr-evidence/test.sh

validate-skills: $(PIXI) ## Validate every SKILL.md frontmatter (YAML parse + skills CLI cross-check)
	@$(RUN) -e validation npm ci
	@$(RUN) -e validation bash scripts/validate-skills.sh

lint: $(SHELLCHECK) ## Run shellcheck on every tracked shell script
	@if git rev-parse --git-dir >/dev/null 2>&1; then list=$$(git ls-files); \
	else list=$$(find . -type f -not -path './.git/*' -not -path './node_modules/*' -not -path './.local/*'); fi; \
	files=$$(for f in $$list; do head -1 "$$f" 2>/dev/null | grep -qE '^#!.*(bash|sh)' && printf '%s\n' "$$f"; done); \
	if [ -z "$$files" ]; then echo "no shell scripts found"; else \
		echo "$$files" | sed 's/^/  /'; "$(SHELLCHECK)" -S $(SHELLCHECK_SEVERITY) $$files && \
		printf "$(BOLD)shellcheck: clean$(RESET)\n"; fi

$(PIXI):
	bash scripts/install-check-tool.sh pixi "$(PIXI_VERSION)" "$@"

$(SHUX):
	bash scripts/install-check-tool.sh shux "$(SHUX_VERSION)" "$@"

$(SHELLCHECK):
	bash scripts/install-check-tool.sh shellcheck "$(SHELLCHECK_VERSION)" "$@"

.PHONY: tools-pin-check
tools-pin-check: $(PIXI) $(SHUX) $(SHELLCHECK) ## Verify check tools resolve inside the pinned environment
	@$(RUN) -e validation bash scripts/tools-pin.test.sh validation node npm
	@$(RUN) -e browsing bash scripts/tools-pin.test.sh browsing python3
	@PATH="$(abspath $(dir $(SHUX))):$$PATH" $(RUN) -e evidence bash scripts/tools-pin.test.sh evidence python3 ffmpeg ffprobe uv "$(abspath $(SHUX))"
	@bash scripts/shellcheck-pin.test.sh

list: ## List all skills discovered in this repo
	@find skills -mindepth 2 -maxdepth 2 -name SKILL.md -print \
		| sed -E 's#skills/([^/]+)/SKILL.md#  \1#' | sort

clean: ## Remove transient npm dependencies
	@rm -rf node_modules
	@echo "cleaned"
