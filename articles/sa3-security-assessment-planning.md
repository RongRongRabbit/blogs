---
title: "AWS Security Architect Agentを検証する ― SRA準拠チェックは「判定」から「実装計画」へ進化したのか"
emoji: "🛡️"
type: "tech"
topics:
  - aws
  - security
  - bedrock
  - mcp
  - kiro
published: true
date: "2026-12-20"
---

## はじめに

2026年12月、AWSから [Security Architect Agent for AWS（SA3）](https://aws.amazon.com/jp/blogs/news/introducing-security-architect-agent-for-aws-an-mcp-server-for-aws-sra-alignment/) が公開されました。

AWS SRA（Security Reference Architecture）に基づくセキュリティ評価に加え、評価結果をもとに実装計画の策定まで支援するMCP Serverです。

今回注目したのは、セキュリティ設定の不備を検出するだけでなく、実際の構成に応じた改善措置をどこまで具体化できるのかという点です。

例えば、Security Hub CSPMを有効化しても、セキュリティスタンダードが未登録であれば、評価結果はNGのままとなる場合があります。判定結果が変わらなくても、次に必要な対応は変わります。

今回は、実際にAWS環境の設定を変更しながら、SA3によるセキュリティ評価と実装計画の策定について検証しました。

## 本記事の対象者

- AWS環境のセキュリティ点検や構成管理に携わっている方
- AWS SRAに基づく評価・改善計画の策定に関心がある方
- MCPや生成AIを活用したセキュリティ運用の効率化を検討している方

## Security Architect Agent for AWS（SA3）とは

AWS SRAは、マルチアカウント環境におけるAWSセキュリティサービスの配置や連携方法を示すリファレンスアーキテクチャです。

SA3は、このAWS SRAに基づくセキュリティ評価と実装計画の策定を支援するオープンソースのMCP Serverです。KiroなどのMCP Clientから利用でき、IAMロールを通じてAWS環境の設定情報を取得します。

実装計画の文章やタスク構成を生成するのは、MCP Client側のモデルです。SA3は、AWS APIを利用した評価やガイダンスの検索、計画の検証・保存などのツールを提供します。

公式リポジトリでは、構成が2つのTierに分けられています。

| 機能 | Tier 1 | Tier 2 |
| --- | --- | --- |
| AWS環境のセキュリティ評価 | ○ | ○ |
| 評価結果の記録 | ○ | ○ |
| SRAガイダンスの検索 | × | ○ |
| SA3の保存ツールによる構造化された実装計画の保存 | × | ○ |
| Amazon Bedrock Knowledge Bases | 不要 | 必要 |

v1.0.0の評価対象は、AWS Organizations、AWS Config、AWS CloudTrail、Amazon GuardDuty、AWS Security Hubです。AWS SRAに記載されているすべてのサービスや設定が評価されるわけではありません。

https://github.com/awslabs/security-architect-agent

## 検証構成

今回はマルチアカウントのガバナンス自体ではなく、評価から実装計画を策定するまでの流れに着目するため、AWS Organizationsの管理アカウント1つで検証しました。

![SA3の単一アカウント検証構成](/images/sa3-security-assessment-planning/architecture.png)
*図1：SA3の検証構成。Tier 2ではKnowledge Baseを追加する。*

| 項目 | 検証条件 |
| --- | --- |
| AWSアカウント | 1アカウント（AWS Organizations管理アカウント） |
| リージョン | ap-northeast-1（東京） |
| SA3 | v1.0.0 |
| MCP Client | Kiro IDE |
| 計画生成モデル | 保存した検証記録からは特定できず |
| AWS認証 | AWS CLI ProfileからOperator Roleを引き受ける |
| 設定変更の対象 | AWS Security Hub CSPM |

本検証では、公式CloudFormationテンプレートを利用してOperator Roleを作成し、Tier 2でKnowledge Baseを追加しました。Knowledge BaseにはSRAのガイダンスを取り込みます。

:::message
本構成は検証用に簡略化したものです。Security Tooling AccountやLog Archive Accountを分離したAWS SRAの推奨マルチアカウント構成を検証するものではありません。
:::

## 検証1：Knowledge Baseなしでセキュリティ評価を行う

### 検証前の設定確認

まず、Security Hub CSPMが有効化されていないことをAWS CLIで確認します。

```bash
aws securityhub describe-hub --region ap-northeast-1
```

![Security Hub CSPMの有効化前のAWS CLI実行結果](/images/sa3-security-assessment-planning/02-securityhub-before.png)
*図2：Security Hub CSPMが未有効化であることをAWS CLIで確認。*

実行結果は `InvalidAccessException` で、アカウントがAWS Security Hub CSPMに登録されていない旨のメッセージが返されました。

この状態でTier 1のSA3をKiroから利用し、セキュリティ評価を実施します。

```text
SA3のMCPツールを使用して、現在のAWS環境をAWS SRAに照らして評価してください。
評価対象、チェックID、判定結果、判定根拠および評価できなかった項目を整理してください。
特に、Security Hub CSPMの有効化状況を確認してください。
AWS環境に対する設定変更は行わないでください。
```

### 評価結果

Security Hub関連の主な評価結果は以下のとおりです。

| チェックID | 確認内容 | 判定 | 重要度 |
| --- | --- | --- | --- |
| SRA-SECURITYHUB-01 | アカウントレベルのスタンダードが有効 | NG | HIGH |
| SRA-SECURITYHUB-03 | Security Hubの管理が委任管理者と一致 | NG | HIGH |
| SRA-SECURITYHUB-06 | 組織の委任管理者が設定済み | NG | HIGH |
| SRA-SECURITYHUB-14 | Security Hub V2が有効 | NG | MEDIUM |

SRA-SECURITYHUB-01の評価では、Security Hub CSPMが未有効化であることが検出されました。これは事前にAWS CLIで確認した状態と一致しています。

この段階ではKnowledge Baseを構成していませんが、AWS環境の設定情報を取得し、チェック項目ごとに判定できることを確認しました。

## 検証2：Knowledge Baseを追加して実装計画を策定する

### Knowledge Baseがない場合

Tier 1の評価結果をもとに、AWS SRAのガイダンスを根拠とした実装計画の作成・保存をKiroに指示しました。

しかし、Knowledge Base IDが未設定のため、以下の警告が出力されました。

![Knowledge Base未構成時の警告](/images/sa3-security-assessment-planning/07-tier1-plan-limitation.png)
*図3：Knowledge Base未構成時の機能制限。*

`SRA_KNOWLEDGE_BASE_ID` が未設定の場合、ガイダンスの検索や `sra_save_user_stories` による実装計画の保存は利用できません。

AIモデルが文章として改善案を回答できることと、SA3の保存ツールでガイダンスを根拠とした構造化された実装計画を検証・保存できることは、区別して考える必要があります。

### Knowledge Baseがある場合

続いて、公式テンプレートでAmazon Bedrock Knowledge Basesを構築し、SRAのガイダンスを取り込んだうえで、SA3のMCP設定を更新しました。

以下のように実装計画を作成するよう指示します。

```text
現在のセキュリティ評価結果とAWS SRAのガイダンスに基づいて、正式な実装計画を作成してください。
各改善項目のチェックID、優先順位、依存関係、受け入れ条件、完了確認方法および根拠を明示してください。
AWSリソースの設定変更は行わず、実装計画の保存のみを行ってください。
```

今回は、29件の指摘事項に対して6つのEpic、13のUser Storyからなる計画が生成されました。ドライランで計画の内容を確認し、保存を承認した結果、`.sra/user-stories.json` が作成されました。

![実装計画の保存結果](/images/sa3-security-assessment-planning/09-tier2-implementation-plan.png)
*図4：Knowledge Base構成後の実装計画の保存結果（抜粋）。*

生成されたJSONには、単なる改善タスクの一覧だけでなく、以下のような情報が含まれていました。

| フィールド | 内容 |
| --- | --- |
| `priority` | タスクの優先順位 |
| `acceptance_criteria` | 改善後に満たすべき条件 |
| `definition_of_done` | 完了を判断するための条件 |
| `dependencies` | 他のタスクへの依存関係 |
| `prescribed_remediation` | 評価時に記録された改善措置 |
| `source` | 対応するSRAチェックIDなどの根拠 |

先ほどの評価で検出されたSecurity Hub関連の指摘事項のうち、SRA-SECURITYHUB-01、03、06は、1つのUser Story（US-05-01）にまとめられました。

以下は、生成された実装計画の一部です（一部簡略化・匿名化しています）。

```json
{
  "story_id": "US-05-01",
  "title": "Security Hub CSPM の有効化と委任管理者の設定（組織管理）",
  "priority": "P0",
  "acceptance_criteria": [
    {
      "given": "Security Hub CSPM が未有効化の状態",
      "when": "Security Hub CSPM を有効化し、委任管理者を設定する",
      "then": "Security Hub CSPM の有効化と委任管理者の登録を確認できる"
    }
  ],
  "definition_of_done": [
    "aws securityhub describe-hub で HubArn が返ることを確認",
    "aws securityhub get-administrator-account で管理者アカウントを確認",
    "aws organizations list-delegated-administrators --service-principal securityhub.amazonaws.com で確認"
  ],
  "dependencies": [
    "US-01-01: Security OU の作成",
    "US-02-01: Config レコーダーの再起動",
    "Security Tooling アカウントの作成"
  ],
  "source": [
    "SRA-SECURITYHUB-01",
    "SRA-SECURITYHUB-03",
    "SRA-SECURITYHUB-06"
  ]
}
```

関連する複数の指摘事項を1つのタスクにまとめ、受け入れ条件、完了確認方法、他のタスクとの依存関係までを構造化した実装計画として保存できることを確認しました。

一方、今回の検証環境は1アカウント構成であるため、委任管理者の設定など、複数アカウント構成を前提とする改善措置については、実際の環境に合わせた見直しが必要です。

なお、ここでの承認は実装計画の保存に対するものであり、AWSリソースの変更を承認・実行するものではありません。

## 検証3：設定変更後の評価結果と改善措置を比較する

### Security Hub CSPMを有効化する

次に、AWS環境の設定が変化した場合に、SA3の評価結果がどのように変わるかを確認します。

今回は、Security Hub CSPM本体のみをCloudFormationで有効化し、セキュリティスタンダードの登録は行いませんでした。変更前後の設定情報をAWS APIから取得し、検証用スクリプトで比較します。

![AWS APIで取得した設定情報の差分](/images/sa3-security-assessment-planning/11-aws-configuration-diff.png)
*図5：Security Hub CSPMの有効化前後の設定差分。*

`NOT_SUBSCRIBED` から `ENABLED` に変化したことを確認できました。

この結果はAWS APIから取得した設定情報の差分であり、SRA準拠の判定結果ではありません。

### 再評価の結果

前回の評価結果と実装計画を保存したうえで、同じAWS環境を再評価し、変更前後の評価結果と改善措置の差分をMarkdownで出力しました。

![Security Hub CSPM有効化後の再評価結果](/images/sa3-security-assessment-planning/12-reassessment-result.png)
*図6：判定結果とcurrent_stateの変化。*

今回、特に着目したのは以下の2項目です。

| チェックID | 変更前 | 変更後 |
| --- | --- | --- |
| SRA-SECURITYHUB-01 | NG | NG |
| SRA-SECURITYHUB-12 | 評価不可 | NG（HIGH） |

**SRA-SECURITYHUB-01** は、変更前後で判定がNGのままでした。ただし、`current_state`（現在の設定状態）は変化しています。

| | 変更前 | 変更後 |
| --- | --- | --- |
| Security Hub CSPM | 未有効化 | 有効化済み |
| セキュリティスタンダード | 評価できない状態 | 登録済みスタンダードなし |
| 必要な改善措置 | Hubの有効化、スタンダードの設定 | スタンダードの設定など |

一方、**SRA-SECURITYHUB-12** は、Security Hub CSPMが有効化されたことで評価可能になり、AI Security Best Practicesスタンダードが未登録であることが新たに検出されました。

有効化という改善を実施したにもかかわらず、NGの件数は29件から30件に増えました。これは新たな設定不備を作ったことを意味するのではなく、これまで評価できなかった項目の設定状態を確認できるようになった結果です。

### 実装計画の差分を確認する

再評価結果をもとに、初回の実装計画に含まれていた `US-05-01`（Security Hub CSPMの有効化と委任管理者の設定）の見直し内容を確認しました。

| 改善対象 | 再評価後の見直し内容 |
| --- | --- |
| Security Hub CSPM本体 | 有効化済みのため、再度有効化する必要はない |
| セキュリティスタンダード | 登録が引き続き必要。受け入れ条件にREADY状態の確認を追加する案が示された |
| 委任管理者・組織管理者 | 未設定のため、改善対象として残る |

判定結果がNGのままでも、改善タスクの前提や残作業は変化します。単に判定結果を比較するだけでは把握できない差分です。

なお、ここで確認したのは再評価結果に基づく改善タスクの差分レポートです。更新後の `user-stories.json` をSA3の保存ツールで再保存するところまでは確認していません。また、単一アカウント構成では組織管理者の分離などの提案をそのまま適用できない場合があります。

## 検証4：同一条件で評価結果は一致するか

最後に、AWS環境の設定を変更せず、同じリージョン・対象サービスで再度評価を実施しました。Security Hub CSPM有効化後の2回の評価結果を比較します。

| 判定 | 2回目 | 3回目 | 差分 |
| --- | ---: | ---: | ---: |
| NG / HIGH | 14 | 14 | 0 |
| NG / MEDIUM | 16 | 16 | 0 |
| OK | 4 | 4 | 0 |
| 評価不可 | 42 | 42 | 0 |
| 合計 | 76 | 76 | 0 |

Kiroが生成した比較レポートでは、76件すべてについて評価対象・判定結果・`current_state` が一致したと報告されました。

今回の条件では、比較レポート上で評価結果が一致することを確認しました。ただし、元データを別のスクリプトで全件照合したものではありません。また、比較対象の計画ファイルの再生成・保存を確認できていないため、生成AIによる実装計画そのものの再現性は未検証です。

## 考察

### 判定結果だけでは、改善状況を把握できない場合がある

今回最も興味深かったのは、Security Hub CSPMを有効化しても、SRA-SECURITYHUB-01の判定がNGのままだったことです。

変更前にはHub自体が存在せず、変更後にはHubは存在するもののスタンダードが未登録でした。どちらもNGですが、必要な改善措置は同じではありません。

セキュリティ点検で変更前後の状況を確認する際は、判定結果だけでなく、判定の根拠となる設定状態も保持し、比較することが重要だと感じました。

### ルールベースの評価とAIによる計画策定の役割

SA3では、AWS APIから取得した設定情報をもとにチェックを実行し、その結果とKnowledge Baseのガイダンスを利用して実装計画の策定を支援します。

今回の検証を通じて、両者の役割を以下のように整理できると考えました。

| 処理 | 主な役割 |
| --- | --- |
| 設定情報の取得・評価 | 設定事実の取得、ルールに基づく判定、根拠の記録 |
| AIによる計画策定 | 指摘事項の整理、優先順位・依存関係・実施条件の具体化 |
| 人によるレビュー | 環境への適用可否、計画内容の妥当性、実際の変更の承認 |

AIにすべての判定を任せるのではなく、ルールベースの評価結果を根拠として、改善計画の策定にAIを活用するという役割分担が重要だと考えます。

### 評価できない項目と生成された計画の取り扱い

本検証では、最終的に76件中42件が評価不可でした。単一アカウントでの検証であり、個々の評価不可の理由をすべて分類したわけではないため、この結果からAWS環境全体の準拠状況を判断することはできません。

また、SRAガイダンスに基づいて生成された計画であっても、環境固有の要件や作業手順の正しさは別途確認する必要があります。実装計画の保存が成功したことは、その計画がそのまま実行可能であることや、すべてのリスクを解消できることを保証するものではありません。

## まとめ

今回は、SA3を利用して、セキュリティ評価、SRAガイダンスに基づく実装計画の保存、設定変更後の再評価を検証しました。

Knowledge Baseを構成することで、評価結果を根拠や優先順位、受け入れ条件を含む構造化された計画へと整理できることを確認しました。また、Security Hub CSPMの有効化前後では、判定がNGのままでも設定状態と必要な改善措置が変化することが分かりました。

SA3の価値は、単に判定をAIに置き換えることではなく、評価結果を次の改善アクションにつなげる部分にあると感じました。

今後、実際のマルチアカウント環境や運用要件を考慮した場合に、どこまで実用的な計画を策定できるのかについても検証してみたいと思います。

本記事が参考になれば幸いです。

## 参考資料

- [Security Architect Agent for AWS（SA3）の紹介：AWS SRAに沿ったセキュリティ設計を支援するMCPサーバー](https://aws.amazon.com/jp/blogs/news/introducing-security-architect-agent-for-aws-an-mcp-server-for-aws-sra-alignment/)
- [Security Architect Agent for AWS 公式リポジトリ](https://github.com/awslabs/security-architect-agent)
- [AWS セキュリティリファレンスアーキテクチャ（AWS SRA）](https://docs.aws.amazon.com/ja_jp/prescriptive-guidance/latest/security-reference-architecture/introduction.html)
- [AWS CLI コマンドリファレンス：describe-hub](https://docs.aws.amazon.com/cli/latest/reference/securityhub/describe-hub.html)
