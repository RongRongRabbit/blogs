# クリーンアップ

[ハンズオン概要](README.md) | [詳細手順](STEPS.md)

実験を中断した場合も実施します。**対象は今回作成したリソースだけ**です。実行前に手順0で記録したアカウント・リージョンと名前を照合し、作成していないもののコマンドは省略してください。

## 1. 接続先と対象リソースの確認

```bash
export AWS_REGION=ap-northeast-1
export LOG_GROUP=/poc/log-alarm-comparison
aws sts get-caller-identity
aws cloudwatch describe-alarms --alarm-types MetricAlarm LogAlarm --alarm-name-prefix poc- --region "$AWS_REGION"
aws logs describe-log-groups --log-group-name-prefix "$LOG_GROUP" --region "$AWS_REGION"
```

## 2. アラームの削除

以下は本実験の全アラーム名です。今回作成したことを確認し、それ以外の名前は含めません。途中まで実施した場合は該当する名前だけ指定します。

```bash
aws cloudwatch delete-alarms --alarm-names \
  poc-metric-error-i-demo-001 poc-metric-error-i-demo-002 poc-metric-error-i-demo-003 \
  poc-metric-batch-backup-Average poc-metric-batch-backup-Maximum \
  poc-metric-batch-cleanup-Average poc-metric-batch-cleanup-Maximum \
  poc-metric-batch-export-Average poc-metric-batch-export-Maximum \
  --region "$AWS_REGION"
```

Log Alarmは一括削除できないため、今回作成した対象を1つずつ削除します。

```bash
aws cloudwatch delete-alarms --alarm-names poc-log-error-by-instance --region "$AWS_REGION"
aws cloudwatch delete-alarms --alarm-names poc-log-batch-avg --region "$AWS_REGION"
aws cloudwatch delete-alarms --alarm-names poc-log-batch-max --region "$AWS_REGION"
```

削除できなかった場合は原因を確認し、必要に応じてCloudWatchコンソールから対象を削除します。対象Alarmが消えたこと、CloudWatch LogsのScheduled queriesで対応するAWS管理のクエリが消えたことを確認してから次へ進みます。

## 3. Metric Filter・Log Group

```bash
aws logs delete-metric-filter --log-group-name "$LOG_GROUP" --filter-name poc-error-filter --region "$AWS_REGION"
aws logs delete-metric-filter --log-group-name "$LOG_GROUP" --filter-name poc-batch-duration-filter --region "$AWS_REGION"
aws logs delete-log-group --log-group-name "$LOG_GROUP" --region "$AWS_REGION"
```

## 4. SNS・IAMロール

SNSを作成した場合は、記録済みのTopic ARNを確認して設定します。Topicの削除により今回の購読も削除されます。

```bash
export TOPIC_ARN='<今回作成したSNS Topic ARN>'
aws sns delete-topic --topic-arn "$TOPIC_ARN" --region "$AWS_REGION"
```

今回作成した2つのロールだけを削除します。

```bash
aws iam delete-role-policy --role-name poc-log-alarm-query-role --policy-name poc-log-alarm-query
aws iam delete-role --role-name poc-log-alarm-query-role
aws iam delete-role-policy --role-name poc-log-alarm-logline-role --policy-name poc-log-alarm-logline
aws iam delete-role --role-name poc-log-alarm-logline-role
```

## 5. 最終確認

```bash
aws cloudwatch describe-alarms --alarm-types MetricAlarm LogAlarm --alarm-name-prefix poc- --region "$AWS_REGION"
aws logs describe-log-groups --log-group-name-prefix "$LOG_GROUP" --region "$AWS_REGION"
aws sns list-topics --region "$AWS_REGION"
aws iam get-role --role-name poc-log-alarm-query-role
aws iam get-role --role-name poc-log-alarm-logline-role
```

今回のAlarm、Log Group、SNS Topicがなくなり、削除したロールの照会がNoSuchEntityになることを確認します。他の実験のリソースが残っていても削除しません。カスタムメトリクスは送信を停止し、課金状況を確認します。履歴がしばらく表示されることがあります。

不要になったローカルの `send_test_logs.py`、`send_batch_logs.py`、作成したIAMポリシーJSON、Log Alarm設定JSONは個別に確認して整理します。必要な証跡は非公開の場所に保存してください。

参考：[DeleteAlarms](https://docs.aws.amazon.com/cli/latest/reference/cloudwatch/delete-alarms.html)、[DescribeAlarms](https://docs.aws.amazon.com/cli/latest/reference/cloudwatch/describe-alarms.html)
