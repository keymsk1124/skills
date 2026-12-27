# 証跡・構造化した引き継ぎ・提供の検査

`delivery.py` は、プロダクトデリバリーの記録を点検し、ビューを描画し、複数試行を集計する任意のオフラインツールです。Python 3.9 以上の標準ライブラリだけを使います。ローカルの JSON または JSONL ファイルを読み、結果や描画したビューを標準出力に出します。コマンドの実行、ネットワークの利用、ファイルやサービスの変更、ビューの公開、承認は行いません。記録された内容の整合性を点検し、承認の真偽、証跡の参照先の中身、再利用の根拠が妥当かどうかは人と元のシステムに残ります。

受け渡しがあり、利用者の成果から受入確認、レビュー、公開、公開後の結果までのつながりを確かめる作業では、構造化した記録を使います。記録は変更に合わせた大きさにします。小さな誤字修正は関係する 1 段階の引き継ぎだけを使うか、記録を置かない短い返信と限定されたレビュー免除で済ませられます。多くの小さな修正は通常のプロジェクトの確認だけで済みます。検査とビュー描画は記録のための任意のツールであり、必須の段階・文書・レビュー・承認・権限を増やしません。

JSON 出力の `problems` の各項目には `field`（場所）と読める `message`（理由）が入ります。終了コードは、記録や集計が指定した条件を満たすときは `0`、条件不足（欠落、空欄、失敗、古い版、矛盾、試行なし）のときは `1`、入力不正（引数の誤り、読めないまたは壊れた JSON、型の誤り、未定義の enum 値、`open_major_issues` や受入IDの参照一覧など配列の要素の空欄や型の誤り）のときは `2` です。単一の項目の空欄は条件不足（`1`）、配列要素の空欄や型の誤りは入力不正（`2`）です。

## 構造化した引き継ぎ記録

実際の引き継ぎの連なりごとに、利用側プロジェクトにローカルな UTF-8 JSON 記録を 1 件置きます。既定は `.agents/delivery/<id>.json` で、プロジェクトは別の安全な場所と安全なファイル名を定められます。更新は 1 人の集約担当が行います。並行して進む担当は同じ `id` と着手時の基準版または記録の版を添えた構造化差分を返し、集約担当が 1 件の記録へ統合します。受け渡しのない短い返信は記録を増やしません。小さな引き継ぎは関係する 1 段階だけでよく、全工程を強制しません。既存の issue・PR・会話には記録のパスと生成したビューを示せますが、独立して編集できる第 2 の記録は置きません。事実は 1 回だけ書き、土台にあるコード・ログ・承認・成果物を参照します。秘密情報、認証情報、私的情報を記録・ビュー・試行行に載せません。

### 最上位の形

必須項目:

- `schema_version`: 整数 `1`。
- `id`: 空でない安定した作業 ID。
- `feature` と `goal`: 空でない文字列。
- `handoffs`: 空でない順序付きの引き継ぎイベント一覧。

次の項目は、作業に当てはまるときだけ最上位に置き、同じ内容を入れ子にして重複させません。

- 受入 ID を使うときの `acceptance: [{id, criterion}]`。
- 既存の名前の公開項目 `version`、`requirements_version`、`required_checks`、`checks`、`review`、`readiness.authority`、`release`、`observation`。公開記録の `target` は目的ではなく公開先の環境を表します。

段階ごとの作業に合わせて、`problem`、`scope`、`design`、`implementation`、`result`、`verification`、`recovery`、`measurements`、`risks`、`artifacts` などの名前付き構造化項目を足します。判断と成果物はデータとして持ち、Markdown の塊を正本にしません。範囲、非目標、変えた作業、コマンド・範囲・状態・証拠の事実、未解決のリスク、差し戻し、該当する判断の担当など、出どころをたどれるようにします。

### 引き継ぎの項目

`handoffs[]` の各項目は次を持ちます。

- 必須: 一意なイベント `id`、`plan|design|implement|verify|release|observe` のいずれかの `stage`、空でない `owner`、`done|pending|blocked` のいずれかの `status`、およびこの記録内の実際の事実を指すローカル JSON Pointer 文字列の配列 `inputs` と `outputs`（例: `["/goal","/design"]`）。
- `inputs` は空でもよく、`pending` や `blocked` のイベントは `outputs` が空でもかまいません。`done` のイベントは少なくとも 1 つの出力を持ちます。
- 任意: `decision` の文章、実際に使ったスキル名の空でない配列 `skills`、最上位の受入 ID を参照する `acceptance_ids`、空でない成果物参照の配列 `evidence`、開いた引き継ぎ先を示す `next`（必須の `owner` と `action`、同じ enum の任意の `stage` を持つオブジェクト）。

開いた引き継ぎには `next` を使い、依頼が終わったものは省けます。部分的な流れを認め、見直しや差し戻しでは新しい一意な id のイベントを足します。事実を変えたときは参照が実在の値を指すように保ち、全体の状態を別に重ねて持たず、文章の写しも作りません。ビューは最新イベントの `next` と履歴を順に示します。

JSON Pointer はこの記録の中だけを指し、ファイルや URL を読みません。エスケープしたキーは JSON Pointer の構文（`~` を `~0`、`/` を `~1`）で解決し、対象の欠落、型の誤り、不正なエスケープを検査が報告します。

最小の例:

```json
{"schema_version":1,"id":"T1","feature":"Label","goal":"Fix typo","result":{"change":"Title fixed"},"handoffs":[{"id":"h1","stage":"implement","owner":"Editor","status":"done","inputs":["/goal"],"outputs":["/result"]}]}
```

### Markdown か HTML のビューを生成する

リポジトリのルートで `view` を実行すると、描画したビューを標準出力に出します。記録を読み、引き継ぎの契約を点検し、それ以外のファイルは書きません。誤りは標準エラーに出して非ゼロで終わり、中途半端な出力を残しません。既定は `--format markdown`、`--lang en` です。`--format` は `html` か `markdown`、`--lang` は `ja` か `en` を受け付けます。ビューの点検は引き継ぎの水準に限られ、承認を与えず、確認を実行せず、確認が済んだとも主張しません。値は不活性なテキストとして描画し、HTML や Markdown への注入や外部読み込みを防ぎます。

記録が変わったら、別ファイルへビューを再生成します。JSON の元ファイルへリダイレクトして上書きしたり、ビューを記録として編集したりしません。

```bash
python3 product-delivery/scripts/delivery.py view .agents/delivery/T1.json --format markdown --lang ja > .agents/delivery/T1.md
python3 product-delivery/scripts/delivery.py view .agents/delivery/T1.json --format html --lang en > .agents/delivery/T1.html
```

ビューは変更のたびに再生成するローカルの写しで、自動公開しません。既存の issue・PR・会話は JSON とビューを指せますが、ビューは編集可能な正本ではありません。

## 引き継ぎ記録か公開記録を点検する

次のコマンドはリポジトリルートから実行します。

```bash
python3 product-delivery/scripts/delivery.py check product-delivery/assets/handoff.example.json --stage observed
python3 product-delivery/scripts/delivery.py check product-delivery/assets/handoff.example.ja.json --stage observed
python3 product-delivery/scripts/delivery.py check product-delivery/assets/handoff.minimal.json --stage handoff
python3 product-delivery/scripts/delivery.py check product-delivery/assets/handoff.minimal.ja.json --stage handoff
python3 product-delivery/scripts/delivery.py check product-delivery/assets/release.example.json --stage ready
python3 product-delivery/scripts/delivery.py check product-delivery/assets/release.example.json --stage released
python3 product-delivery/scripts/delivery.py check product-delivery/assets/release.example.json --stage observed
python3 product-delivery/scripts/delivery.py check product-delivery/assets/release.example.ja.json --stage observed
```

`--stage handoff` は、後の公開段階を求めずに、最上位の引き継ぎ契約と各引き継ぎ項目の値、enum、id、受入参照、ローカル JSON Pointer、`next` の行き先を点検します。新しい形式の `ready`、`released`、`observed` では、公開段階の条件の前に `handoffs` も点検します。`schema_version` や `handoffs` がない公開だけの記録は、`ready`、`released`、`observed` の既存の検査のまま通り、`summarize` は別系統の JSONL の集計をそのまま行います。

公開の各段階は、その段階の条件とそれ以前のすべての公開段階の条件を確認します。成功すると `ok: true`、`stage`、`version`、`target` と空の `problems` を返します。`observed` ではさらに `result`、`goal_met`、`decision`、`stop_condition_met` を返します。`goal_met` が `true` になるのは `result` が `met` のときだけです。`not_met` や `abnormal` を正しく記録した観測も `ok: true` で完了しますが、`goal_met: false` になります。観測を終えることは目標を達成したことではありません。

### ready の条件

構造化した記録では、引き継ぎの点検後に次の条件を確かめます。記録に対象の変更と版を記します。

- `feature`、`version`、`requirements_version`、`target` は空でない文字列です。`target` は公開先です。確認結果ごとの実際の検証環境は `checks[].target` に記録します。
- `goal` は利用者の成果を表します。
- `acceptance` は `{id, criterion}` の空でない一覧です。ID は重複しません。
- `required_checks` は `{id, acceptance}` の空でない一覧です。各項目は少なくとも1つの受入IDを参照し、すべての受入IDがいずれかの必須確認に含まれ、確認IDは重複しません。
- `checks` には必須確認ごとにちょうど1つの結果 `{id, version, requirements_version, target, status, evidence}` があります。`status` は `passed`、`failed`、`not_run` のいずれかで、`passed` だけが条件を満たします。`evidence` は空でない参照です。`version` と `requirements_version` は記録と一致します。`target` は CI やステージング環境など、確認を実際に行った場所を記録し、公開先と同じ環境で確認したときだけ記録の `target` と一致します。欠落や不一致は、その差を覆う一致する `reuse` の指定がなければ ready を止めます。必須確認はすべてそろい、必須一覧にない確認結果は認めず、ID の重複は失敗になります。
  - 以前の版、要件版、別の環境（CI やステージングなど）で作った証跡に差が影響しないときは、実際の `version`、`requirements_version`、`target` を残したまま `reuse: {version, requirements_version, target, reason}` を追加します。再利用の項目は、公開先である記録の `target` を含めて現在の記録と一致し、`reason` は空でなく、版・要件・環境の差が証跡に影響しない理由を記します。環境の差が結果に影響しないと確かめた証跡だけが再利用を使います。この関連付けと根拠を記録すれば、影響のない証跡の実行し直しは求めません。影響がないことは人が確認します。
- `review` は現在の `version` と `requirements_version` に対するレビュー判定を記します。現在の `version` と `requirements_version` は `review` と、含まれる場合は `review.human_approval` に直接記録します。`reuse` はこの一致に代わりません。以前のレビュー内容は証跡として利用でき、現在の記録に一致する `reuse: {version, requirements_version, reason}` と空でない `reason` を記して、それが今も当てはまる理由を示せます。
  - 深さが `D`、`L`、`M`、`H` のときは `depth`、`independent: true`、`conclusion: "pass"`、空でない `evidence` の参照、深さと範囲を説明する空でない `reason` が必要です。`changes_requested` と `blocked` は ready を止めます。深さが `H` のときはさらに `review.human_approval` に `approved: true`、空でない `approver`、空でない `evidence` の参照を記します。`pass` と `human_approval` は、次に示す人の承認後に記録します。
  - 深さが `H` のときは、独立レビューの指摘が0件でも、`review-policy` の判定は Pending Human Decision（人間決裁待ち）です。その判断が保留されている間は、公開準備が整っていません。`conclusion: "blocked"` と、人の判断が保留中であることを示す空でない `reason` を記録します。独立レビューで未解決のブロッキング指摘が0件で、現行版について人の承認を得た後に、`conclusion: "pass"` と `review.human_approval` を記録します。`review.human_approval` には `approved: true`、現在の `version` と `requirements_version`、空でない `approver`、空でない `evidence` の参照を入れます。レビューの承認は公開の許可ではありません。公開の許可は別にプロジェクトの権限の手順で得て、`readiness.authority` に記録します。
  - 限定された免除のときは `review.exempt` に `category`（`typo`、`format`、`link` のいずれか）と空でない `reason` を記します。免除は、意味、手順、契約、根拠、検証条件を変えない編集にだけ使います。免除を記すときは `review.exempt` だけを使い、`depth`、`independent`、`conclusion`、`evidence`、`human_approval` は置きません。
- `open_major_issues` は空の一覧として明示します。項目がない場合や空でない場合は ready を止めます。
- `readiness` には `authority` オブジェクト、`target` と一致する `environment`、`environment_ready: true`、`recovery`（元の状態へ戻す手段）、`stop`（変更を停止または無効にする手段）を記します。
  - `authority` は現在の範囲に対する明示的な許可を、記録に一致する `version`、`requirements_version`、`target` と、空でない `approved_by` と `evidence` の参照を持つオブジェクトとして記録します。ツールは記録された項目だけを確認し、実際の権限や真偽は人が判断します。
  - `recovery` と `stop` は空でない文字列です。

### released の条件

`release` に、指定した版と対象への実際の公開を記します。

- `version` と `target` は記録と一致し、`released_at` と `evidence` は空でなく、`smoke` に公開後の確認を記します。
- `smoke` は一致する `version`、`release.target` と一致する `target`、`status: "passed"`、空でない `evidence` の参照を持ちます。スモーク確認は公開した実際の版と対象に対して行います。`failed` や `not_run` は通りません。CI やステージングでの確認や、別の環境で行ったスモーク確認は、公開先での公開後スモーク確認の代わりになりません。

### observed の条件

`observation` に公開後に起きたことを記します。

- `version` と `target` は記録と一致します。
- `metric` は測った成果の名前、`direction` は `at_least` または `at_most`、`target_value` と `measured_value` は有限の数値、任意の `unit` は空でない文字列、`measured_at` と `evidence` は空でない文字列です。
- `result` は `met`、`not_met`、`abnormal` のいずれかで、`stop_condition_met` は真偽値です。
- `met` と `not_met` は数値と双方向で整合させます。`met` は実測値が方向と目標値を満たすときだけ認め、`not_met` は満たさないときだけ認めます。矛盾する場合は終了コード `1` になります。
- `abnormal` は `stop_condition_met: true` と、`decision` が `fix` または `stop` であることを必要とします。`continue` は不足です。実測値が目標を超えていても、異常な結果を `met` として記録せず、公開を継続または拡大しません。`met` と `not_met` では `stop_condition_met` は `false` です。
- `decision` は `continue`、`fix`、`stop` のいずれかで、空でない `decision_reason` と `decision_evidence` を記します。判断は人のものであり、ツールは理由と証跡の参照が記録されていることを確かめます。

### 架空の例

`assets/release.example.json` と `assets/release.example.ja.json` は、受入 ID `AC1`、版 `1.4.0`、要件版 `req-1.4`、公開先 `production web`（`本番Webアプリ`）を持つ保存検索の復元機能についての、公開だけの記録です。キーと enum の値は同じです。`unit-tests` は実際の環境 `CI` を、`browser-flow` は `staging web`（`ステージングWebアプリ`）を記録します。各確認は `reuse` のメタデータと理由で、影響のない証跡を公開先につなぎます。公開後の `smoke` は `production web` に対して行い、公開先と一致します。この機能は既存の保存済み検索設定を読み出すだけで、権限の変更も永続データの書き込みもしないため、レビューは深さ `M` とし、その理由を記録しています。観測では目標の 70% 以上に対して 34% を記録し、`result: "not_met"`、`stop_condition_met: false`、`decision: "fix"` としています。上記の `release.example` の `observed` は終了コード `0` を返し、`goal_met: false` を報告します。未達の結果を測ったことは、目標を達成したことではありません。

`assets/handoff.example.json` と `assets/handoff.example.ja.json` は、同じ保存検索の通しの例を、`AC1`、`req-1.4`、ビルド `1.4.0` について 6 つの構造化した引き継ぎ段階（`plan`、`design`、`implement`、`verify`、`release`、`observe`）にまたがって記録します。設計は永続データの移行と権限の境界変更を含むため、レビュー深度は `H` で、独立レビューと人間の承認を `readiness.authority` の公開の許可と別に記録します。観測は目標の 70% 以上に対して 34%、`result: "not_met"`、証拠付きの判断 `fix` を記録し、7 つ目の `pending` の `implement` 引き継ぎイベントが修正の差し戻しを記録します。上記の `check --stage observed` は終了コード `0` と `goal_met: false` を返します。

`assets/handoff.minimal.json` と `assets/handoff.minimal.ja.json` は、小さなラベル修正の 1 段階だけの引き継ぎを最小限で示します。上記の `check --stage handoff` は終了コード `0` を返し、小さな引き継ぎは関係する段階と事実だけで足りることを示します。

## 複数試行を集計する

試行 JSONL は試行の指標だけを扱う別系統の流れです。構造化した引き継ぎ記録でも引き継ぎの連なりでも正本でもなく、構造化した JSON 記録と混ぜません。

次のコマンドはリポジトリルートから実行します。

```bash
python3 product-delivery/scripts/delivery.py summarize product-delivery/assets/runs.example.jsonl
python3 product-delivery/scripts/delivery.py summarize product-delivery/assets/runs.example.ja.jsonl
```

1行が1試行です。親と子の担当エージェントの消費を合算し、失敗した試行とやり直しも含めて、最終的な受入合否を記します。以下の必須項目は、この任意の検査を使うときに限って必要です。必須項目は次のとおりです。

- `trial_id`（ファイル内で一意）、`task`、`condition`、`evaluation_set`、`model`、`procedure_version`。いずれも空でない文字列です。
- `passed`（最終受入の合否、true または false）。
- `tokens`（合計の非負整数）と `elapsed_seconds`（合計の非負の有限数値）。
- 任意の `cost`: 非負の有限の `amount` と空でない `currency` を持つ `{amount, currency}`。費用を記録しないときは `cost` を省くか `null` にします。

試行は `task`、`evaluation_set`、`condition`、`model`、`procedure_version` でグループ化します。比較できない群を混ぜないため、合計は群をまたいで足しません。`trial_id` の重複は終了コード `2` で拒否し、同じ群の中で通貨が混ざる場合も終了コード `2` で拒否します。空のファイルは終了コード `1`、必須項目の欠落、空欄、壊れた行は終了コード `2` です。

各グループは次の値を返します。

- `trials`、`passed`、`failed`、`pass_rate`、`trial_results`。再現性と品質が分かります。
- `spread` は `tokens` と `elapsed_seconds` の最小値と最大値、`totals` はトークン、経過時間、費用の合計です。
- `cost_per_passed` はトークン、経過時間、費用の合格あたりの値です。失敗した試行とやり直しも含む全試行の合計を、合格した試行数で割ります。合格が0件のときは値が `null` で、`reason` は `no_passed_trials` です。費用が一部または全部の試行で欠けているときは、費用合計と合格あたり費用は `null` になり、`missing_cost_trials` に費用のない試行を並べます。欠測を0として扱いません。
- グループの試行が5件未満のときは `small_sample: true` と `caveat` を返します。少数例は傾向の手がかりであり、断定には使いません。予算の理由だけで必須の受入確認を下げません。

架空の `assets/runs.example.jsonl` と `assets/runs.example.ja.jsonl` には、3試行ずつの比較する2群が入っています。baseline は3件中2件が合格し、失敗した試行を費用合計に含めます。candidate は3件中3件が合格です。どちらの群も少数例の注意書きを返します。

## 手順

1. 受け渡しがあるかを決めます。ある場合は、プロジェクトの既定か指定の安全な場所に JSON 記録を 1 件置き、必要な段階だけを記録します。受け渡しのない短い返信には記録が要りません。更新は 1 人の集約担当が行い、並行して進む担当は同じ `id` と基準版を添えた構造化差分を返して集約担当が 1 件に統合します。人が読む必要があれば Markdown か HTML のビューを別ファイルへ再生成します。
2. 利用者の成果、受入 ID、必須確認を一度決め、ID を変えずに保ち、引き継ぎから参照できるよう最上位に記録します。
3. CI やステージングなど実際の環境で必須確認を実行し、実際の版、要件版、対象、結果、証跡の参照を記録します。別の版や環境の証跡が今も当てはまるときは、一致する `reuse` の範囲と、差が結果に影響しない理由を記録します。
4. 独立レビューの結論、深さ、理由、必要な人の承認、または限定免除の理由を記録します。
5. 現在の版、要件版、対象に対する記録済みの公開権限、対象環境の準備、復旧手段、停止手段を確認し、未解決の重大問題を空に保ちます。
6. `check FILE --stage handoff` で引き継ぎの契約を点検します。新しい形式の公開記録では、公開前に `ready` を点検し、同じ対象へのデプロイと成功したスモーク確認を記録して `released` を点検します。
7. 公開後に成果を測り、目標と証跡に照らして判断を選び、`observed` を点検します。差し戻しや見直しでは新しい id の引き継ぎイベントを足し、失敗や変更した事実を参照します。
8. 複数試行では課題と評価セットを固定し、失敗とやり直しも含めて全試行を別系統の JSONL に記録し、`summarize` で群ごとの費用と再現性を比べます。

## 限界

検査とビュー描画は記録の整合性と不足を返すだけです。証跡の参照先が存在して真実かどうか、承認が実際に行われたかどうか、再利用の根拠が妥当かどうか、成果がよいかどうか、公開が安全かどうかは確認しません。外部の操作は行わず、必要なレビュー、承認、プロジェクトのテストの代わりにもなりません。`--stage handoff` と `view` の点検は引き継ぎの水準に限られ、描画は確認が実行されたことや承認があることを示しません。JSON の未知の追加項目は無視するため、元の記録の文書化と管理はチームに残ります。`observed` では数値の目標比較を確認しますが、定性的な成果は記録された指標と理由を人が読み取ります。
