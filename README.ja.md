[English](README.md)

# skills

複数のリポジトリで使うエージェント用スキルを置く。各スキルは最上位のディレクトリ（`<name>/SKILL.md`）で、補助ファイルを `references/`・`assets/`・`scripts/` に持つ。各スキルのディレクトリはライセンス（`LICENSE.txt`）を含み、ディレクトリ単位で写してもライセンスの文面が一緒に渡る。

このリポジトリの文書とテンプレートは英語を正本（base）とし、エージェントは英語版のみを読む。`tests/` とドットディレクトリ外のすべての Markdown ファイル、および `*/assets/` 配下のすべてのファイルには日本語の `<stem>.ja<ext>` 兄弟ファイル（`SKILL.ja.md` はハーネスがスキルとして読み込まないよう YAML frontmatter を持たない）を置き、同じコミットで更新する。

## スキル

| スキル | 役割 |
| --- | --- |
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

fDDD のスキル同士は、兄弟ディレクトリの相対パス（例: `../fddd-type-model/references/…`）で互いの文書とスクリプトを参照する。スキルを別の場所へ置くときは、全スキルを同じディレクトリに並べる。

## インストール

```bash
git clone https://github.com/keymsk1124/skills.git
cd skills
./install.sh
```

最上位の各スキルを、次のリンクとしてユーザー単位のスキル置き場に張る。

- `~/.agents/skills/<name>` → このリポジトリの `<name>`（Codex・Pi などが読む）
- `~/.claude/skills/<name>` → `../../.agents/skills/<name>`（Claude Code が読む）

このリポジトリを指していない同じ名前のファイル・ディレクトリ・リンクがあるときはそのまま残して報告し、終了コード 1 を返す。`./install.sh --uninstall` は、このリポジトリを指すリンクだけを外す。

## プロジェクトの CI から検査スクリプトを使う

`fddd-discover/scripts/check_claims.sh` や `fddd-review/scripts/check_drift.sh` などは、プロジェクトのリポジトリのルートを作業ディレクトリにして実行する。プロジェクト側はスキルの置き場所を環境変数 `FDDD_SKILLS_DIR` で受け取り（未設定時の探し方はプロジェクトの作業ルールで決める）、`"$FDDD_SKILLS_DIR/fddd-review/scripts/check_drift.sh" specs/<ctx>/coverage.yml` のように呼ぶ。CI では、このリポジトリを checkout したディレクトリを `FDDD_SKILLS_DIR` に渡す。

## テスト

```bash
python3 -m unittest discover -s tests
```

`tests/test_scripts.py` は各スキルの `scripts/` を一時ディレクトリの固定データで検査し、`tests/test_layout.py` は、各スキルの `name` がディレクトリ名と同じか、英小文字・数字と、語の間に 1 つずつ置くハイフンだけの 1〜64 文字で、どこにも `anthropic` と `claude` を含まないか、`LICENSE.txt` がルートの `LICENSE` と同じ文面か、frontmatter に `license: MIT` があるか、`tests/` とドットディレクトリ外のすべての Markdown ファイルおよび `*/assets/` 配下のすべてのファイルに `<stem>.ja<ext>` 兄弟ファイル（およびその逆）が揃っているか、`SKILL.ja.md` が `---` で始まっていないかを検査する。変更したら通す。

## ライセンス

MIT（[LICENSE](LICENSE)）。各スキルのディレクトリに同じ文面の `LICENSE.txt` を置き、`SKILL.md` の frontmatter に `license: MIT` を書く。
