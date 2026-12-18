# テストの選択

変更に対して流すテストを、クラスやスイートの単位ではなく、テスト 1 件ずつ選ぶ。Decision が「この変更がそのテストに影響する確率」をテストごとに返し、必ず流すテストは固定の規則で残す。定期的な全件の実行はすべてのテストを網羅する。この選択は、統合の前に流す確認を短くするために使う。

送るのは、[decision-check](../decision-check/SKILL.md) への送信が認められた情報だけにする。ファイル名、hunk の見出し、宣言された名前、テストの短い説明が該当する。送る前に秘密情報と不要な背景を取り除く。このスキルと `decision-check` は同じ親ディレクトリに置く。スクリプトは隣のスキルからクライアントを読み込む。

## 依頼を作る

テストの一覧と差分はプロジェクトが用意する。JSON オブジェクトを 1 つ書く。

```json
{
  "diff": {
    "files": [
      {"path": "app/Theme.swift", "headings": ["struct Theme {"], "names": ["Theme", "shade"]}
    ]
  },
  "tests": [
    {"id": "UITests/CartTests/testAddItem", "name": "testAddItem", "group": "CartTests", "file": "UITests/CartTests.swift",
     "description": "カートに商品を足す。 | launch(...); tap(...)"}
  ],
  "mapped": ["CartTests", "SearchTests"],
  "arg_template": "-only-testing:{id}"
}
```

- `diff.files` に変更した全ファイルを `path` 付きで並べる。単体テストのファイルも含める。変えたテストの名前が、変更の内容を表すからである。取れるときは `headings`（hunk の見出し）、`names`（変わった型と関数）、`status`（`added`、`deleted`、`renamed`）を足す。`git diff -U0` の出力に `python3 ~/.agents/skills/test-selection/scripts/select_tests.py --summarize-diff change.patch` を実行すると、このオブジェクトを作れる。`func`、`def`、`class`、`struct` などで宣言を書く言語なら、宣言を読み取れる。非 ASCII や特殊文字を含む名前を git が引用符で囲んで書くパスも読み取る。要約は `lines`（新しいファイルで追加または書き換えた行の範囲。行を消すだけの hunk は含まない）も記録する。`lines` はプロジェクト自身の道具のために残すもので、選択が読むのは `path`、`headings`、`names`、`status` である。
- `tests` に、プロジェクトが流せるすべてのテストを並べる。`id` は重複させない。`name`、`group`（クラスやスイート）、`file`、短い `description`（テストの上のコメントと冒頭の数行）が、Decision の判断材料になる。いずれも書くときは文字列にする。
- `mapped`（省略可）に、プロジェクト自身の対応表がこの変更に対して選ぶグループを書く。全テストを選ぶときは `*` と書く。結果のフォールバックはこれを返す。すべてのグループまたは `*` を選ぶ変更は「広い変更」として扱う。
- `arg_template`（省略可、既定は `{id}`）は、選んだテストをテストランナーの引数に整える。単純な `{id}`、`{name}`、`{group}`、`{file}` を使える（書式指定と変換は使えない）。例は `-only-testing:{id}` や `{file}::{name}`。
- `threshold`、`wide_floor`、`max_wait`、`purpose`（いずれも省略可）は、後述の既定値を上書きする。

## 実行する

`python3 ~/.agents/skills/test-selection/scripts/select_tests.py request.json` を実行するか、依頼を標準入力に渡す。Python 3.9 以降と標準ライブラリだけを使う。

スクリプトは、テストごとに「この変更は、そのテストが確かめている動きに影響しうるか」を Decision に尋ねる。全テストが共通の入力（整えた差分）を使う。1 リクエストの上限は問い 1,000 個と見積もり 40,000 トークンなので、多いときは複数のリクエストに分け、差分は毎回同じものを送る。差分は 1 リクエストの半分に収まるまで、名前、見出し、末尾のファイルの順に削る。各リクエストは共通の送信枠を最大 `max_wait` 秒（既定 30）待つ。

結果は JSON オブジェクト 1 つで返る。

| フィールド | 意味 |
| --- | --- |
| `source` | `decision`、`mapped`（フォールバック）、`all`（`mapped` がないときのフォールバック）、`none`（変更もテストもない） |
| `fallback_reason` | フォールバックのときの decision-check の理由コード、または `missing_client` |
| `selected`、`skipped` | 入力の順のテスト。Decision が答えたときは `p` と `confidence` を持ち、`selected` の要素は `why` を持つ |
| `args`、`command` | 選んだテストごとの `arg_template` の結果と、シェル用に引用符を付けた同じ並び |
| `counts` | `tests`、`selected`、`requests`（送った Decision のリクエスト数） |
| `wide`、`threshold` | 広い変更として扱ったか、使ったしきい値 |

`args` をテストランナーに渡す。終了コード 0 はフォールバックを含めて使える選択、2 は不正な依頼（項目の型の誤りや範囲外の設定など。`{"status":"invalid_request","reason":"..."}`）を表す。

## 選択に残すもの

- **変更したテストのファイル。** `file` が変更したパスと一致するテストは、Decision の答えにかかわらず必ず選ぶ（`why: changed_test_file`）。変更したファイルのテストはすべて流す。補助関数、共通の準備、import の変更は、どのテストにも影響しうるからである。
- **広い変更。** `mapped` が `tests` のすべてのグループ、または `*` を含むとき、プロジェクトの対応表はその変更を全テストへ送っている。スクリプトは各グループの確率が高い順に `wide_floor` 件（既定 2）を残し（`why: wide_floor`）、すべてのグループが動くようにする。残りのテストはしきい値に従う。`*` のときは `group` を持たないテストを 1 つのグループとして数える。グループの一覧のときは、`group` を持たないテストに下限を適用しない。
- **確率。** `p >= threshold`（既定 0.25）のテストを選ぶ（`why: probability`）。`noul` の答えでは `confidence` が `p` と `1 - p` の大きい方になるので、`p` だけで決まる。

## Decision が使えないとき

キーがない、送信枠の待ち、サービスのエラー、入力が大きすぎる場合は、プロジェクト自身の対応表を返す。`mapped` に `group` が含まれるテストと変更したテストのファイルを返し、`mapped` を省略したときは全テストを返す。`mapped` が `[]` なら、変更したテストのファイルだけを返す。複数のリクエストの 1 つが失敗したときは、選択全体をフォールバックにする。どの場合も、流せる一覧が返る。

## しきい値を決める

Decision の確率は低い側に寄り（多くは 0.3 未満）、水準は変更ごとに変わる。しきい値はプロジェクトごとに決める。

1. 全件の実行で見つかった失敗ごとに、失敗したテストとその原因の変更を記録する。
2. その変更の依頼を作り直し、失敗したテストの `p` を読む。
3. 記録した失敗をすべて選べる最も高いしきい値を選び、プロジェクトの対応表の大きさと `selected` を比べる。
4. テストの構成や変更の傾向が変わったら繰り返す。
