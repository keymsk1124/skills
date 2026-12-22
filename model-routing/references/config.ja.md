# 設定リファレンス

`~/.agents/model-routing.yml`。YAML 1ファイル。スキルが直接読み、生成器は要らない。`scripts/validate.rb` で検証する。

## トップレベル

| キー | 必須 | 意味 |
|---|---|---|
| `version` | はい | `1`。それ以外は validator が拒否する。 |
| `updated` | いいえ | 人間向けの日付。自由形式。 |
| `defaults` | はい | フォールバック、クールダウン、既定の役割。 |
| `accounts` | はい | 課金関係と、それを使えるエージェント。 |
| `models` | はい | モデル ID、ベンダー、Effort ラダー、エージェント別スラッグ。 |
| `agents` | はい | 各エージェントへの到達方法と、モデル/Effort の渡し方。 |
| `targets` | はい | エージェント + モデル + Effort の名前付き割当。 |
| `policies` | はい | 上限に達したときの動作。 |
| `roles` | はい | 順序付きのタスク分類と割当。 |
| `assist` | いいえ | Decision による判定の動かし方、確信度のしきい値、委任条件。 |
| `allocation` | いいえ | Effort の下限、上限、調整ルール。 |

## `defaults`

```yaml
defaults:
  role: implementation
  max_hops: 2
  cooldown: 5h
  rate_cooldown: 15m
  fallback_forms: [subscription]
  confirm_cross_form: false
```

| フィールド | 型 | 意味 |
|---|---|---|
| `role` | 役割 ID | どの `when` にも合わないときに使う。存在必須。 |
| `max_hops` | 0以上の整数 | ポリシーが `max_hops` を省略したときのフォールバック上限。 |
| `cooldown` | 期間文字列 | リセット時刻を読めない quota に使う。`5h`、`90m`、`2d`。エージェントが値を分に直し、`state.py cap --minutes` に渡す。 |
| `rate_cooldown` | 期間文字列 | retry-after の無い2回目の rate 制限に使う。既定 `15m`。エージェントが値を分に直し、`state.py cap --minutes` に渡す。 |
| `fallback_forms` | 形態のリスト | フォールバックのホップで許す形態。省略時は3形態すべて。 |
| `confirm_cross_form` | 真偽値 | `true` なら、`accounts.<id>.form` を変えるフォールバックの前に止まる。 |

## `accounts`

アカウントは課金関係であり、ベンダーのモデルファミリーではない。同じプロバイダーを複数のアカウントが使ってよい。

```yaml
accounts:
  openai-sub:
    provider: openai
    form: subscription
    plan: chatgpt-pro
    billing: flat
    agents: [codex, pi]
    limit_windows: [5h, weekly]
    signals: ["usage limit", "rate limit", "429", "try again at"]
```

| フィールド | 必須 | 意味 |
|---|---|---|
| `provider` | はい | 課金する側: `openai`、`anthropic`、`opencode`、`ollama`、または独自ラベル。 |
| `form` | はい | `subscription`、`api`、`local`。フォールバックの形態フィルターと cross-form 検査に使う。 |
| `plan` | いいえ | 人間向けラベル: `chatgpt-plus`、`chatgpt-pro`、`claude-max-20x`、`pay-as-you-go`。推測しない。 |
| `billing` | いいえ | `flat`、`metered`、`free`。情報用。 |
| `agents` | いいえ | このアカウントを使えるエージェント。含まれないエージェントのターゲットは無効。 |
| `limit_windows` | いいえ | 情報用: `[5h, weekly]`、`[monthly]`。 |
| `signals` | いいえ | このアカウントで上限と判定する追加のエラー文字列。 |

アカウント ID は状態のキー。安定させる。名前を変えると記録した上限を失う。

## `models`

```yaml
models:
  claude-opus-5-6:
    account: anthropic-sub
    vendor: anthropic
    efforts: [low, medium, high, xhigh, max]
    slugs:
      claude-code: claude-opus-5-6
      pi: anthropic/claude-opus-5-6
```

| フィールド | 必須 | 意味 |
|---|---|---|
| `account` | はい | `accounts` に存在すること。 |
| `vendor` | いいえ | 独立性検査のモデルファミリー: `openai`、`anthropic`、`deepseek`、`google`、`local`。省略時は `accounts.<id>.provider`。再販が別ベンダーのモデルを持つ場合は明示する（OpenCode Go 上の DeepSeek は DeepSeek）。 |
| `efforts` | はい | `minimal`、`low`、`medium`、`high`、`xhigh`、`max`、`ultra` の空でない部分集合。昇順。 |
| `slugs` | はい | エージェント ID → そのエージェントが受け付ける正確な ID。スラッグの無いエージェントのターゲットは無効。 |

同じモデルを2つのアカウントから使える（例: サブスクの Claude Opus と API キーの Claude Opus）。`account` の違う2つのモデルを定義するか、別アカウントを指すモデルを持つ2つのターゲットを定義する。1つのモデルに2つ目のアカウントを隠さない。

Antigravity はベースのモデル ID と `--effort` フラグを取る。`gemini-4-neon` と `gemini-4-hydrogen` を1回定義し、ターゲットごとに Effort を選ぶ。

## `agents`

```yaml
agents:
  codex:
    kind: cli
    command: 'codex exec -m {slug} -c model_reasoning_effort={effort} - < {prompt_file}'
```

| フィールド | 必須 | 意味 |
|---|---|---|
| `kind` | はい | `native`、`cli`、`subagent_oar`、`manual`。 |
| `command` | `cli` のみ | シェルテンプレート。`{slug}` を含めること。`{effort}`、`{model}`、`{prompt_file}` も使える。 |
| `effort_param` | いいえ | 情報用: ツールのオプション名（`reasoningEffort`、`effort`、`thinking`）。 |
| `from_dsh` | いいえ | 呼び出し元が DSH で、`subagent_oar` 経由でこのエージェントに届くときのアダプタ。 |
| `native_tool` | いいえ | 情報用: そのハーネスのネイティブなサブエージェントツール名。 |
| `notes` | いいえ | 運用者向けの自由記述。 |

`kind: native` はそのエージェントの中でのみ届く。別のハーネスからは届かず、スキルはそう言わなければならない。

`kind: manual` はユーザーがそのアプリを実行する。スキルはターゲットを報告して待ち、派遣せず、manual ターゲットをフォールバックにも使わない。Antigravity は manual ではない。`kind: cli` と `agy -p` を使う。

`kind: subagent_oar`、または `from_dsh.kind: subagent_oar` は DSH 専用。`from_dsh.runtime_by_effort` は Effort を設定済みランタイム別名に対応させ、`target.runtime` が上書きし、`default_runtime` が最後の手段。

コマンドはシェルを通る。パスを引用し、信頼できない文字列を補間しない。ブリーフは先に `{prompt_file}` へ書く。

## `targets`

```yaml
targets:
  astra-high:
    agent: codex
    model: gpt-6.3-astra
    effort: high
```

| フィールド | 必須 | 意味 |
|---|---|---|
| `agent` | はい | `agents` に存在し、モデルのスラッグを持つこと。 |
| `model` | はい | `models` に存在すること。 |
| `effort` | はい | モデルの `efforts` に含まれること。 |
| `runtime` | いいえ | DSH `subagent_oar` のランタイム別名。`runtime_by_effort` を上書き。 |

ターゲットが割当の単位。同じエージェントとモデルを違う Effort で使う役割が2つあるなら、ターゲットを2つ定義する。スキルに Effort 違いを発明させない。

## `policies`

```yaml
policies:
  independent:
    on_limit: fallback
    chain: [astra-high, opus-high, sonnet-high, flash-max]
    max_hops: 2
```

| フィールド | 必須 | 意味 |
|---|---|---|
| `on_limit` | はい | `fallback` または `stop`。 |
| `chain` | はい | 役割自身のターゲットの後に試すターゲット ID の順序。`on_limit` が `stop` なら `chain: []`。 |
| `max_hops` | いいえ | `defaults.max_hops` を上書き。派遣したフォールバックを数え、スキップは数えない。 |
| `require_different_vendor` | いいえ | `true` なら、作成者からの独立を求める役割で、ベンダーが作成者と同じ候補をすべて外す。省略時または `false` なら、そうした候補は別ベンダーの候補をすべて試した後にだけ走る。`references/policy.md` を参照。 |
| `fallback_forms` | いいえ | このポリシーの `defaults.fallback_forms` を上書き。 |

`on_limit: stop` で空でないチェーンは警告。チェーンは無視される。`on_limit: fallback` で空のチェーンはエラー。

タスク失敗時の再試行と切り替え条件は `references/policy.md` に従う。

## 形態フィルター

`fallback_forms` はチェーンのホップ用の許可リストであり、役割の主ターゲット用ではない。アカウントの形態が列挙されていないターゲットは、上限中アカウントと同様に派遣前に飛ばす。既定は全形態。`[subscription]` にすると、従量 API とローカルのアカウントは種別として定義したままフォールバック不能になる。ポリシーは独自の `fallback_forms` で上書きできる。`manual` エージェントのターゲットは形態にかかわらず飛ばす。派遣できるエージェントが無いため。

## `roles`

```yaml
roles:
  - id: review
    when: "The task is to review a diff or an artifact for defects before integration."
    use: [astra-med, opus-high, flash-max]
    policy: independent
    vendor: different_from_author
    read_only: true
```

| フィールド | 必須 | 意味 |
|---|---|---|
| `id` | はい | 一意。`defaults.role` から参照される。 |
| `when` | はい | 主たる作業を述べる1〜2文。先に一致したものが勝ち、ファイル順が優先度。 |
| `use` | はい | ターゲット ID、またはターゲット ID のリスト。 |
| `policy` | はい | `policies` に存在すること。 |
| `select` | いいえ | `first`（既定）、`all`、`cross_vendor`。`first` は最初の適格ターゲット。`cross_vendor` は `first` と同じく1件を選び、常に作成者からの独立を適用する。 |
| `vendor` | いいえ | `any`（既定）、`different_from_author`。`different_from_author` は対象を作ったモデルを使わず、別ベンダーを優先する。規則は `references/policy.md` にある。 |
| `read_only` | いいえ | `true` ならサブエージェントに書き込みツールを与えない。役割の派遣が守ること。 |

最も具体的なルールを先に置く。先に一致したものが勝つ。例もその順。

`select: all` はターゲットごとに1つのサブエージェントを走らせる。パネルであり、レースではない。`select: cross_vendor` は1つのターゲットだけを走らせる。

## `allocation`

```yaml
allocation:
  effort_floor: low
  effort_ceiling: xhigh
  effort_adjust:
    - when: "The work is the hardest or subtlest part of the task, or two attempts already failed."
      delta: 1
    - when: "The task is a review or judge of concurrency, security, auth, data migration, or a public API."
      delta: 1
    - when: "The work is mechanical with a fixed spec."
      delta: -2
    - when: "The work is routine and judgment-light."
      delta: -1
```

| フィールド | 必須 | 意味 |
|---|---|---|
| `effort_floor` | いいえ | 既定 `low`。負の調整を止める。 |
| `effort_ceiling` | いいえ | 既定 `xhigh`。正の調整を止める。明示的なターゲットは制限しない。 |
| `effort_adjust` | いいえ | 順序付きルール。先に一致した1つだけ適用。`delta` は整数。 |

共通ラダーは `minimal < low < medium < high < xhigh < max < ultra`。段階を持たないモデルは、その以下で最も高い列挙段階を使う。

## `assist`

```yaml
assist:
  enabled: false
  mode: off
  threshold: 0.90
  delegate_when:
    - "独立したレビューが有効な作業。"
    - "互いに独立した作業を並行して進められる。"
```

この節を省くと経路選択は手元で行う。節を書く場合は `enabled`、`threshold`、`delegate_when` を指定し、`mode` は省略できる。`mode` は、同じ親ディレクトリにある [decision-check](../../decision-check/SKILL.ja.md) を経路選択にどう使うかを決める。

| `mode` | `enabled` | 動き |
|---|---|---|
| `off` | `false` | 経路選択を手元で行う。 |
| `shadow` | `false` | 作業ごとに説明を Decision に送るが、役割・Effort・委任はエージェントが自分で決める。スクリプトは Decision の答えを、選んだ役割と並べて記録する。 |
| `on` | `true` | 以下のとおり、Decision の役割、Effort の調整値、委任の答えを使う。 |

`enabled` は、Decision の答えが役割を決めるときだけ `true` にする。`mode` があるとき、これ以外の `enabled` はvalidatorがエラーにする。`mode` がなければ `enabled` だけで `on` と `off` を選ぶ。YAML は引用符のない `off` と `on` を真偽値として読む。validatorはそれを単語に戻すので、引用符は付けても付けなくてもよい。失敗の分類（`assist.py failure`）は `on` のときだけ動く。

`threshold` は0〜1の数値で、確信度がこの値以上なら採用する。`mode: on` にする前に、暫定値0.90を実際の依頼で調整する。`delegate_when` にはプロジェクトの作業規則にある委任条件を1件以上、空でない文字列のリストで写す。

`scripts/assist.py` は `ruby scripts/validate.rb --assist-json` で検証済みの設定（解決した `mode` を含む）を読む。作業の説明とともに、役割の ID と `when` から作った `choice` 1問、Effort の調整条件と委任条件それぞれに対応する `noul` を1回で送る。API が選択肢の ID を並べ替えるため、役割の優先順位を問いの本文に書く。`assist` 節がある場合は `mode: off` でも、該当なしを表す `other` を予約し、役割を254件まで、Effort の調整条件と委任条件を合わせて999件までとする。

`on` では、しきい値を満たせば役割とその確信度 `p` を返す。役割の確信度不足、`other`、応答を取得できない場合は `decided_by=agent` を返す。各条件は確信度を満たし `noul > 0.5` なら「はい」、`noul < 0.5` なら「いいえ」、同点か確信度不足なら未確定とする。

- `effort_delta` はファイル順で最初の「はい」を使う。先に未確定の条件があれば `null`、すべて「いいえ」なら0を返す。`references/policy.md` の段階と上下限に従う。
- `delegate` は「はい」が1つでもあれば真、すべて「いいえ」なら偽、それ以外は `null` になる。
- 失敗の分類にも同じしきい値を使う。アカウントの `signals` を大文字と小文字を区別せず部分一致で確認し、次に `references/dispatch.md` の判定表を確認する。どちらにも一致しない場合だけ Decision に送る。
- 役割選択、`shadow` の記録、失敗の分類では、待ち時間の目安を3秒とする。`DECISION_CHECK_MAX_WAIT` がさらに短い場合はその値を優先する。HTTP のタイムアウトはソケット操作ごとに適用するため、呼び出し全体では設定値を超えることがある。`busy` ならエージェントが手元で判定する。

### `shadow` の実行を記録する

`shadow` では、`assist.py route` が `on` と同じ問いを送り（呼び出し記録の `purpose` は `route-shadow`）、`{"decided_by": "agent", "reason": "shadow", "assist": "shadow", "record": "<id>"}` を出力する。出力に `role`、`effort_delta`、`delegate` は入らない。エージェントはいつもどおり役割を決め、設定済みの役割 ID（`other` 以外）を付けて `assist.py record <id> <role>` を実行する。`record` は `{"recorded": true}` を出力する。

どちらのコマンドも経路選択を止めない。Decision が使えない場合、時間切れの場合、想定外の形で答えた場合は、その理由を記録に残す。記録を書けない場合、`route` は `record` なしで `"reason": "shadow_log_error"` を出力し、`record` は `{"recorded": false, "reason": "log_error"}` を出力する。`record` は `shadow` のときだけ書き、それ以外では `{"recorded": false, "reason": "disabled"}` を出力する。追記を守るロックの中で記録を読み、同じ `<id>` の `suggest` 行があることを確かめる。`route` が発行していない `<id>` や、設定にない役割は `{"recorded": false, "reason": "invalid_request"}` を返す。入力が空のとき、`route` は `assist` を付けずに `"reason": "empty_input"` を出力する。設定を読めないとき、`route` と `record` はどちらも `"reason": "unavailable"` を出力する。

記録は `~/.agents/model-routing/shadow.jsonl`（`MODEL_ROUTING_SHADOW` で上書き）に置く。decision-check の状態と同じ `~/.agents` の下で、どのリポジトリの外でもある。スクリプトはディレクトリを 0700、ファイルを 0600 の権限で作る。作業の説明は個人の内容なので、入力を残さない decision-check の `calls.jsonl` とは別のファイルにする。不要になったら削除する。

各行は排他ロックのもとで追記する JSON オブジェクトである。1回の実行で、`id` で結ばれた2行を書く。

```json
{"kind": "suggest", "id": "<id>", "time": "<UTC>", "input": "<作業の説明>", "decision": {"answers": {"role": {"choice": "review", "confidence": 0.93}, "effort_0": {"noul": 0.1, "confidence": 0.9}, "delegate_0": {"noul": 0.7, "confidence": 0.8}}}}
{"kind": "chosen", "id": "<id>", "time": "<UTC>", "role": "review"}
```

- Decision が使える答えを返さなかったとき、`decision` は `{"status": "unavailable", "reason": "<コード>"}` になる。理由は decision-check のコード（たとえば `busy`、`missing_key`）、decision-check クライアントがない場合の `missing_client`、`invalid_response`、`error` のいずれか。
- スクリプトは各答えの値と確信度だけを残す。`effort_<i>` と `delegate_<i>` は、呼び出し時の設定での条件の位置に対応する。
- 同じ `id` の `chosen` 行が複数あれば、後の行が前の行に代わる。最後の行が途中で切れていても、次の記録は新しい行から始まる。
- `route` が `assist` を出力したときは `route:` 行に `assist=shadow` を付ける。履歴のどの経路が記録に対応するかが分かる。`references/policy.md` を参照する。

### 役割選択を評価する

スキルのディレクトリから実行する。すべての Git 作業ツリーの外に、所有者だけが読み書きできる JSONL ファイルを新規作成する。

```sh
dir=$(mktemp -d)
python3 scripts/route_eval.py extract "$dir/routes.jsonl" --since 2026-12-14
```

`extract` は既定で `~/.claude/projects/**/*.jsonl` の全期間を読む。`--projects` で記録のディレクトリを選び、`--since` で現地時間の開始日を指定できる。アシスタントの `route:` 行にある設定済みの役割を正解とする。`decided_by=agent` の行とこの欄がない行を使い、`decided_by=decision` の行を除く。

入力には経路の行と同じ本文にあるアシスタントの説明を使う。委任時は `delegate_task`、`t3_thread_launch`、`Agent` のタイトルと指示書の冒頭を優先する。同じターン内で委任の経路と呼び出しの数が一致するときは、途中にツール結果があっても順番に対応付ける。対応があいまいな場合や指示書が短すぎる場合はアシスタントの本文を使う。経路の行と通知の見出しを取り除き、冒頭の3文まで（最大600文字）を取り出す。40文字以上の説明を残す。利用者の発言、ツール結果、思考ブロックは入力から除く。

ファイルを手元で確認する。同じ説明が繰り返し出てくるときは役割との対応を確かめる。非公開の情報を取り除き、送信が認められた例だけを残す。次の2つのコマンドは `assist.mode` にかかわらず標本をサービスに送り、クライアントの通常の待ち時間を使う。

```sh
python3 scripts/route_eval.py evaluate "$dir/routes.jsonl" --limit 300
python3 scripts/route_eval.py evaluate "$dir/routes.jsonl" --limit 300 --no-other
```

`evaluate` はファイルと件数が同じなら同じ標本を使う。既定では通常の経路選択と同じ問いを送る。`--no-other` を付けると設定済みの役割（2件以上）だけを選択肢にする。どちらも `other` を予約し、設定や正解にこの役割がある場合はエラーを返す。

評価結果には、過去の役割との全体の一致率、混同表（行が過去の役割、列が予測）、しきい値ごとの採用数と一致率を出す。`other` は全体では不一致に数え、各しきい値では採用から外す。0.50〜1.00を0.05刻みで調べ、採用が20件以上で一致率90%以上になる最小の値を候補にする。候補が出なければ十分な裏付けが得られていない。採用前に別の作業例で確かめる。

### `shadow` の記録を評価する

```sh
python3 scripts/route_eval.py evaluate --shadow
python3 scripts/route_eval.py evaluate --shadow path/to/shadow.jsonl
```

`evaluate --shadow` は、各 `suggest` 行を対応する `chosen` 行と結び、Decision の役割とエージェントが選んだ役割を比べる。サービスは呼ばない。パスを省くと既定の記録を読む。記録に実際の問いへの答え（`other` を含む）が残っているので、`--limit` と `--no-other` は受け付けない。

評価結果には、標本の評価と同じ集計（全体の一致率、混同表（行が選んだ役割、列が Decision の役割）、しきい値ごとの採用数と一致率、しきい値の候補）を出す。加えて `records`（記録の件数）、`unavailable`（`chosen` の有無にかかわらず、Decision が使える役割を返さなかった件数）、`unrecorded`（最後の `chosen` 行がない、`other`、または役割でない件数）、`orphans`（`chosen` 行があって `suggest` 行がない `id` の数）を出す。1件の記録が `unavailable` と `unrecorded` の両方に数えられることがある。比べた件数（`count`）は、どちらにも入らない記録の数である。空行、途中で切れた行、形式の違う行は読み飛ばす。結果は件数だけで、作業の説明は含めない。

## 検証ルール

validator が次を検査する。エラーは直し、警告は確認する。

- 必須のトップレベルキーがあり、`version` が `1`。
- 各アカウントに `provider` と有効な `form` があり、列挙されたエージェントが存在する。
- 各モデルに存在するアカウント、有効な Effort が1つ以上、存在するエージェントのスラッグが1つ以上ある。
- 各ターゲットのエージェントがスラッグを持ち、Effort がモデルのラダーにあり、エージェントがアカウントに許可されている。
- 各ポリシーのチェーンのターゲットが存在し、`fallback` は空でないチェーンを持つ。
- 各役割 ID が一意で、`when` が空でなく、`use` のターゲットが存在する。`select` は `first`・`all`・`cross_vendor`、`vendor` は `any`・`different_from_author` のいずれかで、`read_only` は真偽値。
- 各ポリシーの `max_hops` は0以上の整数で、`require_different_vendor` は真偽値。
- `defaults.role` が存在し、`defaults.max_hops` が0以上の整数。
- `defaults.cooldown`、`defaults.rate_cooldown`、`defaults.fallback_forms`、`defaults.confirm_cross_form` の型が正しい。列挙された形態は `subscription`、`api`、`local` のいずれか。ポリシーの `fallback_forms` も同じ。
- Effort の下限が上限以下で、差分が整数。
- `assist.enabled` は真偽値。`assist.mode` がある場合は `off`・`shadow`・`on` のいずれかで、`assist.enabled` は `on` のときだけ `true`。
- すべてのエージェントの `kind` は `native`、`cli`、`subagent_oar`、`manual` のいずれかで、`cli` エージェントの `command` は `{slug}` を含む。
- `assist.threshold` は0〜1の数値で、`assist.delegate_when` は空でない文字列の空でないリスト。
- `assist` がある設定は役割 ID `other` を予約し、役割を254件まで、Effort と委任の条件を合わせて999件までとする。

## 秘密情報

API キー、OAuth トークン、Cookie をこのファイルに置かない。エージェントは自分の認証情報を読む。プロバイダーが環境変数を必要とするなら、その **名前** をアカウントの近くのコメントに書き、値は書かない。
