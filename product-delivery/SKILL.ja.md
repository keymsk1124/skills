# product-delivery

エージェント向けの正本は [SKILL.md](SKILL.md) です。

# プロダクトデリバリー

まず依頼の終点と現在地を確かめ、依頼に必要なものだけ読んで終える。受け渡しがある作業では、1 件のローカルな UTF-8 JSON 記録（利用側プロジェクトの既定は `.agents/delivery/<id>.json`）を正本とし、必要な段階だけを記録する。更新は 1 人の集約担当が行い、並行して進む担当は同じ `id` と基準版を添えた構造化差分を返す。判断・証跡・担当が変わったときだけ記録を更新し、人が読むときは同じデータから Markdown か HTML のビューを再生成する。生成したビューを編集可能な第 2 の正本にしない。受け渡しのない短い返信はそのまま記録し、余分な記録・段階・様式・新しい資料を求めない。

詳細と戻る条件は [段階の手順](references/stages.ja.md)、通しの例と短い例は [実例](references/examples.ja.md) にある。

| 依頼 | 終える場所 |
| --- | --- |
| 企画だけ | 調べた事実と仮説、次の判断、課題と目的、作らない案を含む選択肢、MVP、非目標、受入例。頼まれなければ設計や実装へ進まない |
| 設計 | 判断、制約、リスク、検証計画を次へ渡す |
| 実装・PR・軽微な修正 | 受入を確認し、必須のテストとレビューを終える。実装を頼まれた範囲で必要な設計と検証も進める |
| 公開・公開後 | 明示の許可の範囲で環境、段階公開、停止・復旧、周知、監視を決め、公開後は結果・判断・学びまで記録する。高リスクは未確定の最初の段階から |

## 構造化した引き継ぎ記録

```json
{"schema_version":1,"id":"T1","feature":"Label","goal":"Fix typo","result":{"change":"Title fixed"},"handoffs":[{"id":"h1","stage":"implement","owner":"Editor","status":"done","inputs":["/goal"],"outputs":["/result"]}]}
```

- 記録は `schema_version: 1`、安定した `id`、空でない `feature` と `goal`、空でない順序付きの `handoffs` 一覧を持つ。作業に当てはまるときだけ、`acceptance: [{id, criterion}]` と `version`、`requirements_version`、`required_checks`、`checks`、`review`、`readiness.authority`、`release`、`observation` などの公開項目を最上位に置く。`result`、範囲、設計、検証、リスク、復旧、計測、成果物などは名前付きの構造化項目として足す。事実は 1 回だけ書き、コード・ログ・承認・成果物を参照する。秘密情報を記録やビューに載せない。公開記録の `target` は目的ではなく公開先の環境を表す。
- 各受け渡しイベントは、一意な `id`、`stage`（`plan`、`design`、`implement`、`verify`、`release`、`observe` のいずれか）、`owner`、`status`（`done`、`pending`、`blocked` のいずれか）、および同じ記録内の実際の事実を指すローカル JSON Pointer の配列 `inputs` と `outputs` を持つ。`done` のイベントは少なくとも 1 つの出力を持ち、`pending` や `blocked` は空でもよい。任意項目は `decision`、実際に使った `skills`、`acceptance_ids`、`evidence` の参照、開いた引き継ぎの `next`（`owner`、`action`、任意の `stage`）。
- 小さな引き継ぎは 1 段階だけでよく、全工程を強制しない。見直しや差し戻しでは新しい id のイベントを足し、事実を変えたときは参照が実在の値を指すように保つ。全体の状態を別に重ねて持たず、編集可能な文章の写しも作らない。生成したビューは最新イベントの `next` と履歴を順に示す。

同じ受入 ID を設計・テスト・PR・公開確認・結果まで使い続ける。未計測の値は結果ではなく仮説として書く。委任を含め、どの規模の引き継ぎもこの記録を使う。小さな例は `assets/handoff.minimal.json`、保存検索の通しの全体例は `assets/handoff.example.json` にある。

## 証跡の再利用と取り直し

証跡は、要件の版・受入 ID・対象ビルド・環境・確認した振る舞いが同じ間は使える。まだ有効な証跡は再利用し、要件や受入条件、確認対象のコードや環境の変更、失敗した結果で無効になった分だけを取り直す。対象版が上がっただけで影響しない確認までやり直さず、影響する確認と必要な公開前確認だけをやり直し、再利用の理由を記録する。JSON の規則は [証跡の記録と検査](references/evidence.ja.md)。

## 連携するスキル・優先順位・許可

利用者の明示の指示、プロジェクトのルール（`AGENTS.md` 等）、このスキルの順に従い、ぶつかった内容を記録する。必要な箇所だけ読む。

- [agent-workspace](../agent-workspace/SKILL.ja.md): 作業場所・構造化した指示書と引き継ぎ・片付け。単体でも使える。必須テストと対応表による検証の下限は [test-scope.ja.md](../agent-workspace/references/test-scope.ja.md) に従う。想定外の発見は [brief-common.ja.md](../agent-workspace/references/brief-common.ja.md#見つけた問題の扱い) に従う。
- [review-policy](../review-policy/SKILL.ja.md): 独立レビューの要否・深度・承認・回数上限と、限定された対象外の正本。文書レビューには [fresh-doc-audit](../fresh-doc-audit/SKILL.ja.md) を使える。深度 H の人間の承認は公開の許可と別に扱う。
- [model-routing](../model-routing/SKILL.ja.md): 委任先だけを決める。
- [fddd](../fddd/SKILL.ja.md)、[ui-guidelines](../ui-guidelines/SKILL.ja.md): ドメイン・形式検証やプロダクト UI の作業に該当するとき。

利用者かプロジェクトのルールが明示的に許可した範囲で、許可された公開や共有環境の変更などを行う。企画・レビュー・検査の合格で権限は増えない。同じ範囲で既に得た確認を繰り返さない。`assets/AGENTS.example.ja.md` はプロジェクトの `AGENTS.md` に取り入れるための見本で、自動適用されない。

## 任意のオフライン検査

任意のオフライン検査・ビュー描画・実行の要約、仕様・段階ごとの規則・例・コマンドは [証跡の記録と検査](references/evidence.ja.md) と README にある。`check FILE --stage handoff` は引き継ぎを点検し、新しい形式の `ready`・`released`・`observed` では引き継ぎも点検する。`schema_version` や `handoffs` を持たない公開だけの JSON は従来の検査のまま通り、`summarize` は別系統の試行 JSONL だけを扱う。`view FILE --format html|markdown --lang ja|en` はビューを標準出力に出すので、別ファイルへリダイレクトする。どのツールもローカルの記録を読むだけで、テスト・レビュー・承認・人間の公開判断の代わりにならず、権限を与えず、公開もしない。
