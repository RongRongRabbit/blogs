# Context-aware Rules：IP変更とSG変更の比較

## 学習目標

- IPアドレスとリソースIDによる条件の違いを観察する。
- コンテキストにマッチした拒否をログで確認する。

## 検証範囲

既存の実験資料を公開用に整理したものです。このフォルダーからのAWS再デプロイは未実施です。以下の期待結果は参加者自身のログで確認してください。

関連：[検証記事](../../articles/aws-network-firewall-context-aware-rules.md)

## 実施手順

リポジトリルートから `cd HandsonLab/network-firewall-context-aware` で移動して開始します。

### 1. 前提と基本環境

AWS CLI v2、Python 3、専用アカウントを用意します。Network Firewall、Transit Gateway、EC2、ログの料金が発生します。特にFirewall EndpointやTransit Gatewayは実験を中断していても利用料金が発生するため、使い終わったら当日中に削除・確認してください。東京の単一AZの実験です。`Az`（例：ap-northeast-1a）と対応する`AzId`は自分のアカウントで確認します。

```bash
export AWS_DEFAULT_REGION=ap-northeast-1
aws sts get-caller-identity
aws ec2 describe-availability-zones --query 'AvailabilityZones[].{Name:ZoneName,Id:ZoneId}' --output table
```

CloudFormationコンソールで`network.yaml`を新規スタックとして作成し、Az/AzIdを指定します。名前付きIAMロール作成の確認が必要です。固定名`NetworkFirewallContextStoreReadOnly`が既にある場合は上書きせず確認します。既存ロールを使う`CreateContextRole=no`は必要な信頼・権限を確認できる場合のみ選びます。

OutputsのClientSubnet、ProdSG、DevSG、TGW、TGWArn、FirewallArn、RuleGroupArn、AlertLogを記録します。次に`client.yaml`を別スタックで作り、SubnetIdとProdSG、ClientIp=10.10.1.10を指定します。EC2システムログの`LAB_PROBE`でPASSを確認します。

### 2. IPベースの拒否

```bash
bash rule.sh ip '<今回のRuleGroupArn>'
```

システムログのFAILと、Alert Logsの`LAB_IP_DROP`・`blocked`を確認します。Clientスタックだけを削除し、同じSGでClientIp=10.10.1.20として再作成します。IPルールは変更せずPASSへ戻ることを確認します。ルール切替スクリプトはルールグループ全体を置換するため、今回の専用グループだけに使用します。公開版はテンプレートで付けた `HandsonLab=network-firewall-context-aware` タグを確認し、不一致なら更新を拒否します。タグだけで所有を保証できるわけではないため、必ず今回のスタックOutputsのARNも照合してください。既存グループにタグを付けて制限を回避しないでください。

### 3. Context StoreとSGベースの拒否

Network ManagerでGlobal Networkを作成して今回のTransit Gatewayを登録し、Context Storeを作成・関連付けます。Network Firewallにも今回のContext Storeを関連付けます。画面の手順は[公式セットアップ](https://docs.aws.amazon.com/network-firewall/latest/developerguide/context-aware-rules-getting-started.html)を参照し、Context Storeの同期状態を確認します。この手動設定はCloudFormationテンプレートの管理外です。

```bash
bash rule.sh context '<今回のRuleGroupArn>' '<ProdSGのID>'
```

同期状態がFULLY_RESOLVEDになった後、HTTP結果とAlert Logsの`LAB_CONTEXT_DROP`、`event.context.matched`を確認します。Clientを再作成してIPを10.10.1.10に戻し、SGとルールを変えずに拒否を確認します。

### 4. 同じIPのままSGを変更

EC2のネットワークインターフェイスでProdSGからDevSGへ変更し、次に両方、最後にProdSGだけに戻します。新規curlの結果とログをそれぞれ記録します。

期待結果はProdSG=FAIL、DevSG=PASS、両方=FAILです。両SGの通信ルールは同じです。これはSG自身の通信ルールをNFWへ取り込む機能ではありません。拒否ルールに該当しない通信は本実験のPolicyで許可されます。反映は即時とは限らず、既存長接続の動作はこの実験の対象外です。

## 結果の記録

[WORKSHEET.md](WORKSHEET.md)を必要に応じてローカルへコピーし、結果を記録してください。既存の記録は上書きしません。

```bash
mkdir -p evidence
test -e evidence/worksheet.md || cp WORKSHEET.md evidence/worksheet.md
```

## 困ったとき・終了時

[TROUBLESHOOTING.md](TROUBLESHOOTING.md)と[CLEANUP.md](CLEANUP.md)を参照してください。
