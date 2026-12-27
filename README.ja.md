[English](README.md)

# skills

複数のリポジトリで使うエージェント用スキルを置く。各スキルは最上位のディレクトリ（`<name>/SKILL.md`）で、補助ファイルを `references/`・`assets/`・`scripts/` に持つ。各スキルのディレクトリはライセンス（`LICENSE.txt`）を含み、ディレクトリ単位で写してもライセンスの文面が一緒に渡る。

このリポジトリの文書とテンプレートは英語を正本（base）とし、エージェントは英語版のみを読む。`tests/` とドットディレクトリ外のすべての Markdown ファイル、および `*/assets/` 配下のすべてのファイルには日本語の `<stem>.ja<ext>` 兄弟ファイル（`SKILL.ja.md` はハーネスがスキルとして読み込まないよう YAML frontmatter を持たない）を置き、同じコミットで更新する。

## スキル

| スキル | 役割 |
| --- | --- |
| `product-delivery` | 利用者の課題、測れる目的、受入例を、企画・設計・実装・リリース・公開後の確認までつなぐ。状況に合う段階から入り、依頼が終わる場所で終える |
| `agent-workspace` | 委任の指示書、見つけた問題の扱い、テスト範囲の下限と対応表、複数セッションの調整、片付けの作業ルールを定める |
| `fddd` | 関数型 DDD × 形式検証ワークフローの入口。どの工程から始めるかを決める |
| `fddd-discover` | イベントストーミング・Bounded Context・ユビキタス言語・Claim を整理し、`docs/domain/<ctx>/` を作る |
| `fddd-type-model` | 実装前に ADT・newtype・状態遷移の型シグネチャ・境界スキーマを設計する |
| `fddd-formal-verify` | formal-check の Claim を Quint などでモデル化し、モデル検査・ミューテーション検証・反例分析を行う |
| `fddd-implement-verify` | 純粋コアと薄い I/O シェルを実装し、PBT・EBT・適合性テストで実証する |
| `fddd-review` | fDDD 成果物を読み取り専用の独立コンテキストで監査する |
| `fresh-doc-audit` | 恒久文書・指示書を、会話履歴を持たない独立コンテキストで初見の読者として監査する |
| `decision-check` | Gemini Decision 2 に共通の入力と問いを送り、送信枠の管理と判定の記録を行う |
| `test-selection` | 変更が影響しうるテストを、テストごとに Decision へ問いて選ぶ。選び漏らしを防ぐ規則と、プロジェクトの対応表へのフォールバックを持つ |
| `model-routing` | タスクをエージェント・モデル・Effort・アカウントへ割り当て、サブスク上限時のフォールバックを決める |
| `review-policy` | 統合前の独立レビューの要否・深度・回数上限・依頼ブリーフと、指摘の評価を決める |
| `ui-guidelines` | 汎用テンプレート風に寄らないプロダクト UI の設計・実装・レビューのルールとチェックリスト（レイアウト・文言・状態・動き・見た目・アクセシビリティ） |

## スキルの関係

[product-delivery](product-delivery/SKILL.ja.md) は、利用者の課題、受入 ID、証跡を、企画から設計、実装、確認、公開、成果確認まで引き継ぐ。依頼に必要な段階から入り、受け渡しには 1 件の構造化 JSON 記録（既定 `.agents/delivery/<id>.json`）を使い、判断ごとの担当と必要な段階だけを記録する。人が読むときは同じ記録から Markdown か HTML のビューを再生成し、依頼の終点で止める。受け渡しのない短い返信は記録を作らない。

```mermaid
flowchart LR
    A[企画] --> B[設計]
    B --> C[実装]
    C --> D[確認]
    D --> E[公開]
    E --> F[成果確認]
    B -. 要件変更 .-> A
    D -. 確認失敗 .-> B
    F -. 異常時は停止し復旧 .-> E
    F -. 不具合 .-> C
    F -. 成果不足 .-> A
```

要件が変われば企画か設計へ戻る。確認に失敗したら、原因を変えられる段階へ戻る。公開後に異常があれば公開を止めて復旧を先に行い、不具合は実装へ、成果不足は企画へ戻る。[実例](product-delivery/references/examples.ja.md) は 1 つの受入 ID を段階ごとにつなぐ例を、[比較試験](evals/product-delivery/cases.ja.md) は振る舞いと費用を比べる再現可能な入力と判定の要点を示す。

[agent-workspace](agent-workspace/SKILL.ja.md) は、委任の指示書、構造化した引き継ぎ記録、想定外の発見の扱い、検証の下限となる必須テストとプロジェクトのテスト対応表、並行セッション、片付けの作業ルールを定める。`.agents/workspace.yml`、プルリクエスト、夜間 CI、シミュレータ、`product-delivery` がなくても単体で使え、並行して進む担当は同じ記録の `id` と基準版を添えた構造化差分を返して集約担当が統合する。`test-selection` は遅いテスト群を絞る任意の追加で、下限を狭めない。

[review-policy](review-policy/SKILL.ja.md) は、独立レビューの要否、深度、承認、回数上限、限定された対象外の正本である。文書レビューには必要に応じて `fresh-doc-audit` を使える。`model-routing` は委任先だけを決め、委任するかや何を委任するかは決めない。ドメインモデリングと形式検証には `fddd`、プロダクト UI には `ui-guidelines` を必要に応じて使う。

スキル同士は兄弟ディレクトリの相対パス（例: `../fddd-type-model/references/...` や `../review-policy/SKILL.ja.md`）で参照する。スキルを別の場所へ置くときは、全スキルを同じディレクトリに並べる。

## 導入せずに試す

リポジトリのルートで、任意のオフライン検査、ビュー描画、実行の要約を直接動かせる。

```bash
python3 product-delivery/scripts/delivery.py check product-delivery/assets/release.example.json --stage ready
python3 product-delivery/scripts/delivery.py check product-delivery/assets/handoff.minimal.json --stage handoff
python3 product-delivery/scripts/delivery.py check product-delivery/assets/handoff.example.json --stage observed
python3 product-delivery/scripts/delivery.py view product-delivery/assets/handoff.example.json --format markdown --lang ja > /tmp/handoff.example.ja.md
python3 product-delivery/scripts/delivery.py view product-delivery/assets/handoff.example.json --format html --lang en > /tmp/handoff.example.html
python3 product-delivery/scripts/delivery.py summarize product-delivery/assets/runs.example.jsonl
```

ローカルの記録だけを読み、公開・配備・承認・テスト実行はしない。引き継ぎのローカル JSON 記録が正本で、Markdown と HTML のビューは別のパスへ再生成する写しであり、正本として編集しない。軽い 1 段階の引き継ぎには `handoff.minimal.json`（日本語版 `.ja.json`）、保存検索の 6 段階と未完了の修正差し戻しイベントを通した全体には `handoff.example.json` を使う。`release.example.json` は `schema_version` や `handoffs` を持たない公開だけの記録で、既存の公開検査のまま通る。試行 JSONL は別系統の指標の流れである。仕様・段階ごとの規則・その他の具体的なコマンド例は `product-delivery/references/evidence.md` にある。`product-delivery/assets/AGENTS.example.ja.md`（英語版は `AGENTS.example.md`）はプロジェクトの `AGENTS.md` に取り入れるための見本で、自動適用されない。

## インストール

```bash
git clone https://github.com/keymsk1124/skills.git
cd skills
./install.sh
```

最上位の各スキルを、次のリンクとしてユーザー単位のスキル置き場に張る。

- `~/.agents/skills/<name>` → このリポジトリの `<name>`（Codex・Pi などが読む）
- `~/.claude/skills/<name>` → `../../.agents/skills/<name>`（Claude Code が読む）

同名の既存項目は `~/.agents/skills/` と `~/.claude/skills/` の両方でそのまま残す。既に導入した `agent-workspace` も上書きせず、衝突を報告して終了コード 1 を返し、他のスキルのリンクは作成する。`./install.sh --uninstall` は、このリポジトリを指すリンクだけを外す。

## 一時 HOME での任意の試用と解除

実際のホームディレクトリを変えずに、導入からインストール済みリンク経由の確認、リンクの解除までを行う。

```bash
tmp="$(mktemp -d)"
HOME="$tmp" ./install.sh
HOME="$tmp" python3 "$tmp/.agents/skills/product-delivery/scripts/delivery.py" check "$tmp/.agents/skills/product-delivery/assets/release.example.json" --stage ready
HOME="$tmp" python3 "$tmp/.agents/skills/product-delivery/scripts/delivery.py" check "$tmp/.agents/skills/product-delivery/assets/handoff.minimal.json" --stage handoff
HOME="$tmp" python3 "$tmp/.agents/skills/product-delivery/scripts/delivery.py" view "$tmp/.agents/skills/product-delivery/assets/handoff.minimal.json" --format markdown --lang ja > "$tmp/handoff.minimal.ja.md"
HOME="$tmp" python3 "$tmp/.agents/skills/product-delivery/scripts/delivery.py" summarize "$tmp/.agents/skills/product-delivery/assets/runs.example.jsonl"
HOME="$tmp" ./install.sh --uninstall
test ! -e "$tmp/.agents/skills/product-delivery"
rm -rf "$tmp"
```

同名スキルの保護も確かめるときは、導入前に `$tmp/.agents/skills/` と `$tmp/.claude/skills/` の両方へ `agent-workspace` のディレクトリを用意する。導入は両方をそのまま残し、衝突を報告して終了コード 1 を返し、解除はこのリポジトリのリンクだけを外す。

## プロジェクトの CI から検査スクリプトを使う

`fddd-discover/scripts/check_claims.sh` や `fddd-review/scripts/check_drift.sh` などは、プロジェクトのリポジトリのルートを作業ディレクトリにして実行する。プロジェクト側はスキルの置き場所を環境変数 `FDDD_SKILLS_DIR` で受け取り（未設定時の探し方はプロジェクトの作業ルールで決める）、`"$FDDD_SKILLS_DIR/fddd-review/scripts/check_drift.sh" specs/<ctx>/coverage.yml` のように呼ぶ。CI では、このリポジトリを checkout したディレクトリを `FDDD_SKILLS_DIR` に渡す。

## テスト

```bash
python3 -m unittest discover -s tests
```

テスト一式は、各スキルの構成とスクリプトを一時ディレクトリの固定データで検査する。`tests/test_layout.py` は、各スキルの `name` がディレクトリ名と同じか、英小文字・数字と、語の間に 1 つずつ置くハイフンだけの 1〜64 文字で、どこにも `anthropic` と `claude` を含まないか、`LICENSE.txt` がルートの `LICENSE` と同じ文面か、frontmatter に `license: MIT` があるか、`tests/` とドットディレクトリ外のすべての Markdown ファイルおよび `*/assets/` 配下のすべてのファイルに `<stem>.ja<ext>` 兄弟ファイル（およびその逆）が揃っているか、`SKILL.ja.md` が `---` で始まっていないかを検査する。変更したら通す。

## ライセンス

MIT（[LICENSE](LICENSE)）。各スキルのディレクトリに同じ文面の `LICENSE.txt` を置き、`SKILL.md` の frontmatter に `license: MIT` を書く。
