---
title: "Windows EC2の内部設定をどこまで確認できるか？SSM Run Command・Inventory・EBSスナップショットの比較検証"
emoji: "🔍"
type: "tech"
topics: ["aws", "ec2", "ssm", "windows", "security"]
published: false
---

## はじめに

EC2のインスタンスタイプやセキュリティグループなどの設定情報は、AWS APIから取得できます。一方、OS内部の設定を確認する場合は、別の方法が必要になります。

OS内部の調査にはSSM Run Commandを利用することが多いですが、調査のたびに対象OS上でコマンドを実行せずに、設定を確認する方法はないのでしょうか。

今回はWindows EC2を対象に、追加の調査用エージェントを導入せず、以下の3つの方法でOS内部の設定を確認してみました。

- SSM Run Command
- SSM Inventory
- EBSスナップショット

取得できる情報の違いに加え、OSの設定を変更した際に、それぞれの取得結果がどのように変化するかも検証します。

## 本記事の対象者

- EC2のOS設定をセキュリティ点検のために確認したい方
- SSM Run CommandとInventoryで取得できる情報や、情報の鮮度の違いを知りたい方
- 停止中のWindows EC2の設定を、EBSスナップショットから調査する方法を検討している方

## 3つの調査方法

今回使用する3つの方法を整理します。

| 方法 | 仕組み | 取得する情報 |
| --- | --- | --- |
| SSM Run Command | SSM Agent経由でPowerShellを実行 | コマンド実行時の設定値や稼働状態 |
| SSM Inventory | SSM Agentによる定期的な情報収集 | 最後に収集された設定情報 |
| EBSスナップショット | 復元したEBSボリュームを別のEC2で分析 | スナップショット取得時点のディスク上の情報 |

SSM Inventoryでは、インストール済みのアプリケーションやWindowsサービスだけでなく、指定したWindowsレジストリの値も収集できます。

また、EBSスナップショットを利用する方法では、対象OSを起動せずにディスク上の設定情報を確認できる可能性があります。

なお、Run CommandとInventoryは既存のSSM Agentを利用するため、完全なエージェントレス方式ではありません。

## 検証環境

CloudFormationを使用して、検証対象EC2と分析用EC2を構築しました。

| 項目 | 検証対象EC2 | 分析用EC2 |
| --- | --- | --- |
| OS | Windows Server 2022 | Windows Server 2025 |
| インスタンスタイプ | t3.medium | t3.medium |
| ルートボリューム | gp3 40 GiB | gp3 40 GiB |
| リージョン | ap-northeast-1 | ap-northeast-1 |
| 接続方式 | Systems Manager | Systems Manager |

分析用EC2は当初Windows Server 2022で構築しましたが、後述するディスク署名の競合により、Windows Server 2025へ変更しました。

構築後、Fleet Managerから両方のEC2がSSMのマネージドノードとしてオンラインになっていることを確認します。

![SSMマネージドノードの確認](/images/windows-ec2-os-settings-comparison/01-ssm-online.png)

検証構成は以下のとおりです。

```mermaid
flowchart TD
    A["AWS CLI / Systems Manager"] -->|Run Command| B["検証対象EC2<br/>Windows Server 2022"]
    B -->|定期収集| C["SSM Inventory"]
    B --> D["Root EBS"]
    D --> E["EBS Snapshot"]
    E --> F["復元したEBS Volume"]
    F --> G["分析用EC2<br/>Windows Server 2025"]
```

### 調査対象の設定

今回は以下の設定を中心に調査します。

| 調査項目 | レジストリ値・取得情報 |
| --- | --- |
| RDP接続設定 | fDenyTSConnections |
| ネットワークレベル認証（NLA） | UserAuthentication |
| NTPサーバ設定 | NtpServer |
| 時刻同期方式 | Type |
| Windows Timeサービスの起動設定 | Start |
| 検証用設定値 | SampleValue |

設定変更前後の取得結果を比較するため、検証用のレジストリ値を作成します。

実際のセキュリティ設定を変更するのではなく、この値を使用して情報の鮮度を確認します。

```powershell
New-Item -Path 'HKLM:\SOFTWARE\OSComparisonLab' -Force | Out-Null

New-ItemProperty `
    -Path 'HKLM:\SOFTWARE\OSComparisonLab' `
    -Name SampleValue `
    -PropertyType DWord `
    -Value 1 `
    -Force
```

初期値は `1` とし、後半の検証で `2` に変更します。

## 検証① SSM Run Command

まず、Run Commandを使用してOS内部の情報を取得します。

`AWS-RunPowerShellScript` を使用することで、対象EC2上のPowerShellコマンドを実行できます。

例えば、RDPの設定値は以下のように取得できます。

```powershell
Get-ItemPropertyValue `
    -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server' `
    -Name 'fDenyTSConnections'
```

レジストリ値に加え、サービスの稼働状態や時刻同期状態、リッスンポートなども取得できます。

```powershell
# Windows Timeサービス
Get-Service W32Time

# 時刻同期状態
w32tm /query /status

# リッスンポート
Get-NetTCPConnection -State Listen

# ローカルユーザー
Get-LocalUser
```

今回は複数の調査項目をまとめて取得し、JSON形式で結果を出力しました。

![Run Commandによる取得結果](/images/windows-ec2-os-settings-comparison/02-run-command.png)

検証用の `SampleValue` は初期値の `1` となっています。

Run Commandでは、レジストリに保存されている設定値だけでなく、現在のサービスの稼働状態や時刻同期状態なども確認できました。

一方で、新たに情報を取得するには、対象EC2が稼働しており、SSM Agentが通信できる必要があります。

## 検証② SSM Inventory

SSM Inventoryでは、あらかじめ収集対象を設定しておくことで、OS内部の情報を定期的に収集できます。

### 収集対象の設定

State Managerで `AWS-GatherSoftwareInventory` の関連付けを作成し、収集間隔を30分に設定しました。

![Inventoryの関連付け設定](/images/windows-ec2-os-settings-comparison/03-inventory-association.png)

Windowsレジストリの収集対象として、以下のパスと値の名前を指定します。

| レジストリパス | 値の名前 |
| --- | --- |
| `HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Control\Terminal Server` | fDenyTSConnections |
| `HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Control\Terminal Server\WinStations\RDP-Tcp` | UserAuthentication |
| `HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Services\W32Time\Parameters` | NtpServer, Type |
| `HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Services\W32Time` | Start |
| `HKEY_LOCAL_MACHINE\SOFTWARE\OSComparisonLab` | SampleValue |
| `HKEY_LOCAL_MACHINE\SOFTWARE\Amazon\MachineImage` | AMIName |

再帰的な収集は無効としています。

AWS CLIなどから指定する場合は、以下のようなJSON形式で `windowsRegistry` パラメータを設定できます。

```json
[
  {
    "Path": "HKEY_LOCAL_MACHINE\\SOFTWARE\\OSComparisonLab",
    "Recursive": false,
    "ValueNames": ["SampleValue"]
  }
]
```

:::message
JSONで指定する場合はバックスラッシュのエスケープが必要ですが、マネジメントコンソールの入力欄には通常のレジストリパスを指定します。
:::

### 取得結果

関連付けの実行後、Fleet Managerから対象EC2のインベントリを開き、インベントリタイプとして `AWS:WindowsRegistry` を選択します。

![Windows Registry Inventoryの取得結果](/images/windows-ec2-os-settings-comparison/04-registry-inventory.png)

Run Commandと同様に、NLAの設定やNTPサーバ、Windows Timeサービスの起動設定、検証用の `SampleValue` を取得できました。

`SampleValue` は `1` となっています。

AWS CLIからも取得結果を確認できます。

```bash
aws ssm list-inventory-entries \
  --instance-id "$ID" \
  --type-name AWS:WindowsRegistry \
  --query "{CaptureTime:CaptureTime,Sample:Entries[?ValueName=='SampleValue']}"
```

ここで確認しておきたいのが `CaptureTime` です。

Inventoryは問い合わせのたびに対象OSから情報を取得する仕組みではなく、収集済みの情報を参照します。そのため、取得した値がいつの時点の情報なのかを確認する必要があります。

## 検証③ EBSスナップショット

次に、対象EC2上で調査コマンドを実行せずに、OS内部の設定を確認できるか検証します。

### スナップショットからのボリューム復元

今回はディスク上のデータの整合性を考慮し、検証対象EC2を停止してからルートボリュームのスナップショットを作成しました。

![検証対象EC2の停止](/images/windows-ec2-os-settings-comparison/05-target-stopped.png)

作業の流れは以下のとおりです。

1. 検証対象EC2を停止する。
2. ルートEBSボリュームのスナップショットを作成する。
3. スナップショットから新しいEBSボリュームを作成する。
4. 復元したEBSボリュームを分析用EC2にアタッチする。
5. 分析用EC2からディスク上の設定情報を読み取る。

復元するEBSボリュームは、分析用EC2と同じアベイラビリティゾーンに作成します。

元のルートボリュームを取り外す必要はなく、調査にはスナップショットから復元したボリュームを使用します。

### ディスク署名の競合

今回の検証では、スナップショットから復元したEBSボリュームを分析用EC2にアタッチした際に、ディスクを正常に認識できない事象が発生しました。

EC2のマネジメントコンソール上ではアタッチ済みとなっていましたが、PowerShellからディスクを確認できなくなりました。

再アタッチや再起動でも解消しなかったため、Windowsのシステムイベントログを確認します。

```powershell
Get-WinEvent -FilterHashtable @{
    LogName = 'System'
    StartTime = (Get-Date).AddHours(-2)
} -ErrorAction SilentlyContinue |
Where-Object {
    $_.ProviderName -match 'disk|storport|nvme|partmgr|volmgr'
} |
Select-Object TimeCreated,ProviderName,Id,LevelDisplayName,Message |
Format-List
```

![ディスク署名の競合を示すイベントログ](/images/windows-ec2-os-settings-comparison/09-disk-signature-collision.png)

`partmgr` のEvent ID 58が出力されており、Disk 0とDisk 1のディスク署名が重複していることが分かりました。

当初、検証対象EC2と分析用EC2は同じWindows Server 2022のAMIから構築していました。

AWSの公式ドキュメントにも、ディスク署名の競合を回避するため、一時的なインスタンスには異なるバージョンのWindows AMIを使用するよう記載されています。

https://docs.aws.amazon.com/ja_jp/AWSEC2/latest/UserGuide/ResettingAdminPassword_EC2Launchv2.html

そこで、検証対象EC2はそのまま残し、分析用EC2のみWindows Server 2025に変更しました。

変更後の分析用EC2に復元ボリュームをアタッチしたところ、ディスクを正常に認識できるようになりました。

### オフラインでのレジストリ確認

分析用EC2から、以下のコマンドでディスクを確認します。

```powershell
Get-Disk | Format-Table `
    Number,SerialNumber,PartitionStyle, `
    IsOffline,IsReadOnly,IsBoot,IsSystem
```

EBSボリュームIDとディスクのシリアル番号を照合し、復元したディスクを特定します。

オンライン化してドライブ文字を確認した後、復元ディスクを読み取り専用に設定しました。

:::message alert
ディスクを操作する際は、必ず復元したボリュームであることを確認してください。分析用EC2のシステムディスクを誤って操作しないよう注意が必要です。

今回はオンライン化の過程で書き込み可能な状態を経由しているため、調査開始から終了までディスクが完全に無変更であることを保証するものではありません。
:::

Windowsのレジストリ情報は、ディスク上のハイブファイルに保存されています。

今回は復元したボリュームの `Windows\System32\config` 配下にある以下のファイルを使用します。

| ハイブファイル | 調査内容 |
| --- | --- |
| SYSTEM | RDP、NLA、Windows Timeの設定 |
| SOFTWARE | OS情報、検証用のSampleValue |

ハイブファイルを分析用EC2の一時ディレクトリにコピーし、`reg load` で読み込みます。

例えば、SOFTWAREハイブから検証用の設定値を確認する場合は、以下のようになります。

```powershell
# 作業用ディレクトリの作成
$workDir = Join-Path $env:TEMP ("OSLab-" + [guid]::NewGuid())

New-Item -ItemType Directory -Path $workDir | Out-Null

# SOFTWAREハイブのコピー
Copy-Item `
    -LiteralPath 'D:\Windows\System32\config\SOFTWARE' `
    -Destination "$workDir\SOFTWARE"

# コピーしたハイブの読み込み
reg.exe load HKLM\OfflineSoftware "$workDir\SOFTWARE"

# レジストリ値の確認
reg.exe query HKLM\OfflineSoftware\OSComparisonLab /v SampleValue

# アンロード
reg.exe unload HKLM\OfflineSoftware
```

※ ドライブ文字は実際の復元ディスクに合わせて指定します。

SYSTEMハイブについては、`Select\Current` の値を確認し、対応するControlSetから設定値を取得します。

今回はこれらの処理をスクリプト化し、分析用EC2のRun Commandから実行しました。

![オフラインレジストリの取得結果](/images/windows-ec2-os-settings-comparison/14-offline-registry.png)

検証対象EC2が停止している状態でも、以下の情報を取得できました。

- RDP接続設定
- NLA設定
- NTPサーバ設定
- Windows Timeサービスの起動設定
- OS情報
- SampleValue

分析用EC2はWindows Server 2025ですが、取得結果は検証対象EC2のWindows Server 2022となっています。

`SampleValue` も初期値の `1` を取得できました。

対象OSを起動せず、対象OS上でコマンドを実行することなく、ディスク上に保存された設定を確認できました。

## 検証④ 設定変更後の取得結果

ここまでの検証では、3つの方法すべてで `SampleValue=1` を取得できました。

では、OS上の設定を変更すると、取得結果はどのように変化するのでしょうか。

検証対象EC2を起動し、`SampleValue` を `1` から `2` に変更します。

```powershell
Set-ItemProperty `
    -Path 'HKLM:\SOFTWARE\OSComparisonLab' `
    -Name SampleValue `
    -Value 2
```

この状態で、3つの方法を使用して再度確認します。

### Inventoryの再収集前

まず、Inventoryの再収集を実行する前に、取得結果を確認します。

![再収集前のInventory](/images/windows-ec2-os-settings-comparison/17-inventory-before-refresh.png)

OS上の値は変更されていますが、Inventoryでは引き続き変更前の値である `1` が表示されています。

### Run Command

Run Commandを実行し、現在のOS内部の設定を確認します。

![設定変更後のRun Command](/images/windows-ec2-os-settings-comparison/18-run-command-after-change.png)

Run Commandでは、変更後の値である `2` を取得できました。

### EBSスナップショット

設定変更前に取得したスナップショットから復元したボリュームを使用し、再度レジストリ値を確認します。

![設定変更後のオフライン調査](/images/windows-ec2-os-settings-comparison/19-offline-registry-after-change.png)

取得結果は `1` のままです。

元のOS上で設定を変更しても、過去に取得したスナップショットには反映されません。

### Inventoryの再収集後

最後に、State Managerの関連付けを手動で実行します。

```bash
aws ssm start-associations-once \
  --association-ids "$ASSOCIATION_ID" \
  --region ap-northeast-1
```

関連付けの実行が完了し、Inventoryの取得結果が更新されたことを確認します。

![再収集後のInventory](/images/windows-ec2-os-settings-comparison/20-inventory-after-refresh.png)

再収集後は、変更後の値である `2` を取得できました。

## 検証結果

### 設定変更前後の取得結果

今回の実測結果を整理します。

| 取得方法 | 設定変更前 | 設定変更後 | Inventory再収集後 |
| --- | --- | --- | --- |
| Run Command | 1 | 2 | ― |
| Inventory | 1 | 1 | 2 |
| EBSスナップショット | 1 | 1 | ― |

※「―」はそのタイミングで再測定していないことを示します。

同じOSの設定を調査していても、取得方法によって異なる結果が返りました。

それぞれが異なる時点の情報を参照しているためです。

```mermaid
sequenceDiagram
    participant O as 対象OS
    participant I as Inventory
    participant S as Snapshot

    Note over O,S: 初期値：1
    O->>I: 値1を収集
    O->>S: 値1を保存

    Note over O: 設定値を2に変更
    Note over I,S: 値1を保持

    O->>I: 再収集により値2へ更新
    Note over S: 値1を保持
```

### 調査項目別の取得結果

設定変更前の実測結果は以下のとおりです。

| 調査項目 | Run Command | Inventory | EBSスナップショット |
| --- | --- | --- | --- |
| RDP設定 | 0（接続を禁止しない） | 未取得 | 0（接続を禁止しない） |
| NLA設定 | 1（NLAを要求） | 1（NLAを要求） | 1（NLAを要求） |
| NTPサーバ | 169.254.169.123,0x9 | 169.254.169.123,0x9 | 169.254.169.123,0x9 |
| 時刻同期方式 | NTP | NTP | NTP |
| Windows Time起動設定 | 2（自動起動） | 2（自動起動） | 2（自動起動） |
| SampleValue | 1 | 1 | 1 |
| OS情報 | Windows Server 2022 | AMI名 | Windows Server 2022 |
| サービスの稼働状態 | 取得 | 今回未確認 | 現在の状態は取得不可 |
| 時刻同期状態 | 取得 | 今回未確認 | 現在の状態は取得不可 |
| リッスンポート | 取得 | 今回未確認 | 現在の状態は取得不可 |
| ローカルユーザー | 取得 | 今回未確認 | 今回未確認 |

※ 今回の検証で取得した情報を整理したものであり、各機能の取得可能な情報を網羅したものではありません。

### 3つの方法の比較

| 比較項目 | Run Command | Inventory | EBSスナップショット |
| --- | --- | --- | --- |
| 情報の鮮度 | コマンド実行時 | 最終収集時 | スナップショット取得時 |
| 対象EC2停止時 | 新規取得不可 | 収集済み情報を参照可能 | ディスク上の情報を参照可能 |
| 対象OSでの調査コマンド | 必要 | 個別の調査コマンドは不要 | 不要 |
| 対象OSのSSM Agent | 必要 | 必要 | 不要 |
| 取得範囲 | コマンドで取得できる情報 | 対応する収集項目 | ディスク上に保存された情報 |
| 主な制約 | 実行権限・SSM接続 | 収集範囲・更新間隔 | 分析環境・ディスクの整合性 |

## 考察

## 考察

### 取得した設定値はいつの情報か

今回の検証では、OS上の設定を変更した後も、InventoryやEBSスナップショットからは変更前の値が取得されました。

例えば、OS設計書に定義された期待値が `1` の場合、Inventoryの収集結果だけで判定すると、実際の設定が `2` に変更されていても、設計書どおりと判断してしまう可能性があります。

OS設定確認を自動化する際は、取得した値だけでなく、情報の収集時刻や更新状況も考慮する必要があります。

### 設定値と実際の稼働状態

レジストリに保存されているサービスの起動設定と、現在サービスが稼働しているかどうかは別の情報です。

例えば、Windows Timeサービスの起動設定が自動になっていても、正常に時刻同期できているとは限りません。

Run Commandでは実行時の状態まで確認できますが、EBSスナップショットでは現在の稼働状態を直接確認することはできません。

設計書に基づく設定確認なのか、現在の稼働状態の調査なのかによって、取得方法を使い分ける必要があると感じました。

| 確認したい内容 | 適した方法 |
| --- | --- |
| 現在の設定や稼働状態 | Run Command |
| あらかじめ決めた設定項目の定期確認 | Inventory |
| 停止中のEC2や過去の設定 | EBSスナップショット |

既存環境で定期的な設定確認を行うのであれば、まずはInventoryで取得できる情報を活用し、最新の状態や収集対象外の情報が必要な場合にRun Commandを使用する方法も考えられます。

また、障害などにより対象EC2を起動できない場合には、EBSスナップショットを利用したオフライン調査も選択肢の一つになりそうです。

## まとめ

今回は、SSM Run Command、SSM Inventory、EBSスナップショットを利用して、Windows EC2の内部設定を確認してみました。

## まとめ

今回は、SSM Run Command、SSM Inventory、EBSスナップショットを利用して、Windows EC2のOS内部設定を確認しました。

Run Commandでは実行時の設定や稼働状態、Inventoryでは定期的に収集された設定情報、EBSスナップショットでは取得時点のディスク上の設定情報を確認できました。

また、対象EC2が停止している状態でも、スナップショットを利用することでOS内部の設定を確認できました。

本記事が、EC2のOS内部設定の確認方法を検討されている方の参考になれば幸いです。

## 参考資料

- [AWS Systems Manager Run Command](https://docs.aws.amazon.com/ja_jp/systems-manager/latest/userguide/run-command.html)
- [AWS Systems Manager Inventory](https://docs.aws.amazon.com/ja_jp/systems-manager/latest/userguide/systems-manager-inventory.html)
- [ファイルおよびWindowsレジストリインベントリの操作](https://docs.aws.amazon.com/ja_jp/systems-manager/latest/userguide/inventory-file-and-registry.html)
- [ListInventoryEntries - AWS Systems Manager API Reference](https://docs.aws.amazon.com/systems-manager/latest/APIReference/API_ListInventoryEntries.html)
- [Amazon EBSスナップショットの作成](https://docs.aws.amazon.com/ja_jp/ebs/latest/userguide/ebs-creating-snapshot.html)
- [Amazon EBSボリュームの作成](https://docs.aws.amazon.com/ja_jp/ebs/latest/userguide/ebs-creating-volume.html)
- [EC2Launch v2を使用したWindows管理者パスワードのリセット](https://docs.aws.amazon.com/ja_jp/AWSEC2/latest/UserGuide/ResettingAdminPassword_EC2Launchv2.html)
- [Set-Disk - Microsoft Learn](https://learn.microsoft.com/ja-jp/powershell/module/storage/set-disk)
- [reg load - Microsoft Learn](https://learn.microsoft.com/ja-jp/windows-server/administration/windows-commands/reg-load)
- [reg unload - Microsoft Learn](https://learn.microsoft.com/ja-jp/windows-server/administration/windows-commands/reg-unload)