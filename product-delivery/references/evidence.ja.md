# 証跡と提供の検査

`delivery.py` は、提供記録と複数試行の集計を点検する任意のオフラインツールです。Python 3.9 以上の標準ライブラリだけを使います。ローカルの JSON または JSONL ファイルを読み、結果を JSON で標準出力に出します。コマンドの実行、ネットワークの利用、ファイルやサービスの変更、承認は行いません。記録された内容の整合性を点検し、承認の真偽、証跡の参照先の中身、再利用の根拠が妥当かどうかは人と元のシステムに残ります。

利用者の成果から受入確認、レビュー、公開、公開後の結果までのつながりを確かめたいときに使います。記録は変更に合わせた大きさにします。小さな誤字修正は最小限の記録と限定されたレビュー免除を使い、多くの小さな修正は通常のプロジェクトの確認だけで済みます。以下の必須項目は、この任意の検査を使うときに限って必要であり、すべての変更に必須ではありません。

JSON 出力の `problems` の各項目には `field`（場所）と読める `message`（理由）が入ります。終了コードは、記録や集計が指定した条件を満たすときは `0`、条件不足（欠落、空欄、失敗、古い版、矛盾、試行なし）のときは `1`、入力不正（引数の誤り、読めないまたは壊れた JSON、型の誤り、未定義の enum 値、`open_major_issues` や受入IDの参照一覧など配列の要素の空欄や型の誤り）のときは `2` です。単一の項目の空欄は条件不足（`1`）、配列要素の空欄や型の誤りは入力不正（`2`）です。

## 提供記録を点検する

次のコマンドはリポジトリルートから実行します。

```bash
python3 product-delivery/scripts/delivery.py check product-delivery/assets/release.example.json --stage ready
python3 product-delivery/scripts/delivery.py check product-delivery/assets/release.example.json --stage released
python3 product-delivery/scripts/delivery.py check product-delivery/assets/release.example.json --stage observed
python3 product-delivery/scripts/delivery.py check product-delivery/assets/release.example.ja.json --stage observed
```

各段階は、その段階の条件とそれ以前のすべての段階の条件を確認します。成功すると `ok: true`、`stage`、`version`、`target` と空の `problems` を返します。`observed` ではさらに `result`、`goal_met`、`decision`、`stop_condition_met` を返します。`goal_met` が `true` になるのは `result` が `met` のときだけです。`not_met` や `abnormal` を正しく記録した観測も `ok: true` で完了しますが、`goal_met: false` になります。観測を終えることは目標を達成したことではありません。

### ready の条件

記録に対象の変更と版を記します。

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

`assets/release.example.json` と `assets/release.example.ja.json` は、受入ID `AC1`、版 `1.4.0`、要件版 `req-1.4`、公開先 `production web`（`本番Webアプリ`）を持つ保存検索の復元機能についての架空の例です。キーと enum の値は同じです。`unit-tests` は実際の環境 `CI` を、`browser-flow` は `staging web`（`ステージングWebアプリ`）を記録します。各確認は `reuse` のメタデータと理由で、影響のない証跡を公開先につなぎます。公開後の `smoke` は `production web` に対して行い、公開先と一致します。この機能は既存の保存済み検索設定を読み出すだけで、権限の変更も永続データの書き込みもしないため、レビューは深さ `M` とし、その理由を記録しています。権限や永続データを変更する機能は、深さ `H` と人の承認を使います。観測では目標の70%以上に対して34%を記録し、`result: "not_met"`、`stop_condition_met: false`、`decision: "fix"` としています。

上記の4つの `check` コマンドはリポジトリルートから実行でき、終了コード `0` を返します。`observed` の出力は `goal_met: false` です。未達の結果を測ったことは、目標を達成したことではありません。

## 複数試行を集計する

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

1. 利用者の成果、受入ID、必須確認を一度決め、ID を変えずに保ちます。
2. CI やステージングなど実際の環境で必須確認を実行し、実際の版、要件版、対象、結果、証跡の参照を記録します。別の版や環境の証跡が今も当てはまるときは、一致する `reuse` の範囲と、差が結果に影響しない理由を記録します。
3. 独立レビューの結論、深さ、理由、必要な人の承認、または限定免除の理由を記録します。
4. 現在の版、要件版、対象に対する記録済みの公開権限、対象環境の準備、復旧手段、停止手段を確認し、未解決の重大問題を空に保ちます。
5. 公開前に `ready` を点検し、同じ対象へのデプロイと成功したスモーク確認を記録して `released` を点検します。
6. 公開後に成果を測り、目標と証跡に照らして判断を選び、`observed` を点検します。
7. 複数試行では課題と評価セットを固定し、失敗とやり直しも含めて全試行を記録し、`summarize` で群ごとの費用と再現性を比べます。

## 限界

ツールは記録の整合性と不足を返すだけです。証跡の参照先が存在して真実かどうか、承認が実際に行われたかどうか、再利用の根拠が妥当かどうか、成果がよいかどうか、公開が安全かどうかは確認しません。外部の操作は行わず、必要なレビュー、承認、プロジェクトのテストの代わりにもなりません。JSON の未知の追加項目は無視するため、元の記録の文書化と管理はチームに残ります。`observed` では数値の目標比較を確認しますが、定性的な成果は記録された指標と理由を人が読み取ります。
