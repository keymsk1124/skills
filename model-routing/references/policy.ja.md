# ルーティングポリシー

決定の正確な順序と、間違えやすいケース。

## 作成者からの独立

`vendor: different_from_author` または `select: cross_vendor` の役割は、作成者（レビューや判定の対象を作ったモデル）から独立して走る。モデルのベンダーは `models.<id>.vendor` を使い、省略時はモデルのアカウントの `provider` を使う。

- 対象を作った実行の `route:` 行と `fallback:` 行から作成者を特定する。対象に出力が含まれるモデルはすべて作成者に数え、親が自分で対象を編集したなら親も含める。judge では全候補を作ったモデルが作成者になる。ユーザーが作成者として名指ししたモデルも数える。
- 作成者のモデルを使うターゲットは使わない。同じモデルで Effort だけ違うものも作成者のモデルである。
- 残る候補を、どの作成者ともベンダーが異なる別ベンダーの候補と、作成者と同じベンダーの候補に分ける。`use` と、`on_limit` が `fallback` ならチェーンにある別ベンダーの候補をすべて試してから、作成者と同じベンダーの候補を試す。役割のポリシーが `require_different_vendor: true` なら、作成者と同じベンダーの候補を外す。
- `on_limit: fallback` なら、主ターゲットは `use` の別ベンダーの候補から選ぶ。どれも使えなければフォールバックを始める。その候補の列の末尾には、`use` とチェーンにある作成者と同じベンダーの候補が並ぶ。
- 実行するターゲットについて、作成者と `independence=vendor` または `independence=model` を報告する。
- 作成者が不明なら候補を残し、`independence check did not run` と報告する。ハーネス名から作成者を推測しない。1つのハーネスは複数のベンダーを持てる。
- `use` と、`on_limit` が `fallback` ならチェーンに候補が1つも残らなければ停止する。

## 主ターゲットの選択

利用可否の確認前に独立の規則を適用する。作成者からの独立を求める役割では、以下の候補は規則が主ターゲットに認めるものだけを指す。

- `first`（既定）と `cross_vendor` は1件を選ぶ。`cross_vendor` は役割の `vendor` が `any` でも独立の規則を適用する。適格な候補のうちユーザー指定を優先し、それ以外は記載順に選ぶ。利用可能な候補がなく、接続可能な候補が上限または認証ブロックで使えない場合は、接続可能な最優先候補を起点にフォールバックを判定する。全候補に接続できない場合は不足するアダプタを報告して停止する。
- `all` は適格なターゲットごとに1席を割り当てる。全席で同じ事前確認を行う。利用できない席や再試行後も失敗した席は代替せずに外す。開始時と結果報告時の両方で2席以上を必要とする。

## 事前確認

ターゲットごとに、そのアカウントを状態から読む。

```
entry = state.accounts[account]

blocked  if entry.status == "blocked"
capped   if entry.status == "capped" and (entry.retry_after is missing or in the future)
usable   otherwise
```

期限切れの上限は使える。成功した実行の後に解除する。実行そのものが証拠であり、その前には解除しない。

アカウントを名指しする上限はアカウント単位。`openai-sub` が上限中なら、次はすべて使えない。

- `astra-high`（codex、gpt-6.3-astra、high）
- `astra-med`（codex、gpt-6.3-astra、medium）
- `astra-low`（codex、gpt-6.3-astra、low）

上限中アカウントが早く回復したか確かめるために叩かない。記録した `retry_after` を使う。

アカウントに加えてアダプタとモデル固有の上限を確認する。`state.py check <account>` は利用可能なら0、利用不可なら3を返す。状態の読み取りエラーでは停止する。

## 失敗時の処理

- `quota` と `auth` は下記の状態更新に進む。`rate` は指定時間または30〜60秒待って1回、`transient` はそのまま1回再試行する。`model-missing` は拒否されたスラッグを報告し、今回の実行では以降の候補から外す。
- `task` は失敗の証拠と不足した情報を添えて1回再試行する。Effort を上げる場合は設定上限内で対応する1段階までとする。再びタスクが失敗したら、最後に1回まで実行し、証拠を報告して終了する。タスク失敗時はアカウント状態を維持する。
  - `when` が成果物に合い、過去の失敗も条件に挙げる役割（例ではコードの `hard-problem`）があり、その役割がまだこの作業を実行していなければ、最後の1回はファイル順より優先してその役割に渡す。失敗した役割のポリシーが `on_limit: stop` でも同じで、`on_limit` は上限だけを扱う。利用者が役割・ターゲット・モデルのどれかを指定した場合は、その指定を保って次の項目に従う。両方の失敗を依頼文に書き、新しい経路として実行する。役割と Effort はこの規則で決まるので、`assist.py route` を呼ばずに `decided_by=agent` と記録する。新しい経路はホップ数を新たに数え、上限への対応はその役割のポリシーに従う。主ターゲットがこの作業を実行済みなら、その役割のチェーンから始める。上限で別のターゲットに移っても最後の1回のままなので、最初の `task` 失敗で作業を終了する。
  - それ以外は、下記の条件を満たす同一アカウント内のチェーンの候補で1回試す。利用者がターゲットかモデルを指定した場合は、それに合う候補だけを対象にする。該当する候補がなければ、両方の失敗を報告して終了する。
- 失敗するたびに分類し、次の候補を検討する前に状態を更新する。パネルには上記の席の規則を使う。単独実行では、上限や認証ブロックで主ターゲットが使えない場合、または失敗時の処理を終えた場合に次のチェーンを使う。

## フォールバック

`max_hops` と `fallback_forms` はポリシーの値を優先し、省略時は対応する既定値を使う。どちらにも回数の指定がなければチェーンを一巡する。走査位置とホップ数は経路ごとに持つ。同じ作業で試したターゲットは、後の経路でも候補から外す。同じターゲットでの再試行は数えない。`max_hops: 0` なら切り替えは0回。

`last_run` は、**失敗時の処理**の最後の1回をこの経路がどう実行しているかを表す。その段階より前は `none`、引き受けた役割の新しい経路では `role`、同一アカウント内の候補で試すときは `chain` とする。

```
if policy.on_limit == "stop": report and stop
previous = primary, or the first use target when the independence rule removed them all
candidates = chain
if author independence:
    drop author models from candidates
    append the author-vendor targets of use
    move author-vendor targets after the other-vendor targets
    under require_different_vendor, drop author-vendor targets
hops = 0
for target in candidates:
    if hops >= max_hops: break
    skip primary and targets already tried
    skip manual targets, missing adapters and rejected slugs
    skip unavailable accounts and models capped for this run
    skip forms outside fallback_forms
    if last_run == chain:
        skip targets on a different account from previous
        skip targets that do not match the target or model the user named
    if confirm_cross_form and form(target) != form(previous): pause for approval
    announce the switch and dispatch
    hops += 1
    previous = target
    if success: return
    classify failure and update state
    if last_run == chain: break
    if last_run == role and the failure is task: break
    apply failure handling before continuing
    if another role took the last run: return that route's result
report attempts and skipped candidates
```

## 状態

`python3 ~/.agents/skills/model-routing/scripts/state.py` に `cap <account> --kind quota|rate|auth` を渡す。リセット時刻が分かっているときは、`2026-12-11T15:00:00+09:00` のように UTC オフセットを含む ISO 時刻を `--until` に渡す。`state.py` はオフセットのない時刻を UTC として読む。そうでなければ `defaults.cooldown`（quota）または `defaults.rate_cooldown`（rate）を分に直し、`--minutes` に渡す。`state.py` は設定を読まない。どちらのオプションもなければ quota は 300 分、rate は 15 分を使う。アカウントごとに1件と最新のイベント20件を保持する。診断情報は機密を含まないものに限る。

- `quota` → `status: capped`、`retry_after` = 読んだリセット時刻、または `now` + `--minutes`（既定300分）。
- `rate`（2回目）→ `status: capped`、`kind: rate`、`retry_after` = `now` + `--minutes`（既定15分）または `retry-after` の値。
- `auth` → `status: blocked`、自動失効なし。
- そのアカウントでの成功 → **上限** を解除する。**ブロック** は人間が解除するまで残る。
- 期限切れのエントリは無視し、`gc` が削除する。

`model-missing` や `task` の失敗で上限を書かない。悪いモデル ID は設定のバグであり、使い切ったアカウントではない。

モデル単位の上限はアカウントの上限ではない。エラーが1つのモデルを名指しし（例: Opus の週次上限）、同じアカウントの別モデルがまだ答えるなら、その実行ではそのモデルのすべてのターゲットを飛ばし、次のターゲットを試す。アカウントのエントリは書かない。アカウント、プラン、アカウント共有のウィンドウを名指ししたときだけアカウントの上限を書く。

状態の更新は順番に行う。期限切れの上限は成功後に `clear <account>` で解除する。認証ブロックの解除は人間が行う。

## ワークケース

### 1. タスク途中の OpenCode Go レート制限

`implementation` は `flash-high`（DSH、OpenCode Go サブスク）で走る。プランが `429 rate_limit_exceeded` を返す。一度待って再試行し、再試行も失敗する。`opencode-go` に `rate` の上限を、`defaults.rate_cooldown` から分に直した `--minutes 15` で記録し、`standard` を歩く。

- `astra-med`（OpenAI サブスク）— 使える。実行する。
- 報告: `fallback: flash-high -> astra-med (opencode-go rate; policy=standard)`。

タスクは新しいターゲットで同じブリーフからやり直す。途中の成果物を検証済みのようにフォールバックへ渡さない。

### 2. フォールバックなしのサブスク上限

DeepSeek が変更を書いたので、`review` は `astra-med` で走る。UTC+9 のセッションでは、Codex が `You've hit your usage limit. Try again at 3:00 PM.` を返す。`openai-sub` を 15:00（UTC+9）まで上限中にする。`independent` にはチェーンがあるので、上限中の `astra-high` を飛ばして `opus-high` へ進む。ポリシーが `no-fallback` なら、止まって報告する。

```
stopped: astra-med (openai-sub quota, retry_after=2026-12-11T06:00:00Z)
policy=no-fallback has no chain. No work was run on another account.
```

作成者のモデルで黙ってレビューを実行しない。

### 3. Claude の5時間上限

`final-review` は `opus-high` で走る。Claude Code が `Claude usage limit reached. Resets at 14:00.` を返す。`anthropic-sub` を上限中にする。役割はレビュアーを作成者のモデルから外す。DeepSeek が変更を書いたなら次は `astra-high`（OpenAI）で走る。Astra が書いたなら `astra-high`（作成者のモデル）と `sonnet-high`（上限中の `anthropic-sub`）を飛ばし、`flash-max` を実行する。独立の水準を報告する。

### 4. 拒否されたモデル ID

ターゲットのスラッグがインストール済み CLI に合わない（`model not found`）。アカウントを記録せず、同じスラッグを再試行しない。拒否されたスラッグを報告し、フォールバックの規則を適用する。次の実行の前に設定を直す。

### 5. パネル席が上限

`panel` は `[flash-high, astra-high, opus-high]` を `select: all` で使う。`openai-sub` が上限中。`astra-high` の席を落とし、残り2つを走らせ、報告する。

```
panel: 2/3 seats (astra-high dropped: openai-sub quota until 15:00)
```

2席を下回るなら、止まってパネルを実行できないと報告する。1モデルのパネルはパネルではない。

### 6. 作成者不明の judge

`judge` は `select: cross_vendor` を使う。候補はルーティングした実行の外から来ており、どの route 行も候補のモデルを示していない。最初のターゲットを取り、実行し、`independence check did not run` と述べる。ハーネス名から作成者を推測しない。1つのハーネスは複数のベンダーを持てる。

### 7. 1モデルだけが上限

`judgment` は `opus-high` で走る。Claude Code が Opus の週次上限を返し、Sonnet はまだ答える。その実行ではすべての Opus ターゲット（`opus-max` を含む）を飛ばす。`standard` はまず `astra-med`（別アカウント）へ歩き、次に `sonnet-high`（同じアカウント、今は適格）へ進む。`anthropic-sub` を上限中にしない。アカウントはまだ動く。

### 8. サブスク限定のフォールバック

`standard` は `astra-med`、`sonnet-high`、`opus-high`、`flash-high` を列挙する。`fallback_forms: [subscription]`。チェーンに API ターゲットを足す。たとえば `form: api` の従量 `gpt-api`。リゾルバーは他の不適格ホップと一緒に飛ばし、次のサブスクリプションターゲットへ進む。アカウントを記録せず、ユーザーにも聞かない。ポリシーが既に除外している。スキップは `form not allowed` と報告する。

### 9. テスト失敗

`implementation` の `flash-high` で同じテストが2回失敗する。設定例の `hard-problem` は過去の失敗を条件に挙げているので、最後の1回を引き受ける。両方の失敗を依頼文に書き、`astra-high` で実行する。それもテストに失敗したら、3回分の失敗を報告して終了する。

`astra-high` が利用上限を返した場合は、`openai-sub` の上限を記録し、新しい経路のホップ数で `standard` をたどる。`astra-med` は上限に達したアカウントなので飛ばし、`sonnet-high` を1ホップ目として実行する。これも最後の1回なので、そこでテストに失敗したら作業を終了する。

### 10. Astra の実装後のレビュー

`hard-problem` が `astra-high` で走った。`review` は `astra-med`、`opus-high`、`flash-max` を列挙する。`astra-med` は Effort が低いだけで作成者のモデルなので飛ばす。`opus-high`（Anthropic）は別ベンダーである。これを実行し、`independence=vendor` と報告する。

### 11. 作成者と同じベンダーしか残らない

Opus が変更を書いた。`openai-sub` と `opencode-go` は上限中。`review` では `astra-med` と `flash-max` が使えず、`opus-high` は作成者のモデルである。`independent` チェーンでは `astra-high` と `flash-max` が使えず、`opus-high` は飛ばす。残る候補は、作成者と同じベンダーの別モデルである `sonnet-high` だけになる。これを実行し、`independence=model` と報告する。`require_different_vendor: true` なら代わりに停止する。

## Effort の調整

`allocation.effort_adjust` で最初に一致する規則を使う。ツールで指定できない場合は `effort=inherited` と記録する。役割のターゲットが通常の段階を既に表し、調整は役割が事前に知れない例外のためのもの。最初に一致した規則が、役割を選ぶ決め手になった条件と同じなら調整しない。たとえば2回の失敗で `hard-problem` に移った作業は、そのターゲットの Effort で実行する。

```
base = effective = target.effort
if delta > 0: effective = max(base, min(base + delta, ceiling))
if delta < 0: effective = min(base, max(base + delta, floor))
effective = highest level in model.efforts <= effective
```

`ceiling: xhigh` の例。

- `astra-med` + 1（セキュリティまたは並行性のレビュー）→ `high`。
- `astra-high` + 1（データ移行のレビュー）→ `xhigh`。
- `astra-low` − 2（機械的）→ `low`（下限）。
- `flash-high` + 1 → `xhigh`。
- `flash-high` + 2 → `xhigh`（上限）、`max` ではない。
- `opus-high` + 1 → `xhigh`。
- `flash-max` + 1 → `max`（正の差分は基準を下げない。上限が `xhigh` でも）。

明示的な `max` ターゲットは `max` のまま。上限は意図的な選択を下げない。負の差分は定型作業のために下げられる。

## 報告契約

すべての派遣は、読者が選択を再現できる情報で終える。

```
route: role=implementation target=flash-high agent=dsh model=deepseek-v4.1-flash effort=high account=opencode-go form=subscription decided_by=decision p=0.91
```

エージェント自身が行う作業では、`target=direct` と自分のモデルを書く。`scripts/route_eval.py` は `target=direct` を使って、直接実行と委任を区別する。プロジェクトの作業規則が求める項目はすべて足す。

```
route: role=bug-fix target=direct model=claude-opus-5-6 decided_by=agent
```

直接実行と委任のどちらでも、役割の決定元を示す。Decision の判定を採用したら `decided_by=decision p=<役割の確信度>`、自分で決めたら `decided_by=agent` を付ける。`shadow` では役割を常に自分で決めるので、`assist.py route` が `assist` を返したときは `decided_by=agent` の後ろに `assist=shadow` を付ける。

```
route: role=implementation target=flash-high agent=dsh model=deepseek-v4.1-flash effort=high account=opencode-go form=subscription decided_by=agent assist=shadow
```

作成者からの独立を求める役割では、作成者と水準を足す。

```
route: role=review target=opus-high agent=claude-code model=claude-opus-5-6 effort=high account=anthropic-sub form=subscription author=gpt-6.3-astra independence=vendor decided_by=agent
```

作成者が複数ならカンマで区切る（`author=gpt-6.3-astra,deepseek-v4.1-flash`）。作成者が不明なら `author=unknown independence=unchecked` と書く。

切り替え時。

```
fallback: flash-high -> astra-med (opencode-go rate; policy=standard; hop 1/2)
```

停止時。

```
stopped: role=final-review target=opus-high (anthropic-sub quota; retry_after=...; policy=independent)
```

報告は、落としたパネル席、継承した Effort、実行できなかった独立の検査も名指しする。それ以外は要らない。
