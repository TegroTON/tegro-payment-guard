# bash all.sh <run>  - one run of every model
r=$1
for m in claude-opus-5-6 claude-sonnet-5-6 claude-haiku-5-5; do python3 loop.py $m $r claude -p --tools= --safe-mode --no-session-persistence --model $m & done
python3 loop.py gpt-6-astra $r codex exec --skip-git-repo-check -s read-only -c model_reasoning_effort=medium {} &
python3 loop.py grok-4.6 $r grok --disable-web-search -p {} &
python3 loop.py gemini-helium-high $r agy --mode plan --model gemini-helium-high -p {} &
python3 loop.py gemini-4-hydrogen-low $r agy --mode plan --model gemini-4-hydrogen-low -p {} &
wait
