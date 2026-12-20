# 詳細手順：CloudWatchの監視方式比較

[ハンズオン概要](README.md) | [クリーンアップ](CLEANUP.md)

東京リージョンの検証専用アカウントで、各コードブロックを順に実行します。エラーが出たら後続へ進まず、原因を確認してください。既存環境や実データを使わず、合成ログだけを投入します。

## 0. 準備

### 0-1. 接続先・環境変数

ローカル端末では必要に応じて `AWS_PROFILE` を設定し、CloudShellでは現在のサインイン先を確認します。メール通知を試す場合のみメールアドレスを置換してください。ログ投入にはPythonのBoto3が必要です。ローカル端末では仮想環境を使用します（CloudShellは利用中のPython環境を確認してください）。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install 'boto3[crt]>=1.41,<2'
```


```bash
export AWS_REGION=ap-northeast-1
export LOG_GROUP=/poc/log-alarm-comparison
export NS=LogAlarmPoC
export NOTIFY_EMAIL=YOUR_EMAIL@example.com

aws sts get-caller-identity

export ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
export LOG_GROUP_ARN="arn:aws:logs:${AWS_REGION}:${ACCOUNT_ID}:log-group:${LOG_GROUP}"

aws cloudwatch put-log-alarm help > /dev/null && echo "put-log-alarm OK"
```

**必ず確認：** STSのAccountが自分の検証専用アカウントであること。CLIがLog Alarmに対応していない場合は更新してください。固定リソース名を使用するため、以下の照会とコンソールで同名リソースが存在しないことを確認してから新規構築します。照会エラーは「存在しない」とみなしません。IAMの `NoSuchEntity` のみ、対象ロールが存在しないことを示します。既存リソースがあれば中止し、上書き・削除しないでください。


```bash
aws logs describe-log-groups --log-group-name-prefix "$LOG_GROUP" --region "$AWS_REGION"
aws cloudwatch describe-alarms --alarm-types MetricAlarm LogAlarm CompositeAlarm --alarm-name-prefix poc- --region "$AWS_REGION"
aws iam get-role --role-name poc-log-alarm-query-role
aws iam get-role --role-name poc-log-alarm-logline-role
aws sns list-topics --region "$AWS_REGION"
```
SNSでは `poc-log-alarm-notify` が存在しないことを確認します。作成したリソース名とアカウントIDはローカルに記録します。セッションが切れた場合は環境変数と接続先を再確認し、成功済みの作成コマンドを再実行しないでください。

### 0-2. Log GroupとIAMロール

ログ保持期間は1日です。
```bash
aws logs create-log-group --log-group-name "$LOG_GROUP" --region "$AWS_REGION" &&
aws logs put-retention-policy --log-group-name "$LOG_GROUP" \
  --retention-in-days 1 --region "$AWS_REGION"
```
Scheduled Query用と、通知にログ行を添付するためのロールを作成します。IAM反映に時間がかかることがあります。既存ロールへのポリシー上書きは行いません。
```bash
cat > trust-logs.json <<'EOF'
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": { "Service": "logs.amazonaws.com" },
    "Action": "sts:AssumeRole"
  }]
}
EOF

cat > policy-query.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": [
      "logs:StartQuery",
      "logs:StopQuery",
      "logs:GetQueryResults",
      "logs:DescribeLogGroups"
    ],
    "Resource": "${LOG_GROUP_ARN}:*"
  }]
}
EOF

aws iam create-role --role-name poc-log-alarm-query-role \
  --assume-role-policy-document file://trust-logs.json &&
aws iam put-role-policy --role-name poc-log-alarm-query-role \
  --policy-name poc-log-alarm-query --policy-document file://policy-query.json

cat > trust-cloudwatch.json <<'EOF'
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": { "Service": "cloudwatch.amazonaws.com" },
    "Action": "sts:AssumeRole"
  }]
}
EOF

cat > policy-logline.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["logs:GetQueryResults"],
    "Resource": "${LOG_GROUP_ARN}:*"
  }]
}
EOF

aws iam create-role --role-name poc-log-alarm-logline-role \
  --assume-role-policy-document file://trust-cloudwatch.json &&
aws iam put-role-policy --role-name poc-log-alarm-logline-role \
  --policy-name poc-log-alarm-logline --policy-document file://policy-logline.json

export QUERY_ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/poc-log-alarm-query-role"
export LOGLINE_ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/poc-log-alarm-logline-role"
```
### 0-3. SNS（通知比較を行う場合のみ）

手順4を省略する場合は、このSNS作成・購読を省略できます。受信できる自分のメールアドレスを指定してください。
```bash
export TOPIC_ARN=$(aws sns create-topic --name poc-log-alarm-notify \
  --region "$AWS_REGION" --query TopicArn --output text)
echo "$TOPIC_ARN"

aws sns subscribe --topic-arn "$TOPIC_ARN" --protocol email \
  --notification-endpoint "$NOTIFY_EMAIL" --region "$AWS_REGION"
```
届いたメールの「Confirm subscription」を押して購読を承認します。再接続時は作成済みTopicのARNを記録から復元し、アカウント・リージョンを照合します。

投入時刻、ALARM/OKへの変化時刻、StateReason、追加・変更リソースを [WORKSHEET.md](WORKSHEET.md) に記録します。

## 1. 比較用の監視設定

Metric Filterは設定前のログを処理しないため、ログ投入より先に設定を完了します。手順1〜3では通知を設定しません。

### 1-1. ERROR件数のMetric Filter

InstanceIdをディメンションにし、ERRORログ1件につき1を加算します。
```bash
aws logs put-metric-filter \
  --log-group-name "$LOG_GROUP" \
  --filter-name poc-error-filter \
  --filter-pattern '{ $.eventType = "application" && $.level = "ERROR" }' \
  --metric-transformations "metricName=ErrorCount,metricNamespace=$NS,metricValue=1,dimensions={InstanceId=\$.instanceId}" \
  --region "$AWS_REGION"

aws logs describe-metric-filters --log-group-name "$LOG_GROUP" --region "$AWS_REGION"
```
### 1-2. Metric Alarm（3台分）

閾値は5分間のERROR件数が10を超えることです。004のAlarmは作成しません。
```bash
for INSTANCE in i-demo-001 i-demo-002 i-demo-003; do
  aws cloudwatch put-metric-alarm \
    --alarm-name "poc-metric-error-${INSTANCE}" \
    --namespace "$NS" --metric-name ErrorCount \
    --dimensions Name=InstanceId,Value="$INSTANCE" \
    --statistic Sum --period 300 \
    --evaluation-periods 1 --datapoints-to-alarm 1 \
    --threshold 10 --comparison-operator GreaterThanThreshold \
    --treat-missing-data notBreaching --region "$AWS_REGION"
done

aws cloudwatch describe-alarms --alarm-name-prefix poc-metric-error \
  --query 'MetricAlarms[].{Name:AlarmName,State:StateValue}' \
  --output table --region "$AWS_REGION"
```
3つのAlarmが作成され、初期状態がINSUFFICIENT_DATAまたはOKであることを確認します。

### 1-3. Log Alarm

同じログからinstanceId別に件数を集計します。クエリのオフセットは取り込み遅延を考慮します。
```bash
cat > log-alarm-error.json <<EOF
{
  "QueryString": "fields @timestamp, eventType, instanceId, level | filter eventType = \"application\" and level = \"ERROR\"",
  "LogGroupIdentifiers": ["${LOG_GROUP}"],
  "ScheduledQueryRoleARN": "arn:aws:iam::${ACCOUNT_ID}:role/poc-log-alarm-query-role",
  "AggregationExpression": "count(*) by instanceId | sort desc",
  "ScheduleConfiguration": {
    "ScheduleExpression": "rate(5 minutes)",
    "StartTimeOffset": 420,
    "EndTimeOffset": 120
  }
}
EOF
cat log-alarm-error.json

aws cloudwatch put-log-alarm \
  --alarm-name poc-log-error-by-instance \
  --comparison-operator GreaterThanThreshold \
  --threshold 10 \
  --query-results-to-evaluate 1 \
  --query-results-to-alarm 1 \
  --treat-missing-data notBreaching \
  --scheduled-query-configuration file://log-alarm-error.json \
  --region "$AWS_REGION"

aws cloudwatch describe-alarms --alarm-types LogAlarm --alarm-names poc-log-error-by-instance \
  --region "$AWS_REGION"
```
コンソールのAlarm詳細で、Query、Aggregation、閾値、実行周期、Offset、Missing dataを確認します。EndTimeOffsetが対応していない場合はCLIの更新と公式仕様を確認し、設定を変更する場合は比較条件として記録してください。ログアラームの照会には `--alarm-types LogAlarm` を指定します。

### 1-4. Scheduled Query

CloudWatch Logsコンソールの Scheduled queries で、Log Alarmに対応するAWS管理のクエリが自動作成されたことを確認します。直接編集しません。

### 1-5. ログ投入スクリプト

以下のコマンドで合成ログ投入用のPythonファイルを作成します。
```bash
cat > send_test_logs.py <<'PYCODE'
import argparse, boto3, json, os, time
p = argparse.ArgumentParser()
p.add_argument('--instance', default='i-demo-002')
p.add_argument('--count', type=int, default=15)
a = p.parse_args()
region = os.getenv('AWS_REGION', 'ap-northeast-1')
group = os.getenv('LOG_GROUP', '/poc/log-alarm-comparison')
client = boto3.client('logs', region_name=region)
stream = f'test-{a.instance}-{int(time.time())}'
client.create_log_stream(logGroupName=group, logStreamName=stream)
base = int(time.time() * 1000)
events = [{'timestamp': base+i, 'message': json.dumps({
    'eventType':'application', 'instanceId':a.instance,
    'level':'ERROR', 'message':'Connection timeout', 'sequence':i+1
})} for i in range(a.count)]
client.put_log_events(logGroupName=group, logStreamName=stream, logEvents=events)
print(f'{time.strftime("%H:%M:%S")} {a.instance}: {a.count} ERROR events sent to {stream}')
PYCODE
```
## 2. 001〜003の異常検知

### 2-1. ログ投入

3つのコマンドを同じ5分間の評価ウィンドウに収まるよう連続実行します。境界をまたいだ場合は記録し、結果を実測で判断します。
```bash
python3 send_test_logs.py --instance i-demo-001 --count 2
python3 send_test_logs.py --instance i-demo-002 --count 15
python3 send_test_logs.py --instance i-demo-003 --count 1
```
### 2-2. ログ確認

Logs Insightsで対象Log Groupを選び、直近15分など今回の投入ログを含む範囲で実行します。

```sql
fields @timestamp, instanceId, level
| filter eventType = "application" and level = "ERROR"
| stats count(*) by instanceId
```

期待件数：001=2、002=15、003=1。

### 2-3. 判定を確認

10〜15分程度を目安に、評価履歴を確認します（データ到着やクエリ周期によって変動します）。
```bash
aws cloudwatch describe-alarms --alarm-name-prefix poc-metric-error \
  --query 'MetricAlarms[].{Name:AlarmName,State:StateValue,Reason:StateReason,Updated:StateUpdatedTimestamp}' \
  --output table --region "$AWS_REGION"

aws cloudwatch describe-alarm-history \
  --alarm-name poc-metric-error-i-demo-002 \
  --history-item-type StateUpdate --max-records 5 \
  --query 'AlarmHistoryItems[].{Time:Timestamp,Summary:HistorySummary}' \
  --output table --region "$AWS_REGION"

aws cloudwatch describe-alarms --alarm-types LogAlarm --alarm-names poc-log-error-by-instance \
  --region "$AWS_REGION"

aws cloudwatch describe-alarm-history --alarm-types LogAlarm \
  --alarm-name poc-log-error-by-instance \
  --history-item-type StateUpdate --max-records 5 \
  --region "$AWS_REGION"
```
期待結果：Metric Alarm、Log AlarmのContributorともに002だけがALARMです。状態がすでに回復していた場合は履歴を確認します。コンソールのContributor一覧で対象instanceIdを確認し、Metric Alarmの名前・Dimensionとの違い、StateReasonを記録します。

### 2-4. 回復確認

両方の002がOKへ戻るまで評価履歴を確認します。回復時刻を記録します。

## 3. 新しい監視対象004

両方式がOKに戻ったことを確認後、監視設定は変更せずに実行します。
```bash
python3 send_test_logs.py --instance i-demo-004 --count 15
```
10〜15分程度を目安に評価履歴を確認します。
```bash
aws cloudwatch describe-alarms --alarm-name-prefix poc-metric-error \
  --query 'MetricAlarms[].{Name:AlarmName,State:StateValue}' \
  --output table --region "$AWS_REGION"

aws cloudwatch list-metrics --namespace "$NS" --metric-name ErrorCount \
  --region "$AWS_REGION"
```
期待結果：004のMetricは作成されますが、004用Metric Alarmは存在しません。Log Alarmでは004が新しいContributorとして検知されるかをコンソールで確認します。両方式で新しい対象を監視するために必要な作業を記録します。

## 4. 通知比較（任意）

手順0-3の購読が承認済みで、両方式がOKになってから実行します。今回作成した2つのAlarmのみを更新します。put系の更新は設定全体を指定します。

### 4-1. Metric Alarmへの通知設定

```bash
aws cloudwatch put-metric-alarm \
  --alarm-name "poc-metric-error-i-demo-002" \
  --namespace "$NS" --metric-name ErrorCount \
  --dimensions Name=InstanceId,Value=i-demo-002 \
  --statistic Sum --period 300 \
  --evaluation-periods 1 --datapoints-to-alarm 1 \
  --threshold 10 --comparison-operator GreaterThanThreshold \
  --treat-missing-data notBreaching \
  --alarm-actions "$TOPIC_ARN" \
  --region "$AWS_REGION"
```
### 4-2. Log Alarmへの通知設定

手順1で作成したクエリ設定をそのまま利用し、通知にログ行を含めます。
```bash
aws cloudwatch put-log-alarm \
  --alarm-name poc-log-error-by-instance \
  --comparison-operator GreaterThanThreshold \
  --threshold 10 \
  --query-results-to-evaluate 1 \
  --query-results-to-alarm 1 \
  --treat-missing-data notBreaching \
  --scheduled-query-configuration file://log-alarm-error.json \
  --alarm-actions "$TOPIC_ARN" \
  --action-log-line-count 5 \
  --action-log-line-role-arn "$LOGLINE_ROLE_ARN" \
  --region "$AWS_REGION"
```
変更後もクエリ条件と閾値が変わっていないか、Alarm詳細を確認します。

### 4-3. 通知を発生させる

```bash
python3 send_test_logs.py --instance i-demo-002 --count 15
python3 send_test_logs.py --instance i-demo-004 --count 15
```
期待結果：Metric Alarmは002の1件、Log Alarmは002・004のContributorごとの2件です。実際の受信数を記録し、通知からinstanceIdを特定できるか、ログ行とLogs Insightsへのリンクが含まれるか、通知までの時間を比較します。メール・証跡を共有する際は個人情報を除きます。

## 5. バッチ処理時間：平均値と最大値

この検証のAlarmには通知を設定しません。閾値は300,000 ms（5分）です。

### 5-1. Metric Filter（Job別の処理時間）

```bash
aws logs put-metric-filter \
  --log-group-name "$LOG_GROUP" \
  --filter-name poc-batch-duration-filter \
  --filter-pattern '{ $.eventType = "batch" && $.status = "SUCCESS" && $.durationMs = * }' \
  --metric-transformations "metricName=BatchDurationMs,metricNamespace=$NS,metricValue=\$.durationMs,dimensions={Job=\$.job}" \
  --region "$AWS_REGION"
```
### 5-2. Metric Alarm（3 Job × 2統計 = 6個）

```bash
for JOB in backup cleanup export; do
  for STAT in Average Maximum; do
    aws cloudwatch put-metric-alarm \
      --alarm-name "poc-metric-batch-${JOB}-${STAT}" \
      --namespace "$NS" --metric-name BatchDurationMs \
      --dimensions Name=Job,Value="$JOB" \
      --statistic "$STAT" --period 300 \
      --evaluation-periods 1 --datapoints-to-alarm 1 \
      --threshold 300000 --comparison-operator GreaterThanThreshold \
      --treat-missing-data notBreaching --region "$AWS_REGION"
  done
done
```
### 5-3. Log Alarm（avg / max の2個）

```bash
for STAT in avg max; do
  cat > "log-alarm-batch-${STAT}.json" <<EOF
{
  "QueryString": "fields @timestamp, eventType, job, status, durationMs | filter eventType = \"batch\" and status = \"SUCCESS\"",
  "LogGroupIdentifiers": ["${LOG_GROUP}"],
  "ScheduledQueryRoleARN": "arn:aws:iam::${ACCOUNT_ID}:role/poc-log-alarm-query-role",
  "AggregationExpression": "${STAT}(durationMs) by job | sort desc",
  "ScheduleConfiguration": {
    "ScheduleExpression": "rate(5 minutes)",
    "StartTimeOffset": 420,
    "EndTimeOffset": 120
  }
}
EOF

  aws cloudwatch put-log-alarm \
    --alarm-name "poc-log-batch-${STAT}" \
    --comparison-operator GreaterThanThreshold \
    --threshold 300000 \
    --query-results-to-evaluate 1 \
    --query-results-to-alarm 1 \
    --treat-missing-data notBreaching \
    --scheduled-query-configuration "file://log-alarm-batch-${STAT}.json" \
    --region "$AWS_REGION"
done

aws cloudwatch describe-alarms --alarm-types LogAlarm --alarm-names poc-log-batch-avg poc-log-batch-max \
  --region "$AWS_REGION"
```
### 5-4. 合成バッチログを投入

```bash
cat > send_batch_logs.py <<'PYCODE'
import boto3, json, os, time
region = os.getenv('AWS_REGION', 'ap-northeast-1')
group = os.getenv('LOG_GROUP', '/poc/log-alarm-comparison')
client = boto3.client('logs', region_name=region)
runs = [
    ('backup', 120000), ('backup', 110000), ('backup', 360000),
    ('cleanup', 30000), ('cleanup', 35000),
    ('export', 420000), ('export', 400000),
]
stream = f'test-batch-{int(time.time())}'
client.create_log_stream(logGroupName=group, logStreamName=stream)
base = int(time.time() * 1000)
events = [{'timestamp': base+i, 'message': json.dumps({
    'eventType':'batch', 'job':job, 'status':'SUCCESS', 'durationMs':ms
})} for i, (job, ms) in enumerate(runs)]
client.put_log_events(logGroupName=group, logStreamName=stream, logEvents=events)
print(f'{time.strftime("%H:%M:%S")} {len(events)} batch events sent to {stream}')
PYCODE

python3 send_batch_logs.py
```
### 5-5. Logs Insightsで集計

```sql
fields job, durationMs
| filter eventType = "batch" and status = "SUCCESS"
| stats avg(durationMs), max(durationMs) by job
```

| Job | 平均 (ms) | 最大 (ms) | 平均の期待判定 | 最大の期待判定 |
| --- | ---: | ---: | --- | --- |
| backup | 約196,667 | 360,000 | OK | ALARM |
| cleanup | 32,500 | 35,000 | OK | OK |
| export | 410,000 | 420,000 | ALARM | ALARM |

### 5-6. 状態を比較

10〜15分程度を目安に状態・履歴を確認します。
```bash
aws cloudwatch describe-alarms --alarm-name-prefix poc-metric-batch \
  --query 'MetricAlarms[].{Name:AlarmName,State:StateValue,Reason:StateReason}' \
  --output table --region "$AWS_REGION"

aws cloudwatch describe-alarms --alarm-types LogAlarm --alarm-names poc-log-batch-avg poc-log-batch-max \
  --region "$AWS_REGION"
```
Log AlarmのJobごとのContributorはコンソールで確認します。backupについて、平均では検知せず最大値では検知することが両方式で確認できるか記録します。

## 6. 料金比較に必要なデータ

同じクエリを同じ5分間の範囲でLogs Insightsから実行し、Records scanned、Bytes scannedを記録します。Scheduled queriesの履歴も参照します。
```bash
aws cloudwatch list-metrics --namespace "$NS" --region "$AWS_REGION" \
  --query 'length(Metrics)'
aws cloudwatch describe-alarms --alarm-name-prefix poc-metric \
  --query 'length(MetricAlarms)' --region "$AWS_REGION"
```
本実験の概算では、30日間・5分周期なら1クエリあたり8,640回の実行です。Log Alarmではクエリ回数・スキャン量・Alarm数、Metric方式ではカスタムメトリクス数・Alarm数を数えます。ログ取り込み・保存、通知等も含め、[東京リージョンのCloudWatch料金](https://aws.amazon.com/jp/cloudwatch/pricing/)で実際の課金条件を確認します。30台に増えた場合も、ログ量・集計条件が同じという仮定を明示して比較します。

## 7. 終了

実験途中で止めた場合も [クリーンアップ](CLEANUP.md) に従い、作成済みのものだけを削除し、残存リソースを確認してください。
