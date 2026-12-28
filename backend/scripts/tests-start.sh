#! /usr/bin/env bash
set -e
set -x

python app/tests_pre_start.py

COVERAGE_TITLE="${1:-coverage}" bash scripts/test.sh
