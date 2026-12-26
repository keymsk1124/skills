# UI テスト対応表の例

## ソース → 流すクラス

| 変更したソースファイルまたはフォルダ | 流すクラスまたはグループ |
|---|---|
| `Views/ItemList.swift` | `ListFlow`、`DetailFlow` |
| `Views/ItemDetail.swift` | `DetailFlow` |

対応する行がない画面やソースファイルを変えたときは、対応表に行を足してからテストを流す。

## クラス → 扱う画面と主なテスト

| クラスまたはグループ | 画面または領域 | 主なテスト |
|---|---|---|
| `ListFlow` | 01 一覧 | `testFilterItems` |
| `DetailFlow` | 01 一覧、02 詳細 | `testOpenItemFromList` |
