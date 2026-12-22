# 派遣リファレンス

各エージェントへの到達方法と、上限とタスク失敗の見分け方。マシン固有の詳細は設定が持つ。このファイルは間違えやすい形をまとめる。

## Effort ラダー

共通ラダーは `minimal < low < medium < high < xhigh < max < ultra`。すべてのエージェントがすべての段階を持つわけではない。

| エージェント | パラメーター | 受け付ける段階 |
|---|---|---|
| DSH | ネイティブなサブエージェントの `reasoningEffort`、またはプロファイル既定 | `low` … `max` |
| Codex | `-c model_reasoning_effort=<level>`、または `config.toml` の `model_reasoning_effort` | `none`、`minimal`、`low`、`medium`、`high`、`xhigh`、`max`、`ultra` |
| Claude Code | 起動時の `--effort <level>`。`Agent` ツールは継承することがある | `low`、`medium`、`high`、`xhigh`、`max` |
| Pi | `--thinking <level>`、または `--model` の `:<level>` 接尾辞 | `off`、`minimal`、`low`、`medium`、`high`、`xhigh`、`max` |

段階が拒否されたら、二度と渡さない。その以下で最も高い受け付ける段階に合わせ、そう言う。

## 実行方法の選択

実行環境のツールと委任の規則に従う。別のエージェントを使う場合は `references/config.md` に従って `agents.<id>` を参照する。CLI の `{slug}`、`{model}`、`{effort}`、`{prompt_file}` には選択したターゲットと依頼文の値を使う。アダプタが不足していれば報告する。手動実行の主ターゲットではユーザーの実行結果を待つ。

## DSH

使用中のプロファイルの `agent-default-model` と利用可能なランタイムを確認する。対応するターゲットにはネイティブのサブエージェントを使う。`subagent_oar` では `target.runtime`、`runtime_by_effort[effort]`、`default_runtime` の順で選ぶ。別名が指定モデルと Effort に対応することを確認し、1回の呼び出しに依頼内容をすべて含める。

## Codex

```sh
codex exec -m gpt-6.3-astra -c model_reasoning_effort=high - < brief.md
```

- `-` は標準入力からブリーフを読む。`exec` が非対話の面。プロバイダーが名前を変えたら `pi --list-models` か Codex のモデル一覧で Astra の ID を確認する。
- `~/.codex/config.toml` は既定モデル（`model`）と Effort（`model_reasoning_effort`）を持つ。このスキルから書き換えず、呼び出しごとに上書きする。
- Codex のステータス行は `5h` と週次のウィンドウを表示できる。プランやアカウントを名指しする quota エラーはアカウント単位。モデルを名指しするものはそのモデルを飛ばす。
- Codex ハーネスの中では `spawn_agent` がネイティブな面。モデルと reasoning effort のパラメーターは版で変わる。対応するパラメーターを渡し、ツール側で Effort が決まる場合は `effort=inherited` と記録する。

## Claude Code

```sh
claude -p --model claude-opus-5-6 --effort high < brief.md
```

- `-p`/`--print` が非対話。`--model` は ID、`--effort` は `low` … `max`。
- Claude Code ハーネスの中では、`Agent` ツールはモデルを受け付けるが Effort は受け付けないことがある。その場合、セッションの `--effort` が適用される段階。どちらも無ければ `effort=inherited` と記録する。
- Claude の上限は結果テキストに出る（`usage limit reached`、`5-hour limit`、`weekly limit`、`resets at`）。リセット文言を `retry_after` の根拠にする。

## Pi

```sh
pi -p --model anthropic/claude-opus-5-6:high < brief.md
# 同等:
pi -p --model anthropic/claude-opus-5-6 --thinking high < brief.md
```

- `--model` は `provider/id` と任意の `:<thinking>` 接尾辞を取る。`--thinking` が接尾辞を上書きする。モデル ID 自体にコロンがある場合（`ollama/gemma4:26b`）は `--thinking` を優先する。
- `pi --list-models` が利用可能なものを列挙する。`~/.pi/agent/settings.json` は `defaultModel`、`defaultProvider`、`enabledModels` を持つ。
- Pi のモデル ID はプロバイダー接頭辞を含む。DSH のモデル ID は含まないことがある。別々のスラッグにする。
- `subagent` 拡張がモデルと thinking レベルを受け付けるなら渡す。受け付けなければ CLI を使う。

## Antigravity (Google AI Pro)

```sh
agy --model gemini-4-neon --effort high -p="$(cat brief.md)"
```

ベースモデルの ID を `--model`、Effort を `--effort` で渡し、プロンプトは `-p="<プロンプト>"` の形で渡す。`agy -p` は直後の引数をプロンプトとして読むので、プロンプトは必ず `=` で `-p` に付ける。権限の確認が必要な場合は実行環境の承認手順に従う。

## T3 Code

実行環境の委任規則に従ってツールを選ぶ。`delegate_task` を使う場合は `target.providerInstanceId` と `target.model` を指定し、プロバイダーが対応するときだけ `target.options` に Effort を渡す。

## ブリーフを渡す

ブリーフをファイルに書き、コマンドに標準入力から読ませる。シェルの長さ制限と引用の事故を避けられる。

```sh
brief=$(mktemp -t model-routing-brief.XXXXXX)
cat > "$brief" <<'EOF'
Goal:
Scope:
Constraints:
Verification:
Return:
EOF
codex exec -m gpt-6.3-astra -c model_reasoning_effort=high - < "$brief"
rm -f "$brief"
```

ターゲットの worktree で実行する。並列ワーカーにはそれぞれの worktree か出力先を与える。親の会話をブリーフに貼らない。

CLI が標準入力からブリーフを読まない版なら、プロンプト引数で渡す（`claude -p "$(cat brief.md)"`、`pi -p "$(cat brief.md)"`）。一度 `--help` で確認し、推測しない。

## 上限のシグナル

| 分類 | よくある文言 |
|---|---|
| `quota` | `usage limit`、`quota exceeded`、`insufficient_quota`、`plan limit`、`weekly limit`、`credits exhausted` |
| `rate` | `429`、`too many requests`、`rate_limit_exceeded`、`retry-after`、`slow down` |
| `auth` | `401`、`403`、`invalid api key`、`not logged in`、`OAuth token expired` |
| `model-missing` | `model not found`、`unknown model`、`unsupported model`、`invalid model` |
| `transient` | `500`、`502`、`503`、`504`、`timeout`、`connection reset` |
| `task` | テスト失敗、誤った出力、拒否、未完成の成果物 |

裸の `429` は rate 制限であり、quota の証拠ではない。同じメッセージに quota の語があればそちらが勝つ。
