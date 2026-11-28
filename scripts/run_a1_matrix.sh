#!/usr/bin/env bash
# A1 experiment matrix: 3 projects x 3 retrieval conditions x 1 seed.
#
#   strategy 1 = upstream closest-test (reproduction baseline)
#   strategy 2 = Random(1) (lower bound)
#   strategy 4 = A1 semantic ranking
#
# Costs real money: every project run makes many DeepSeek calls.  Run it in the
# evening/weekend (off-peak pricing) and only after activating the venv:
#
#   source ~/venvs/testweaver/bin/activate
#   bash run_a1_matrix.sh
#
# Override the defaults with env vars, e.g. PROJECTS="17" STRATEGIES="1 4".
set -euo pipefail

cd "$(dirname "$0")"
export PYTHONPATH="$(pwd)"

PROJECTS="${PROJECTS:-17 20 22}"    # pytutils, tornado, typesystem
STRATEGIES="${STRATEGIES:-1 2 4}"
LOG_DIR="${LOG_DIR:-../logs}"

if ! command -v python >/dev/null 2>&1; then
    echo "error: no 'python' on PATH. Activate the venv first:" >&2
    echo "  source ~/venvs/testweaver/bin/activate" >&2
    exit 1
fi

if ! python -c "import dotenv" >/dev/null 2>&1; then
    echo "error: python-dotenv missing in the active interpreter" >&2
    exit 1
fi

case " $STRATEGIES " in
    *" 4 "*)
        if ! python -c "import sentence_transformers" >/dev/null 2>&1; then
            echo "error: strategy 4 needs sentence-transformers in the venv" >&2
            exit 1
        fi
        export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
        ;;
esac

mkdir -p "$LOG_DIR"

for idx in $PROJECTS; do
    for strategy in $STRATEGIES; do
        stamp="$(date +%Y%m%d_%H%M%S)"
        log="$LOG_DIR/a1_idx${idx}_s${strategy}_${stamp}.log"
        echo "=== test-index=$idx strategy=$strategy -> $log"
        python ablate_choose_test.py \
            --test-index "$idx" \
            --strategy "$strategy" \
            --config "s${strategy}" >"$log" 2>&1
    done
done

echo "done. results under scripts/output/cm.s<strategy>/"
