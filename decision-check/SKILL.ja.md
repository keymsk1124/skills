# Decision による判定

作業手順の中で決まった形式の判定が必要なときに使う。送信が認められた情報だけを渡す。Google は[無料枠への入力](https://aistudio.google.com/docs/models/gemini-decision-2#pricing)を製品の改善に使うことがある。送る前に秘密情報と不要な個人情報を取り除く。

## 問いを作る

`python3 ~/.agents/skills/decision-check/scripts/decision_check.py` の標準入力に JSON オブジェクトを渡すか、JSON ファイルを唯一の引数として渡す。macOS または Linux の Python 3.9 以降、標準ライブラリ、OS のタイムゾーン情報を使う。

```json
{
  "purpose": "support-triage",
  "input": "毎回ダウンロードが途中で止まります。",
  "questions": {
    "repeatable": {"type": "noul", "instructions": "利用者は繰り返し失敗すると報告しているか。"},
    "team": {
      "type": "choice",
      "instructions": "どのチームが担当するか。",
      "criteria": {"billing": "支払いと返金", "product": "機能の不具合", "other": "それ以外の依頼"}
    },
    "impact": {
      "type": "score",
      "instructions": "利用者は作業をどこまで進められるか。",
      "criteria": ["まったく進められない", "半分程度", "すべて"]
    }
  }
}
```

- `purpose` はローカルでの記録用に、機密情報を含まない短い名前にする。`input` に文字列か [Decisions API の入力ブロック](https://aistudio.google.com/docs/decisions-api#input)を渡す。画像のブロックには `type: image`、`mime_type`、base64 の `data` または `uri` を使う。
- 独立した問いを1〜1,000個作り、キーに `[A-Za-z0-9_-]{1,64}` を使う。各 `instructions` に問いの全文を書く。モデルは共通の入力を見て、問いごとに独立して判定する。
- `noul` は「はい」の確率を返す。確率が低く確信度が高ければ「いいえ」と判断できる。
- `choice` は2〜255個の選択肢の ID と説明を対応させる。該当なしの `other` を含める。API は ID を UTF-8 のバイト順に並べ、同点なら先頭の ID を選ぶ。業務上の優先順位は問いの本文に明記する。
- `score` は低い順に2〜255段階の説明を取る。各段階の間隔が等しい線形の尺度にする。結果は0から始まる添字の加重平均で、段階の中間の値も取る。
- `answers[key]` の答えと `confidence` を分けて読む。正解を付けた実際の作業例を使ってしきい値を決める。一致率と判定を採用できる割合の両方を測る。

## 結果を扱う

成功時は `answers` と `usage` を含む JSON を返し、終了コードは0になる。終了コードが0以外なら `{"status":"unavailable","reason":"..."}` を読む。`split_required` なら入力か問いを分割して再度試す。キーがない場合、日次上限、サービスや手元でのエラーでは、呼び出し元が自分で判定して進める。

キーは `GEMINI_API_KEY`、次に macOS キーチェーンのサービス名 `gemini-decision-api` の汎用パスワードから読む。認証情報はここに保管する。キーはリクエストヘッダーだけに載せる。

## 共通の送信枠と記録

- `DECISION_CHECK_MAX_WAIT` に待ち時間の目安を秒単位で設定する（初期値120秒）。0以上の有限の数値を指定する。空文字や不正な値を指定すると、理由 `invalid_max_wait` で `unavailable` を返す。通常の経路選択と失敗の分類では設定値を最大3秒に抑える。
- キーチェーンの読み取り、送信枠の待機、HTTP 送信、再試行の前に残り時間を確認する。次の待機で残り時間を使い切る場合は、すぐに理由 `busy` で `unavailable` を返す。HTTP 送信のたびに、30秒と残り時間の短い方をソケット操作ごとのタイムアウトに設定する。接続や応答の読み取りに複数の操作を要するため、呼び出し全体の経過時間は設定値を超えることがある。
- 問いも含めて、ASCII 約3文字で1トークン、ほかは1文字で1トークンとし、書式の分を加える。画像1枚分は `DECISION_CHECK_IMAGE_TOKENS` で設定する（初期値1,500）。見積もりと `usage.total_input_tokens` を比較して調整する。
- 見積もりが40,000トークンを超える入力は分割する。HTTP 送信のたびに SQLite の書き込みロックを取って枠を予約する。直近60秒で45,000トークン、190件に収まるまで待つ。1日9,500件の上限は[米国太平洋時間の午前0時](https://aistudio.google.com/docs/rate-limits)にリセットする。429 と 5xx は1秒、2秒と待ち、最大2回再試行する。
- 全呼び出し元で `~/.agents/decision-check/state.sqlite3`（`DECISION_CHECK_STATE`）を共有する。予約には時刻と見積もりを記録し、成功時に実測値に更新する。
- `~/.agents/decision-check/calls.jsonl`（`DECISION_CHECK_LOG`）には1回につき1行、時刻、用途、見積もりと実測のトークン数、所要ミリ秒、各問いの答えと確信度、失敗時の理由コードを記録する。問いと選択肢の ID には記録してよい内容を使う。どちらのファイルにも入力本文を残さない。
