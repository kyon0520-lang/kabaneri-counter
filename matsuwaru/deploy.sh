#!/bin/bash
# 本番（Cloudflare Pages）へ出す。リポジトリ直下で実行する。
# CHANGED=true（今回コミットした）か、本番の状態ファイルが手元と違うときだけ出す。
# Cloudflare の一時的な障害に備えて、間をあけてやり直す。
local_data=$(python3 -c 'import json;print([v.get("data") for v in json.load(open("status/matsuwaru.json"))["stores"].values()])')
remote_data=$(curl -fsS --max-time 30 "https://minnanoslot.com/status/matsuwaru.json?x=$RANDOM" | python3 -c 'import json,sys;print([v.get("data") for v in json.load(sys.stdin)["stores"].values()])' 2>/dev/null)

if [ "$CHANGED" != "true" ] && [ "$local_data" = "$remote_data" ]; then
  echo "本番は最新。デプロイしない"
  exit 0
fi

for i in 1 2 3 4; do
  if npx --yes wrangler@4 pages deploy . --project-name=kabaneri-counter --branch=main; then
    exit 0
  fi
  echo "::warning::デプロイに失敗（${i}回目）"
  if [ "$i" != "4" ]; then sleep $((i * 60)); fi
done
echo "::error::デプロイに4回失敗しました"
exit 1
