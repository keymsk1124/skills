# モデルルーティング

ルーティング表からタスクごとにエージェント、モデル、Effort、アカウントを選ぶ。プロジェクトの作業規則（`AGENTS.md` など）と実行環境の委任規則に従う。確認済みのモデルとアカウントだけを使う。設定、状態、依頼文には秘密情報を含めない。

## 1. ルーティング表を読む

`~/.agents/model-routing.yml` を読む（`MODEL_ROUTING_CONFIG` で上書き）。ファイルがない場合や検証に失敗した場合は **セットアップ** を実行する。選択前に `references/policy.md` を読み、実行方法とエラーの判別には `references/dispatch.md` を使う。

## 2. 経路を選ぶ

独立した成果物を作業の種類ごとに分ける。利用者が役割・ターゲット・モデルを指定した場合は、Decision の提案よりその指定を優先する。指定のない項目は以下の手順で選ぶ。

成果物ごとに `assist.mode`（`off`、`shadow`、`on`。意味と `assist.enabled` との関係は `references/config.md`）を確認する。`shadow` か `on` なら、役割を選ぶ前に作業の短い説明を `python3 ~/.agents/skills/model-routing/scripts/assist.py route` の標準入力に渡す。[decision-check](../decision-check/SKILL.ja.md) の送信先に渡してよい文章だけを使い、秘密情報と無関係な情報を取り除く。

1つの作業を自分の言葉で1〜3文にまとめる。変更内容やレビューの対象、変更するファイル数の見込み、設計上の判断が残っているかを書く。レビューなら最終確認かどうかも明記する。たとえば「統合前にパーサーの差分をレビューし、空の入力を正しく扱えるか確認する。2ファイルを読み取り専用で確認する。入力形式は決まっている。」

- `decided_by=decision`（`on`）なら `role` を使い、ポリシーの範囲で `effort_delta` を1回適用する。`delegate` は委任条件に1つでも当てはまるかを示す。`null` の項目は自分で判定する。委任は利用者の指示とプロジェクトの作業規則に従う。
- `off` の場合、送信に適さない入力、ツールが使えない場合、`decided_by=agent` の場合は、主な作業に `when` が一致する最初の `roles` 要素を使う。一致するものがなければ `defaults.role` を使う。Effort と委任は自分で判定する。
- `shadow` では、`route` は `decided_by=agent`、`assist=shadow`、通常は `record` の ID を返す。Decision の答えは非公開の記録にだけ残る。`decided_by=agent` と同じく役割を自分で決め、`route:` 行を書くときに、決めた役割を `python3 ~/.agents/skills/model-routing/scripts/assist.py record <record> <role>` に渡す。`route` が `record` を返さなかったときはこの手順を省く。`record` が失敗しても作業は止めない。
- `route:` 行に `decided_by=decision p=<p>` または `decided_by=agent` を付けて役割の決定元を示し、`route` が `assist` を返したときは `assist=shadow` も付ける。確信度の扱い、`shadow` の記録、評価は `references/config.md` を参照する。

`~/.agents/model-routing.state.json` を読む（`MODEL_ROUTING_STATE` で上書き）。作成者からの独立を求める役割では、レビューや判定の対象を作ったモデルを特定する。ポリシーの独立・選択の規則と事前確認を `use` に適用し、選んだターゲットごとに Effort を調整する。実行直前に利用可否を再確認する。

## 3. 委任して検証する

実行ごとにポリシーの `route:` 行で経路を示す。目的、範囲、制約、検証方法、期待する成果物を依頼文にまとめる。`read_only: true` なら読み取り専用のツールだけを渡す。結果を依頼内容と照合する。

エラーはまずアカウントの `signals`、次に `references/dispatch.md` の判定表を使って手元で分類する。どちらにも一致せず `assist.mode` が `on` のときだけ、秘密情報などを除いたエラー文を `python3 ~/.agents/skills/model-routing/scripts/assist.py failure <account>` の標準入力に渡す。確信度を満たす `failure` が `quota`、`rate`、`auth` なら採用する。`other` の場合と自分で判定する場合は実行方法のリファレンスを使う。次の試行前に、ポリシーに従って再試行、状態更新、フォールバックを判断する。切り替えるたびに経路と理由を示す。

## 4. 結果を報告する

試行が1回なら経路の行に結果を添える。複数回なら役割、ターゲット、エージェント、モデル、Effort、アカウント、形態、結果を表にまとめる。状態の変化、見送った候補、外したパネル席、継承した Effort、独立の水準、実施できなかった独立の検査も記す。

## セットアップ

設定が無いとき、割当の変更を頼まれたとき、エージェントやアカウントを追加した後に実行する。

1. **検出。** インストール済みエージェントを一覧し（`command -v codex claude pi dsh agy`）、モデル設定を読む: `~/.codex/config.toml`、`~/.claude/settings.json`、`~/.pi/agent/settings.json`、`~/.dsh/profiles/*/cordis.yml` と `cordis.patch.yml`。
2. **アカウントを確認。** プロバイダーごとに形態（`subscription`、`api`、`local`）、プラン名、使えるエージェントを聞く。プランや課金形態を推測しない。`defaults.fallback_forms` を設定し、従量のフォールバックを許す場合だけ `api` を含める。
3. **割当を確認。** 役割ごとにターゲットまたはそのリスト、ポリシーごとにフォールバックチェーンを提案する。フォールバックせず止めるべき役割を聞く。
4. **書く。** 上のパスに設定を作る。形は `assets/model-routing.example.yml` に合わせる。秘密情報を入れない。既に設定があるなら読み、ユーザーが頼んだところだけ変える。例から再生成しない。
5. **検証。** `ruby ~/.agents/skills/model-routing/scripts/validate.rb`（必要に応じて引数に設定パスを指定）を実行する。すべてのエラーを直す。警告は選択であり失敗ではない。Ruby が無ければ `references/config.md` と手で突き合わせる。
6. **表を見せる。** 役割ごとにアカウント、形態、ターゲット、エージェント、モデル、Effort、ポリシーを表示する。ポリシーごとのフォールバックを1行で述べる。

最小の設定は、1アカウント、1モデル、1エージェント、1ターゲット、1ポリシー、1役割で足りる。残りは必要になったときに足す。
