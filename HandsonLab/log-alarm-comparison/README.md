# CloudWatch：Log AlarmとMetric Filter＋Metric Alarmの比較

## 学習目標

- 同じログと閾値で2方式の検知結果を比較する。
- 新しい監視対象が現れた場合に追加設定が必要か確認する。
- 集計方法、通知、リソース数の違いを記録する。

## 前提・検証範囲

東京リージョンの専用AWSアカウント、対象APIを扱えるAWS CLI v2、Python 3、CloudWatch・Logs・SNS・IAMの操作権限が必要です。EC2は作成せずJSON形式の合成ログを投入します。ログ・クエリ・メトリクス・アラーム等の料金が発生します。

元の実験は[検証記事](../../articles/log-alarm-vs-metric-filter-alarm.md)で説明しています。この公開用フォルダーからのAWS再実行は未実施です。CLI/APIの対応を事前に確認してください。

## 詳細手順

[詳細手順（STEPS.md）](STEPS.md) にコマンドと期待結果をまとめています。以下の進行順で、対応するコードブロックを1つずつ実行してください。通知比較は任意です。

## 実施手順

リポジトリルートから`cd HandsonLab/log-alarm-comparison`で移動します。

### 1. 準備（[手順0](STEPS.md#0-準備)）

AWSの接続先を確認し、`NOTIFY_EMAIL`を自分のメールへ変更します。通知を使う際はSNS購読の確認メールを承認します。Log Group、専用IAMロールを作成し、出力された実際のIDを記録してください。固定リソース名を使うので手順0の事前確認を行い、既存同名リソースがあれば中止します。

### 2. 比較用の監視設定（[手順1](STEPS.md#1-比較用の監視設定)）

Metric Filterと3台分のMetric Alarmを作成します。Log Alarmは同じログのERROR件数をinstanceIdごとに集計します。Metric Filterは過去のログを処理しないため、設定を完了してから投入します。

### 3. 異常を検出（手順2）

サンプルログを投入し、どのinstanceが異常と判定されたかを確認します。投入時刻、ALARM/OKへ変化した時刻、StateReasonを記録してください。クエリ周期とデータ到着の影響があるため即時反映を前提にしません。

### 4. 対象を追加（手順3）

i-demo-004のログを投入します。Metricが作成されたことと、それに対応するMetric Alarmが存在することは別です。Log Alarm側のContributorと比較し、追加作業を記録します。

### 5. 通知・集計方法（手順4・5）

必要なアラームだけにSNS通知を追加し、通知の実物を確認します。バッチ処理時間のavg/maxを比較し、平均だけでは見えない遅い処理を確認します。

### 6. 結果と終了（手順6・7）

料金の固定金額は本教材では保証しません。クエリ実行回数、スキャン量、メトリクス・アラーム数と利用期間から見積もります。

[WORKSHEET.md](WORKSHEET.md)、[TROUBLESHOOTING.md](TROUBLESHOOTING.md)、[CLEANUP.md](CLEANUP.md)を使用してください。
