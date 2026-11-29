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

Context-aware Rulesでは、VPC、Subnet、Security Group、Transit Gateway Attachmentを条件として利用できます。IPアドレスやポート番号などの従来の条件と組み合わせて利用することもできます。

### どのような仕組みなのか？

| 要素 | 役割 |
| --- | --- |
| Context Store | AWSリソースの情報を管理する |
| Context Set | ルールで参照するリソースを定義する |
| Transit Gateway | トラフィックにリソースのコンテキストを付与する |
| Network Firewall | コンテキストとルールを照合し、通信を制御する |

:::message
Security Groupの通信ルールをNetwork Firewallに取り込む機能ではありません。リソースに関連付けられたSecurity GroupのIDを、Network Firewallのマッチ条件として利用する機能です。
:::

なお、本機能を利用するには、Transit Gatewayに直接アタッチされたNetwork Firewallが必要です。

## 2. 検証環境

今回は、Transit Gatewayに直接アタッチされたAWS Network Firewallを利用し、2つのVPC間の通信を検査します。

![検証環境の構成図](/images/network-firewall-context-aware/00-architecture.png)

Client EC2からServer EC2へのHTTP通信（TCP 8080）は、以下の経路を通ります。

```text
Client EC2 → Transit Gateway → Network Firewall → Transit Gateway → Server EC2
```

Network Firewallで通信を検査し、検査結果をCloudWatch Logsで確認します。

また、AWS Network ManagerのContext StoreをTransit Gatewayに関連付けることで、
Security Groupの情報をルールのマッチ条件として利用します。

今回の検証では、以下の2つの条件を変更します。

- Client EC2のIPアドレス
- Client EC2に関連付けるSecurity Group

ProdSGとDevSGには同じ通信ルールを設定し、Security Groupの関連付けによるNetwork Firewallの挙動の違いを確認します。

:::details 検証環境の構築

検証環境は2つのCloudFormationテンプレートを使用して構築しました。

| ファイル | 内容 |
| --- | --- |
| network.yaml | VPC、Transit Gateway、Network Firewall、Server EC2など |
| client.yaml | 通信確認用のClient EC2 |

Client EC2を別のスタックにすることで、IPアドレスを変更する際にNetwork FirewallやTransit Gatewayを再作成する必要がありません。

![CloudFormationの作成結果](/images/network-firewall-context-aware/01-stack-create-complete.png)

![Network Firewallの作成結果](/images/network-firewall-context-aware/02-firewall-details.png)

![Transit Gatewayのアタッチメント](/images/network-firewall-context-aware/03-tgw-attachments.png)

:::

### 事前確認

通信を拒否するルールを設定する前に、正常に通信できることを確認します。

![正常通信時のFirewall Logs](/images/network-firewall-context-aware/05-baseline-firewall-log.png)

Network Firewallのログでは、`10.10.1.10` から `10.20.1.10:8080` への通信が `allowed` となっています。Client EC2からのHTTP通信も正常に成功しました。

:::details Client EC2のシステムログ
![Baselineの通信結果](/images/network-firewall-context-aware/04-baseline-pass.png)
:::

## 3. 検証①：IPアドレスが変わるとどうなる？

### IPアドレスベースのルール

まず、送信元IPアドレスを条件として通信を拒否するルールを設定します。

```text
drop tcp 10.10.1.10/32 any -> 10.20.1.10 8080 (msg:"LAB_IP_DROP"; sid:1002; rev:1;)
```

Client EC2のシステムログを確認すると、通信結果がPASSからFAILに変わりました。

![IPベースのルール適用後の通信結果](/images/network-firewall-context-aware/07-ip-based-pass-to-fail.png)

Firewall Logsでも、`LAB_IP_DROP` にマッチした通信が `blocked` となっていることを確認できました。

![IPベースのルールによる通信拒否](/images/network-firewall-context-aware/08-ip-based-firewall-drop.png)

次に、EC2を再作成し、IPアドレスを `10.10.1.20` に変更します。Security GroupとFirewall Ruleは変更しません。

![IPアドレス変更後の通信結果](/images/network-firewall-context-aware/09-ip-based-new-ip-pass.png)

通信が成功するようになりました。今回のルールでは `10.10.1.10/32` を拒否対象としているため、変更後のIPアドレスはルールにマッチしません。

### Context-aware Rules

続いて、IPアドレスではなく、Security Groupを条件としたルールに変更します。

:::details Context Storeの設定

AWS Network ManagerでGlobal Networkを作成し、Transit Gatewayを登録します。その後、Context Storeを作成してTransit Gatewayと関連付けます。

![Context Storeの設定](/images/network-firewall-context-aware/10-context-store.png)

Network Firewall側でコンテキストストアの同期状態が「完全解決済み」になっていることを確認します。

![Context Storeの同期状態](/images/network-firewall-context-aware/12-context-fully-resolved.png)

:::

Network Firewallのルールグループで、ProdSGを参照するContext Setを設定します。変数名は `PROD_RESOURCES` としました。

```text
drop tcp $PROD_RESOURCES any -> 10.20.1.10 8080 (msg:"LAB_CONTEXT_DROP"; sid:1003; rev:1;)
```

![Context SetとFirewall Rule](/images/network-firewall-context-aware/11-context-aware-rule.png)

| ルール | 送信元の条件 |
| --- | --- |
| IP-based | `10.10.1.10/32` |
| Context-aware | `$PROD_RESOURCES` |

現在のClient EC2のIPアドレスは `10.10.1.20` です。ルールの変更後、通信結果がPASSからFAILに変わりました。

![Context-aware Rule適用後の通信結果](/images/network-firewall-context-aware/13-context-pass-to-fail.png)

さらに、Firewall Logsを確認します。

![Context-aware Ruleによる通信拒否](/images/network-firewall-context-aware/14-context-firewall-drop.png)

| フィールド | 値 |
| --- | --- |
| event.src_ip | 10.10.1.20 |
| event.alert.signature | LAB_CONTEXT_DROP |
| event.alert.action | blocked |
| event.context.matched.0 | ProdSGのID |

`event.context.matched.0` に、Context Setで指定したSecurity GroupのIDが記録されていました。Security Groupのコンテキストにマッチし、通信が拒否されたことをログから確認できます。

### 再度IPアドレスを変更する

Context-aware Ruleを変更せず、Client EC2を再作成してIPアドレスを `10.10.1.10` に戻します。Security Groupは引き続きProdSGとします。

Firewall Logsを確認すると、2つの異なるIPアドレスからの通信が、同じルールによって拒否されていました。

![異なるIPアドレスに対する通信制御](/images/network-firewall-context-aware/16-context-ip-comparison.png)

:::details IPアドレス変更後のシステムログ
![通信失敗の記録](/images/network-firewall-context-aware/15-context-new-ip-drop.png)
:::

### 検証結果

| ルール | IP変更前 | IP変更後 |
| --- | --- | --- |
| IP-based | 通信失敗 | 通信成功 |
| Context-aware | 通信失敗 | 通信失敗 |

Context-aware Rulesでは、EC2のIPアドレスが変わっても、Firewall Ruleを更新することなく通信を拒否できました。

## 4. 検証②：Security Groupを変更するとどうなる？

今度はIPアドレスを維持したまま、Security Groupだけを変更します。EC2、ENI、IPアドレス、Firewall Ruleは変更しません。

### ProdSGからDevSGに変更する

![DevSGへの変更](/images/network-firewall-context-aware/17-dev-sg.png)

IPアドレスは `10.10.1.10` のままです。

![Security Group変更後の通信結果](/images/network-firewall-context-aware/18-sg-change-fail-to-pass.png)

通信結果がFAILからPASSに変わりました。ProdSGが関連付けられていないため、拒否ルールの対象から外れたと考えられます。

### ProdSGとDevSGの両方を関連付ける

続いて、DevSGが関連付けられた状態でProdSGを追加します。

![複数のSecurity Groupの関連付け](/images/network-firewall-context-aware/19-multiple-sg.png)

![複数のSecurity Groupを関連付けた場合の通信結果](/images/network-firewall-context-aware/20-multiple-sg-drop.png)

通信結果は再びFAILになりました。今回のルールでは、複数のSecurity Groupが関連付けられていても、ProdSGが含まれていればマッチ条件を満たすと考えられます。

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
| ProdSG | 10.10.1.10 | FAIL |

同じEC2、同じIPアドレスであっても、Security Groupの関連付けによって通信結果が変わることを確認できました。

なお、ここでのPASSとFAILはHTTP通信の実測結果です。複数SGの設定時とProdSGへの復元時の個別の拒否ログについては、本記事では確認結果を示していません。

## 5. 考察

### IPアドレスを追いかける運用を減らせる

今回の検証では、EC2を再作成してIPアドレスが変わっても、Context-aware Ruleを変更する必要はありませんでした。

Auto Scalingなど、ワークロードの増減や入れ替えが頻繁に発生する環境では、IPアドレスの一覧を更新する運用を減らせると考えます。

一方で、固定されたCIDRやAWS外部の通信先など、従来のIPアドレスベースのルールが適しているケースもあります。環境や制御対象に応じて使い分けることが重要です。

### Security Groupの関連付けも重要になる

今回の検証で特に興味深かったのは、Security Groupを変更しただけで、通信結果が変わった点です。

例えば、本番環境のEC2に関連付けるべきSecurity Groupが誤って変更された場合、意図した拒否ルールの対象から外れる可能性があります。

そのため、Firewall Ruleの管理に加えて、以下の点も考慮する必要があると感じました。

- IAMによるSecurity Groupの関連付け変更権限の管理
- CloudTrailによる変更操作の監査
- AWS Configなどによるリソース構成の監視

IPアドレスの管理負担を減らせる一方で、リソースとSecurity Groupの関連付けを適切に管理することが、より重要になります。

:::message
今回の検証では、ルールやSecurity Groupを変更してから通信結果が変わるまでに時間差が見られました。設定変更直後に制御が反映されるとは限らないため、同期状態や実際の通信結果も確認する必要があります。
:::

## まとめ

今回の検証では、以下のことを確認できました。

- IPアドレスが変わっても、同じSecurity Groupを条件とした通信制御を維持できる
- IPアドレスが変わらなくても、Security Groupの関連付けによって通信結果が変わる
- Firewall Logsから、マッチしたSecurity Groupの情報を確認できる

Context-aware Rulesは、動的に変化するワークロードに対する通信制御の新しい選択肢になると考えます。

IPアドレスだけでなく、リソースの関連付けを含めて通信制御を設計することの重要性を、今回の検証を通して実感しました。

本記事が、AWS上の通信制御を検討する際の参考になれば幸いです。

## 参考資料

- [AWS Network Firewallのコンテキスト対応ルールのご紹介：IPアドレスではなくAWSリソースに基づくトラフィック照合](https://aws.amazon.com/jp/blogs/news/introducing-context-aware-rules-for-aws-network-firewall/)
- [AWS Network Firewallのコンテキスト対応ルール](https://docs.aws.amazon.com/ja_jp/network-firewall/latest/developerguide/context-aware-rules.html)
- [コンテキスト対応ルールの利用開始手順](https://docs.aws.amazon.com/ja_jp/network-firewall/latest/developerguide/context-aware-rules-getting-started.html)
