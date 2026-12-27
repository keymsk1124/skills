エージェント向けの正本は [cleanup.md](cleanup.md) です。

# 作業後の片付け

## 担当がマージ時または作業をやめるとき

作業をやめるときは、その時点で自分が作ったものを確かめる。利用中のものと、所有者や状態を確認できないものは残して親に報告する。シミュレータ、プルリクエスト、別の道具が管理する worktree のないローカル作業では、自分が作ったものに対応する手順だけを使う。ほかの担当が使っている作業場所では片付けを実行しない。

1. テスト結果や証拠を必要な場所に保存する。自分が作ったシミュレータは名前と UDID を照合し、停止を確認して、プロジェクトの手順で消す。`simulators.protected` の名前は除く。片付けスクリプトはシミュレータの起動と停止を行わない。
2. 別の道具が管理する worktree（例: `~/.t3/worktrees` や設定した `worktrees.t3` 配下の T3 の worktree）は、その道具で片付ける。
3. 自分で作った通常の worktree は、`git -C <パス> status --short --untracked-files=normal` で未コミットの変更がないことを確かめ、`git worktree remove <パス>` で消す。`git worktree list --porcelain` で、その配下に別の登録された worktree がないか確かめる。内側の worktree はそれぞれ独立して所有者、状態、利用終了を先に確認し、内側の登録された worktree が残っている間は、それが無視対象やロック中、別の道具の管理下でも外側の worktree を残す。worktree を消すと、中の無視ファイル（`.env` など）も消える。必要なものは先に保管する。中のビルド成果物も一緒に消える。ロックされた worktree と利用中の worktree は残して報告する。
4. マージ済みのローカルブランチは `git branch -d <ブランチ>` で消す。squash マージで `-d` が拒まれるときは、プロジェクトの PR 操作画面やコマンドで、プルリクエストが同じリポジトリから設定した取り込み先ブランチへ向けた `MERGED` であり、先端コミットが `git rev-parse <ブランチ>` と一致することを確かめてから `git branch -D <ブランチ>` を使う。一致するマージ済み PR がないブランチは、手で確かめるまで残す。
5. worktree の外に置いた作業用の一時ファイルとビルド成果物のうち、自分が作って使い終えたものを消す。共有のキャッシュと利用者の成果物は残す。

## 親が親 issue を閉じた後

本体のチェックアウトでスキルの片付けスクリプトを実行する。リポジトリや worktree のパスを渡すこともできる。スクリプトは既定で一覧を出すだけで、何も変更しない。削除には `--delete` と、確認済みの対象を 1 つ以上明示する。対象は `--worktree <絶対パス>` または `--simulator <UDID>` で指定する。対象を付けない `--delete` は拒否する。`--repo` は対象リポジトリの範囲と、読む `.agents/workspace.yml` がある worktree のルートを選び（既定は現在のディレクトリ）、所有権の証拠にはならない。

```bash
# worktree、シミュレータ、ビルドの残り物と判断を一覧にする
"<skill-dir>/scripts/cleanup.sh" --repo <main-checkout>

# 確認済みの worktree を 1 つ消す（絶対パス）
"<skill-dir>/scripts/cleanup.sh" --repo <main-checkout> --delete --worktree /abs/path/to/worktree

# 確認済みのシミュレータを 1 つ消す（UDID の完全一致）
"<skill-dir>/scripts/cleanup.sh" --repo <main-checkout> --delete --simulator <UDID>
```

スクリプトは、あれば `--repo` で選んだ worktree のルートにある `.agents/workspace.yml` を読む。`<base>` は取り込み先のブランチ名（`base`、省略時は `main`）を表す。設定ファイルがなければ Git の worktree とブランチだけを調べ、既定の道具管理の worktree 置き場を保護する。設定のない一人での作業では、一覧を出し、自分が作った worktree を使い終えたと確かめてから、その絶対パスを `--delete --worktree` に渡す。シミュレータは `simulators` が設定されているときだけ読む。

ドライランの一覧は全項目を出す。安全確認を通った項目も「消してよい」とは表示せず、所有と利用終了の確認が必要だと表示する。明示して選ぶことがその確認になる。選んだ項目も安全確認に通らなければ残り、選んだ対象を残したときはスクリプトが非ゼロで終了する。

スクリプトは、選んだ場合でも次の項目を消さない。

- 主作業場所、または取り込み先のブランチ（`base`）をチェックアウトしている worktree
- 配下に別の登録された worktree を含む worktree。内側の worktree が無視対象、ロック中、別の道具の管理下でも対象
- 別の道具が管理する worktree、`worktrees.parent` 配下の未登録フォルダ、`artifacts.directory` と `artifacts.external` のビルドの残り物
- 未コミットの変更、ロック、パスの消失、ローカルブランチなしのいずれかがある worktree
- 開いている PR がある、GitHub リポジトリで PR の状態を確認できない、または下の PR と祖先の規則で、マージ済み PR の一致と base に含まれることのどちらも確認できないブランチを持つ worktree
- 保護された名前、起動中または停止以外の状態、無効な UDID、開いた issue または状態不明の issue、番号のない名前のシミュレータ

PR の照会は、本体のチェックアウトに GitHub の `origin` があるときだけ行う。GitHub の `origin` がないリポジトリでは PR の照会を行わず、ローカルの `<base>` ブランチに含まれるブランチを、明示して選んだときに既存の祖先判定で消せる。GitHub の `origin` があるときは、PR の状態が不明なら残し、開いている PR があれば残す。マージ済み PR がマージの証拠になるのは、同じリポジトリ（`isCrossRepository: false`）から設定した `base` へ向き、`headRefOid` が worktree の先端と一致するときだけである。PR の状態が分かり（PR がない場合も含む）、開いている PR がなければ、`origin/<base>` またはローカルの `<base>` ブランチに含まれるブランチも対象になる。

ブランチの削除は、同じリポジトリ・取り込み先・先端が一致するマージ済み PR を確認できたときは `git branch -D` を使う。それ以外は `git branch -d` を試し、`-d` が拒んだときは、取り込み先に含まれると確認できたブランチに限って `git branch -D` に切り替える。worktree を消した後にブランチが進んでいた場合は、ブランチを残す。スクリプトはシミュレータの起動と停止を行わず、`Shutdown` 状態で有効な UUID を持つ端末だけを消す。テストではシミュレータのコマンドをスタブに置き換える。

削除は、明示して選んだ次の 2 種類に限る。

- **通常の worktree とそのブランチ:** `--worktree <絶対パス>` で選ぶ。未コミットの変更がなく、ロックされておらず、別の道具の管理下になく、配下に別の登録された worktree がなく、取り込み先のブランチをチェックアウトしていない。GitHub の `origin` があるときは、先端が同じリポジトリから `base` へ向けたマージ済み PR の先端コミットと一致するか、PR の状態が分かり開いている PR がなく、コミットが `origin/<base>` またはローカルの `<base>` ブランチに含まれる。GitHub の `origin` がないときは、コミットがローカルの `<base>` ブランチに含まれる。
- **シミュレータ:** `--simulator <UDID>` で選ぶ。名前が `simulators.prefix` に続く番号で、その番号が本体の GitHub リポジトリの閉じた issue を指し（`simulators.number: issue`）、状態が `Shutdown`、UDID が有効な UUID で、名前が `simulators.protected` にない。

worktree を消すと、中の無視ファイル（`.env` など）も消える。必要なものは先に保管する。配下に別の登録された worktree を含む worktree は残す。別の道具が管理する worktree、未登録フォルダ、ビルドの残り物は一覧に出すだけである。
