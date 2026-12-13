#!/usr/bin/env bash
# Introduce a deliberate regression so you can watch CI fail (demo video, part 3).
#   bash scripts/demo_break.sh gate   # evidence gate too permissive -> hallucinated answers
#   bash scripts/demo_break.sh leak   # undeclared docs default to public -> permission leak
# Revert with: git checkout -- qa_engine.py rag_pipeline.py
set -euo pipefail
case "${1:-}" in
  gate) sed -i 's/^GATE_MIN_COVERAGE = 0.5 /GATE_MIN_COVERAGE = 0.05/' qa_engine.py ;;
  leak) sed -i 's/"sensitivity": "restricted", "allowed_roles": \[\], "last_updated": "",/"sensitivity": "public", "allowed_roles": list(ROLES), "last_updated": "",/' rag_pipeline.py ;;
esac
git --no-pager diff --stat 2>/dev/null || true
echo "Regression '$1' applied. Commit it on a branch and open a pull request to see CI fail."
