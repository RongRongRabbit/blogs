# トラブルシューティング

- `put-log-alarm`が見つからない場合はAWS CLIの対応を確認します。
- 作成直後のIAMエラーは伝播待ちと権限不足を区別します。
- Metric Filterは設定前のログを遡って処理しません。
- ALARMに変化しない場合は投入時刻、閾値、クエリ期間、オフセット、評価周期を確認します。
- SNS通知が届かない場合は購読承認とAlarm actionを確認します。
- CLIのアラーム全体の状態と、コンソールのContributor別状態を区別してください。
- Log Alarmの照会には `--alarm-types LogAlarm` を指定します。削除は1つずつ実施します。
