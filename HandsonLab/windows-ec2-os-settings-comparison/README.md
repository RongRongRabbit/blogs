# Windows EC2の設定調査：Run Command・Inventory・Snapshot

## 学習目標

- 設定値の取得時点を比較する。
- 停止中のOSを復元ディスクから調査する。

## 検証範囲

既存の実験資料を公開用に整理したものです。このフォルダーからのAWS再デプロイは未実施です。以下の期待結果は参加者自身のログで確認してください。

関連：[検証記事](../../articles/windows-ec2-os-settings-comparison.md)

## 実施手順

リポジトリルートから `cd HandsonLab/windows-ec2-os-settings-comparison` で移動して開始します。

### 1. 前提と構築

AWS CLI v2、Python 3、専用AWSアカウントを準備します。EC2・Windowsライセンス・EBS・Snapshot・Public IPv4等の料金が発生します。対象はWindows Server 2022、分析用は署名競合を避けるためWindows Server 2025です。RDPの受信許可は作りません。

```bash
export AWS_DEFAULT_REGION=ap-northeast-1
export STACK=ec2-os-windows-lab
aws sts get-caller-identity
aws cloudformation validate-template --template-body file://template.yaml
aws cloudformation describe-stacks --stack-name "$STACK"
```

対象名が存在しない（スタックが存在しない旨のValidationError）ことを確認します。既存スタックがあれば別の新しい名前に変更し、再確認してください。AccessDenied等は不存在とみなしません。以下のdeployは既存スタックを更新する可能性があるため、新規名を確認してから実行します。

```bash
aws cloudformation deploy --template-file template.yaml --stack-name "$STACK" --capabilities CAPABILITY_IAM
```

デプロイ成功後に実行します。

```bash
export ID=$(aws cloudformation describe-stacks --stack-name "$STACK" --query "Stacks[0].Outputs[?OutputKey=='TargetInstanceId'].OutputValue | [0]" --output text)
export ANALYSIS=$(aws cloudformation describe-stacks --stack-name "$STACK" --query "Stacks[0].Outputs[?OutputKey=='AnalysisInstanceId'].OutputValue | [0]" --output text)
aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$ID,$ANALYSIS" --output table
```

両方Onlineになるまで待ちます。以降のコマンドは選んだスタック名を指定します。セッションが切れた場合は接続先と変数を再確認してください。

### 2. 現在値と定期収集値

```bash
python3 lab.py sample --stack "$STACK" --instance "$ID" --value 1 --output evidence/00
python3 lab.py run --stack "$STACK" --instance "$ID" --output evidence/01
python3 lab.py setup --stack "$STACK" --instance "$ID" --output evidence/setup
```

既存のInventory Associationと重複しないことを事前に確認します。State Managerで関連付けの成功を確認した後、取得します。

```bash
python3 lab.py inventory --stack "$STACK" --instance "$ID" --output evidence/02
```

`SampleValue=1`と`CaptureTime`を記録します。欠落項目を取得不可と一般化しないでください。

### 3. Snapshotのオフライン調査

対象EC2を停止し、ルートEBSのSnapshotをコンソールで作成します。完了後、分析EC2と同じAZに新しいボリュームを作り、追加ディスクとしてアタッチします。元のルートEBSは取り外しません。

分析EC2を対象にSystems ManagerのRun Command（AWS-RunPowerShellScript）で以下の読み取り専用コマンドを実行し、追加ディスクのSerialNumberと今回アタッチしたEBS IDを照合します。

```powershell
Get-Disk | Format-Table Number, SerialNumber, IsBoot, IsSystem, IsReadOnly, IsOffline
Get-Partition | Format-Table DiskNumber, PartitionNumber, DriveLetter
Get-Volume | Format-Table DriveLetter, FileSystemLabel, FileSystem
```

ディスク番号を特定できない場合は中止します。初期化・フォーマットはしません。確認した追加ディスクだけを読み取り専用にしてからオンライン化し、Windowsパーティションのドライブ文字を確認します。署名競合時は停止して確認してください。オンライン化時に書き込み可能な状態を経由する場合、完全無変更のフォレンジック取得とは主張できません。

```bash
python3 lab.py offline --stack "$STACK" --instance "$ANALYSIS" --drive E: --output evidence/03
```

`E:`は実際のドライブ文字に置換します。スクリプトは非システム・読み取り専用ディスクを検査し、ハイブのコピーをロードします。出力とアンロードの成功を確認してください。

### 4. 値を変更して比較

対象EC2を起動してSSM Onlineを確認します。

```bash
python3 lab.py sample --stack "$STACK" --instance "$ID" --value 2 --output evidence/04
python3 lab.py run --stack "$STACK" --instance "$ID" --output evidence/05
python3 lab.py inventory --stack "$STACK" --instance "$ID" --output evidence/06
```

Run Commandは2、既存Snapshotは1です。Inventoryは次回収集まで1の可能性があります。更新済みならその結果を記録します。Systems ManagerのState Managerで、手順2で作ったInventory Association（`evidence/setup/association.json` のID）の実行を行い、成功とCaptureTimeの更新を確認後、別出力先で取得します。

```bash
python3 lab.py inventory --stack "$STACK" --instance "$ID" --output evidence/07
```

Snapshotが示す時点は読み取り時刻ではなく取得時点です。レジストリ値とRDP接続可否、サービスの起動設定と稼働状態も区別してください。

## 結果の記録

[WORKSHEET.md](WORKSHEET.md)を必要に応じてローカルへコピーし、結果を記録してください。既存の記録は上書きしません。

```bash
mkdir -p evidence
test -e evidence/worksheet.md || cp WORKSHEET.md evidence/worksheet.md
```

## 困ったとき・終了時

[TROUBLESHOOTING.md](TROUBLESHOOTING.md)と[CLEANUP.md](CLEANUP.md)を参照してください。
