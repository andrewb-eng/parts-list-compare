PYTHON ?= python3

.PHONY: demo test

demo:
	@$(PYTHON) -c 'import sys; sys.exit(sys.version_info < (3, 11) and "Needs Python 3.11 or later. Try: make demo PYTHON=python3.13")'
	@$(PYTHON) trials.py

# Needs pytest. No cache files are written.
test:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m pytest -p no:cacheprovider tests
