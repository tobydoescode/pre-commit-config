# pre-commit hooks repo - local test runner.
#
# Runs the pytest suite that proves the hooks in .pre-commit-hooks.yaml behave.
# Consumers never use this - they reference hooks by id from their own
# .pre-commit-config.yaml - and CI runs the same target.

UV ?= uv

.DEFAULT_GOAL := test
.PHONY: test

test: ## Run the pre-commit hook test suite
	$(UV) run --locked pytest
