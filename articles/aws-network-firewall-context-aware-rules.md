---
title: "IPアドレスが変わっても通信制御は維持できる？AWS Network FirewallのContext-aware Rulesを検証する"
emoji: "🛡️"
type: "tech"
topics:
  - aws
  - networkfirewall
  - security
  - network
  - transitgateway
published: false
date: "2026-11-29"
---

## はじめに

AWS上では、EC2インスタンスの再作成やAuto Scalingなどによって、ワークロードのIPアドレスが変わることがあります。

特定のIPアドレスを条件に通信を制御している場合、IPアドレスの変更に合わせてルールの更新が必要になることもあります。

2026年11月24日、AWS Network FirewallにContext-aware Rules（コンテキスト対応ルール）が発表されました。

https://aws.amazon.com/jp/blogs/news/introducing-context-aware-rules-for-aws-network-firewall/

この機能では、IPアドレスだけでなく、Security GroupなどのAWSリソースを条件として通信を制御できます。

今回は、以下の2つのパターンで、その挙動を検証してみました。

- Security Groupはそのままで、IPアドレスを変更する
- IPアドレスはそのままで、Security Groupを変更する

なお、今回は送信元のSecurity Groupを条件とした通信制御を検証します。

## 本記事の対象者

- AWS Network FirewallとTransit Gatewayを使った通信制御を設計・運用している方
- EC2の再作成やAuto Scalingに伴うIPアドレスベースのルール更新を減らしたい方
- Security Groupを条件とするContext-aware Rulesの動作と、ログでの確認方法を知りたい方

## 1. Context-aware Rulesとは？

例えば、本番環境のEC2から特定のサービスへの通信を禁止したいとします。

- IPアドレスベース：`10.10.1.10` からの通信を拒否
- Context-aware Rules：`ProdSG` が関連付けられたリソースからの通信を拒否

EC2のIPアドレスが変わっても、同じSecurity Groupが関連付けられていれば、コンテキストの反映後は同じルールで通信を制御できます。イメージは下図の通りです。

![IP-based RulesとContext-aware Rulesの比較](/images/network-firewall-context-aware/rule-comparison.png)

Context-aware Rulesでは、VPC、Subnet、Security Group、Transit Gateway Attachmentを条件として利用できます。

また、IPアドレスやポート番号などの従来の条件と組み合わせて利用することもできます。

### Context-aware Rulesの仕組み

| 要素 | 役割 |
| --- | --- |
| Context Store | AWSリソースの情報を管理する |
| Context Set | ルールで参照するリソースを定義する |
| Transit Gateway | トラフィックに送信元リソースのコンテキストを付与する |
| Network Firewall | コンテキストとルールを照合し、通信を制御する |

:::message
Security Groupの通信ルールをNetwork Firewallに取り込む機能ではありません。リソースに関連付けられたSecurity GroupのIDを、Network Firewallのマッチ条件として利用する機能です。
:::

なお、本機能を利用するには、Transit Gatewayに直接アタッチされたNetwork Firewallが必要です。

## 2. 検証環境

今回は、Transit Gatewayに直接アタッチされたAWS Network Firewallを利用し、2つのVPC間の通信を検査します。

![検証環境の構成図](/images/network-firewall-context-aware/00-architecture.png)

Client EC2からServer EC2へのHTTP通信（TCP 8080）を行います。

通信が許可される場合、以下の経路を通ってServer EC2に到達します。

```text
Client EC2
  → Transit Gateway
  → Network Firewall（通信の検査）
  → Transit Gateway
  → Server EC2
```

Network Firewallで通信を検査し、その結果をCloudWatch Logsで確認します。

また、Context-aware Rulesの検証では、AWS Network ManagerのContext StoreをTransit Gatewayに関連付け、Security Groupの情報をルールのマッチ条件として利用します。

今回の検証では、以下の2つの条件を変更します。

- Client EC2のIPアドレス
- Client EC2に関連付けるSecurity Group

ProdSGとDevSGには同じ通信ルールを設定しています。これにより、Security Group自体の通信ルールではなく、Security Groupの関連付けによるNetwork Firewallの挙動の違いを確認します。

:::details 検証環境の構築

検証環境は、以下の2つのCloudFormationテンプレートを使用して構築しました。

| ファイル | 内容 |
| --- | --- |
| network.yaml | VPC、Transit Gateway、Network Firewall、Server EC2など |
| client.yaml | 通信確認用のClient EC2 |

Client EC2を別のスタックにすることで、IPアドレスを変更する際にNetwork FirewallやTransit Gatewayを再作成する必要がありません。

また、検証費用を抑えるため、東京リージョンの単一AZで環境を構築しました。

![Network Firewallの作成結果](/images/network-firewall-context-aware/02-firewall-details.png)

![Transit Gatewayのアタッチメント](/images/network-firewall-context-aware/03-tgw-attachments.png)

:::

### 事前確認

今回の検証では、拒否ルールに該当しないHTTP通信が許可されるようにFirewall Policyを設定しています。

検証開始時点では、Client EC2のIPアドレスを `10.10.1.10` とし、Security GroupにはProdSGを関連付けています。通信を拒否するルールを設定する前に、正常に通信できることを確認します。

![正常通信時のFirewall Logs](/images/network-firewall-context-aware/05-baseline-firewall-log.png)

Network Firewallのログでは、`10.10.1.10` から `10.20.1.10:8080` への通信が `allowed` となっています。Client EC2からのHTTP通信も成功しました。

以降の検証では、HTTP通信が成功した場合をPASS、失敗した場合をFAILとして記録します。

## 3. 検証①：IPアドレスが変わるとどうなる？

### IPアドレスベースのルール

まず、送信元IPアドレスを条件として通信を拒否するルールを設定します。

```text
drop tcp 10.10.1.10/32 any -> 10.20.1.10 8080 (msg:"LAB_IP_DROP"; sid:1002; rev:1;)
```

Client EC2のシステムログを確認すると、通信結果がPASSからFAILに変わりました。

![IPベースのルール適用後の通信結果](/images/network-firewall-context-aware/07-ip-based-pass-to-fail.png)

Network FirewallのAlert Logsでも、`LAB_IP_DROP` にマッチした通信が `blocked` となっていることを確認できました。

![IPベースのルールによる通信拒否](/images/network-firewall-context-aware/08-ip-based-firewall-drop.png)

次に、EC2を再作成し、IPアドレスを `10.10.1.20` に変更します。Security Groupとファイアウォールルールは変更しません。

![IPアドレス変更後の通信結果](/images/network-firewall-context-aware/09-ip-based-new-ip-pass.png)

通信が成功するようになりました。

今回のルールでは `10.10.1.10/32` を拒否対象としているため、変更後のIPアドレスはルールにマッチしません。

### Context-aware Rules

続いて、IPアドレスベースのルールを、Security Groupを送信元の条件としたルールに変更します。

**Context Storeの設定**

AWS Network ManagerでGlobal Networkを作成し、Transit Gatewayを登録します。その後、Context Storeを作成してTransit Gatewayと関連付けます。

![Context Storeの設定](/images/network-firewall-context-aware/10-context-store.png)

**Context Setとルールの設定**

Network Firewallのルールグループで、ProdSGを参照するContext Setを設定します。変数名は `PROD_RESOURCES` としました。

```text
drop tcp $PROD_RESOURCES any -> 10.20.1.10 8080 (msg:"LAB_CONTEXT_DROP"; sid:1003; rev:1;)
```

![Context SetとFirewall Rule](/images/network-firewall-context-aware/11-context-aware-rule.png)

ルールの適用後、Network Firewall側でコンテキストストアの状態が「完全解決済み」になっていることを確認します。

![Context Storeの状態](/images/network-firewall-context-aware/12-context-fully-resolved.png)

従来のIPアドレスベースのルールとの違いは、送信元のマッチ条件です。

| ルール | 送信元の条件 |
| --- | --- |
| IP-based | `10.10.1.10/32` |
| Context-aware | `$PROD_RESOURCES` |

**通信結果の確認**

現在のClient EC2のIPアドレスは `10.10.1.20` です。Security GroupにはProdSGが関連付けられています。

ルールの変更後、通信結果がPASSからFAILに変わりました。

![Context-aware Rule適用後の通信結果](/images/network-firewall-context-aware/13-context-pass-to-fail.png)

さらに、Network FirewallのAlert Logsを確認します。

![Context-aware Ruleによる通信拒否](/images/network-firewall-context-aware/14-context-firewall-drop.png)

| フィールド | 値 |
| --- | --- |
| event.src_ip | 10.10.1.20 |
| event.alert.signature | LAB_CONTEXT_DROP |
| event.alert.action | blocked |
| event.context.matched.0 | ProdSGのID |

Alert Logsの `event.context.matched` には、ルールにマッチしたContext IDが記録されます。

今回のログでは、`event.context.matched.0` にContext Setで指定したSecurity GroupのIDが記録されていました。

送信元のSecurity Groupのコンテキストがルールにマッチし、通信が拒否されたことをログから確認できます。

### 再度IPアドレスを変更する

Context-aware Ruleを変更せず、Client EC2を再作成してIPアドレスを `10.10.1.10` に戻します。Security GroupはProdSGのままとします。

Client EC2からのHTTP通信は引き続き失敗しました。

Network FirewallのAlert Logsを確認すると、2つの異なるIPアドレスからの通信が、同じルールによって拒否されていました。

![異なるIPアドレスに対する通信制御](/images/network-firewall-context-aware/16-context-ip-comparison.png)

### 検証結果

| ルール | IPアドレスの変更 | 変更前 | 変更後 |
| --- | --- | --- | --- |
| IP-based | 10.10.1.10 → 10.10.1.20 | FAIL | PASS |
| Context-aware | 10.10.1.20 → 10.10.1.10 | FAIL | FAIL |

Context-aware Rulesでは、EC2のIPアドレスが変わっても、同じSecurity Groupを関連付けておくことで、ファイアウォールルールを更新することなく通信を拒否できました。

## 4. 検証②：Security Groupを変更するとどうなる？

今度はIPアドレスを変更せずに、Security Groupの関連付けだけを変更します。EC2、ENI、IPアドレス、ファイアウォールルールは変更しません。

### ProdSGからDevSGに変更する

Client EC2のSecurity GroupをProdSGからDevSGに変更します。

![DevSGへの変更](/images/network-firewall-context-aware/17-dev-sg.png)

IPアドレスは `10.10.1.10` のままです。

![Security Group変更後の通信結果](/images/network-firewall-context-aware/18-sg-change-fail-to-pass.png)

通信結果がFAILからPASSに変わりました。

ProdSGが関連付けられていないため、拒否ルールの対象から外れたと考えられます。

### ProdSGとDevSGの両方を関連付ける

続いて、DevSGが関連付けられた状態でProdSGを追加します。

![複数のSecurity Groupの関連付け](/images/network-firewall-context-aware/19-multiple-sg.png)

![複数のSecurity Groupを関連付けた場合の通信結果](/images/network-firewall-context-aware/20-multiple-sg-drop.png)

通信結果は再びFAILになりました。

今回のルールでは、複数のSecurity Groupが関連付けられていても、ProdSGが含まれていればマッチ条件を満たすと考えられます。

最後にProdSGのみの状態に戻したところ、引き続き通信は失敗しました。

:::details ProdSGのみの状態に戻した結果

![ProdSGのみの関連付け](/images/network-firewall-context-aware/21-prod-sg.png)

![ProdSGに戻した後の通信結果](/images/network-firewall-context-aware/22-prod-sg-drop.png)

:::

### 検証結果

| Security Group | IPアドレス | 通信結果 |
| --- | --- | --- |
| ProdSG | 10.10.1.10 | FAIL |
| DevSG | 10.10.1.10 | PASS |
| ProdSG + DevSG | 10.10.1.10 | FAIL |
| ProdSG（復元後） | 10.10.1.10 | FAIL |

同じEC2、同じIPアドレスであっても、Security Groupの関連付けによって通信結果が変わることを確認できました。

なお、検証②ではHTTP通信の結果を基に評価しており、各変更パターンにおけるAlert Logsの個別確認は行っていません。

## 5. 考察

### IPアドレスを追いかける運用を減らせる

今回の検証では、EC2を再作成してIPアドレスが変わっても、Context-aware Ruleを変更する必要はありませんでした。

Auto Scalingなど、ワークロードの増減や入れ替えが頻繁に発生する環境では、IPアドレスの変更に伴うルール更新を減らせると考えます。

一方で、固定されたCIDRやAWS外部の通信先など、従来のIPアドレスベースのルールが適しているケースもあります。

環境や制御対象に応じて使い分けることが重要です。

### Security Groupの関連付けも重要になる

今回の検証で特に興味深かったのは、Security Groupの関連付けを変更しただけで、通信結果が変わった点です。

例えば、本番環境のEC2に関連付けるべきSecurity Groupが誤って変更された場合、意図した拒否ルールの対象から外れる可能性があります。

そのため、ファイアウォールルールの管理に加えて、以下の点も考慮する必要があると感じました。

- IAMによるSecurity Groupの関連付け変更権限の管理
- CloudTrailによる変更操作の監査
- AWS Configなどによるリソース構成の監視

IPアドレスの管理負担を減らせる一方で、リソースとSecurity Groupの関連付けを適切に管理することが、より重要になります。

:::message
今回の検証では、ルールやSecurity Groupを変更してから通信結果が変わるまでに時間差が見られました。

設定変更直後に通信制御が反映されるとは限らないため、同期状態だけでなく、実際の通信結果やログも確認することが重要です。

なお、今回は設定変更から反映完了までの正確な所要時間を測定することを目的としていません。
:::

## まとめ

今回の検証では、以下のことを確認できました。

- IPアドレスが変わっても、同じSecurity Groupが関連付けられていれば、コンテキストの反映後はルールを更新せずに通信を制御できる
- IPアドレスが変わらなくても、Security Groupの関連付けによって通信結果が変わる
- Network FirewallのAlert Logsから、ルールにマッチしたSecurity Groupの情報を確認できる

Context-aware Rulesは、動的に変化するワークロードに対する通信制御の新しい選択肢になると考えます。

IPアドレスだけでなく、リソースの関連付けを含めて通信制御を設計することの重要性を、今回の検証を通して実感しました。

本記事が、AWS上の通信制御を検討する際の参考になれば幸いです。

## 参考資料

- [AWS Network Firewallのコンテキスト対応ルールのご紹介：IPアドレスではなくAWSリソースに基づくトラフィック照合](https://aws.amazon.com/jp/blogs/news/introducing-context-aware-rules-for-aws-network-firewall/)
- [AWS Network Firewallのコンテキスト対応ルール](https://docs.aws.amazon.com/ja_jp/network-firewall/latest/developerguide/context-aware-rules.html)
- [コンテキスト対応ルールの利用開始手順](https://docs.aws.amazon.com/ja_jp/network-firewall/latest/developerguide/context-aware-rules-getting-started.html)