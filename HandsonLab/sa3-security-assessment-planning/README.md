# Security Architect Agent for AWS ハンズオン

AWS環境のセキュリティ評価から、AWS Security Reference Architecture（SRA）のガイダンスに基づく改善計画の保存、設定変更後の再評価までを体験します。

**AWSアカウント1つで実施できる検証用ハンズオンです。** 実環境の構築にはCloudFormationを使用し、Pythonスクリプトで構築・設定確認・証跡保存を行います。

関連するZenn記事：[AWS Security Architect Agentを検証する ― SRA準拠チェックは「判定」から「実装計画」へ進化したのか](../../articles/sa3-security-assessment-planning.md)

## ハンズオン概要

| 項目 | 内容 |
| --- | --- |
| 難易度 | 中級（AWS CLI・IAMの基本知識がある方向け） |
| AWSアカウント | 1アカウント（AWS Organizationsの管理アカウントのみ） |
| 検証リージョン | 東京（ap-northeast-1） |
| SA3のバージョン | v1.0.0 |
| 使用ツール | AWS CLI、Python 3.12、git、uv、Kiro IDE |
| 所要時間 | 約2〜4時間（全工程の目安。環境準備・取り込み・応答時間により変動） |
| 費用 | Tier 1はSA3固有の固定維持費なし。Tier 2以降はAWS利用料金等が発生し得る |

## 実習内容

目的に合わせて、以下の段階から実施範囲を選べます。途中で終了する場合は必ず[CLEANUP.md](CLEANUP.md)に進んでください。

| 段階 | 体験できること | 実施する手順 |
| --- | --- | --- |
| Tier 1：セキュリティ評価 | AWS APIによる設定確認、SA3の評価、Knowledge Base未構成時の機能制約 | [1](#1-設定とアカウントの確認) → [2](#2-tier-1セキュリティ評価) |
| Tier 2：改善計画の生成 | Knowledge Baseによる根拠検索、優先順位・依存関係・受け入れ条件を含む計画の保存 | 1 → 2 → [3](#3-tier-2改善計画の生成と保存) |
| 応用：設定変更と再評価 | Security Hub CSPM有効化前後の比較、評価結果と計画の再現性の確認 | 1 → 2 → 3 → [4](#4-security-hub-cspmを有効化して再評価) → [5](#5-同一条件で再評価する) → [6](#6-結果の整理と終了) |

Tier 1のみの実施も可能です。Tier 2はTier 1に続けて実施します。応用では、Security Hub CSPMが未有効化のテスト環境を使用します。

## 学習目標

- AWS APIで取得した設定事実と、SA3の判定結果を区別する。
- Knowledge Baseの有無による機能の違いを確認する。
- 複数の指摘事項が、優先順位・依存関係・受け入れ条件を持つ実装計画に整理される過程を確認する。
- 設定変更後に判定やNG件数が変化する理由を、観測事実に基づいて考察する。

## 検証済み範囲

著者の実験は2026年12月に、SA3 v1.0.0、東京リージョン、Kiro IDE、AWS Organizationsの管理アカウント1つで実施しました。

本ハンズオンは実験用スクリプトを再利用し、手順を公開用に整理したものです。公開版の実環境への再デプロイは未実施です。任意の追加Assessment Role、多アカウント構成、他リージョン、他のMCP Clientは実機検証範囲に含みません。Kiroで使用した生成モデルは保存記録から特定できていないため、実習時には使用モデルも記録してください。

本構成は評価から計画策定までの流れを学ぶための最小構成であり、AWS SRAが推奨するマルチアカウント構成を再現するものではありません。

## 前提条件

- 個人のテスト専用AWSアカウント。既存の会社・顧客環境や、本番用途のアカウントでは実行しないでください。
- AWS Organizationsで全機能が有効であり、管理アカウント自身のみが存在すること。追加メンバーアカウントがある組織ではスクリプトが停止します。
- AWS CLI v2、Python 3.12、git、uv、MCPの承認操作に対応したKiro IDEが利用可能であること。
- デプロイ用AWS CLIプロファイルが設定済みであること（`default`も可）。rootユーザーは使用しません。
- SA3公式テンプレートをデプロイする権限と、Operator Roleを引き受ける権限があること。詳細は[SA3 v1.0.0の権限説明](https://github.com/awslabs/security-architect-agent/blob/v1.0.0/docs/permissions.md)を参照してください。
- Tier 2を実施する場合は、対象リージョンで必要なBedrock機能・モデルの利用条件を満たしていること。

既存のOrganizationsから離脱したり、既存のSecurity Hub CSPMを無効化したりして実習の前提に合わせないでください。テスト用組織が必要な場合は、AWS Organizationsコンソールで内容を確認して作成してください。このハンズオンでは組織の作成・削除を自動化しません。

## 料金と変更範囲

| 段階 | 主な作成・変更対象 | 費用の目安 |
| --- | --- | --- |
| Tier 1 | 評価用IAM Role | SA3固有の固定維持費なし。Kiroや関連サービスの利用料は別途 |
| Tier 2 | Bedrock Knowledge Base、S3、S3 Vectors、KMS、Guardrails、Operator Role更新 | 公式測定例では初年度の維持費が約3 USD/月、取り込み約0.06 USD/回、ガイダンス検索1回あたり最大約0.45 USD |
| 応用 | Security Hub CSPMのHub有効化 | 無料トライアルの適用状況や利用状況により変動 |

Tier 2の金額は[SA3公式READMEの費用説明](https://github.com/awslabs/security-architect-agent#what-it-costs)に記載された米国西部（オレゴン）での測定例です。東京リージョンの請求額、Kiroのモデル利用料金、Security Hub CSPMなどの料金は別途確認してください。

AWS上の実習リソースが残っている間は、利用していなくてもKMS等の維持費が発生します。実施前に各サービスの料金・予算を確認し、終了後は[CLEANUP.md](CLEANUP.md)に従って削除してください。

本手順では、AWSへの構築・設定変更を行うコマンドに `--apply` を付けます。

- `tier1 --apply`：Operator Roleの構築
- `tier2 --apply`：Knowledge Baseの構築、Operator Roleの更新、コーパスの取り込み
- `repair --apply`：Security Hub CSPMのHub有効化

`bootstrap`はローカルにSA3の上流コードとツールをインストールし、`kiro1`・`kiro2`は専用workspaceのMCP設定を書き込みます。KiroからAWSリソースの変更は行いません。

## ファイル構成

| ファイル | 用途 |
| --- | --- |
| [lab.py](lab.py) | 環境構築、API情報の取得、証跡の保存・比較 |
| [config.example.json](config.example.json) | 実習用の設定ファイルの雛形 |
| [templates/repair-securityhub.yaml](templates/repair-securityhub.yaml) | Security Hub CSPMのデフォルトスタンダードを登録せずHubを有効化 |
| [PROMPTS_JA.md](PROMPTS_JA.md) | Kiroに入力するプロンプト |
| [WORKSHEET.md](WORKSHEET.md) | 実行条件・評価結果・比較結果の記録 |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | エラー発生時の確認・再実行方法 |
| [CLEANUP.md](CLEANUP.md) | AWSリソースとローカル設定のクリーンアップ |
| [tests/test_lab.py](tests/test_lab.py) | AWSに接続しないMockテスト |

`upstream/`、`agent-workspace/`、`evidence/`は実行時に生成されます。`config.json`とともにGit管理対象外です。実環境の設定や証跡をそのまま公開しないでください。

## 1. 設定とアカウントの確認

### 1.1 実習ディレクトリへ移動

リポジトリのルートから以下を実行します。

```bash
cd HandsonLab/sa3-security-assessment-planning
```

ZIPで取得した場合は、解凍した `sa3-security-assessment-planning/` をターミナルで開いてください。以降のコマンドはこの実習ディレクトリで実行します。

### 1.2 AWS CLIプロファイルの確認

```bash
aws configure list-profiles
```

対象のテストアカウントに接続する既存のプロファイルを選択します。以下では `sa3-lab-deploy` を例に使用します。実際に使用するプロファイル名が `default` などの場合は読み替えてください。

```bash
aws sts get-caller-identity --profile sa3-lab-deploy
aws organizations describe-organization --profile sa3-lab-deploy --region ap-northeast-1
aws organizations list-accounts --profile sa3-lab-deploy --region ap-northeast-1
```

認証の有効期限が切れている場合は、使用している認証方式に応じて `aws login --profile <プロファイル名>`、または `aws sso login --profile <プロファイル名>` などで再認証します。

### 1.3 設定ファイルを作成

初回のみ、以下のコマンドで `config.json` を作成します。すでにファイルがある場合は上書きせず、その内容を確認・編集してください。

```bash
cp config.example.json config.json
```

`config.json` の以下の項目を自分の環境に合わせて変更します。

| 項目 | 設定値 |
| --- | --- |
| `account_id` | テスト用AWSアカウントのID |
| `organization_id` | 上記コマンドで確認したOrganization ID |
| `deploy_profile` | テストアカウントに接続する既存のAWS CLIプロファイル名 |
| `operator_profile` | Tier 1構築後に追加するOperator用プロファイル名（例：`sa3-lab-agent`） |
| `trusted_principal_arn` | Operator Roleを引き受ける、同一アカウント内のIAMユーザーまたはIAMロールのARN |

`operator_profile` はデプロイ用プロファイルと異なる名前にし、他の既存プロファイルとも重複しないようにしてください。

`trusted_principal_arn` にはSTSのassumed-role ARNを指定しません。SSOなどでIAMロールを引き受けている場合は、元のIAMロールのARN（IAMで確認したパスを含む値）を指定してください。

`region`（東京）、`release`（v1.0.0）、`dependency_cutoff`（同リリースの`constraints.txt`に対応する値）は、雛形の設定を維持します。

### 1.4 事前チェックと設定情報の取得

```bash
python3 lab.py preflight
python3 lab.py collect --label before
```

**確認：** `Preflight OK` が表示されること。`Hub:` の結果も確認します。

| 結果 | 対応 |
| --- | --- |
| `NOT_SUBSCRIBED` | 本記事と同様の条件で、全工程を実施できます。 |
| `ENABLED` | 既存Hubを無効化しないでください。テスト専用環境であれば、Hubの設定を変更せずTier 1・2を試すことは可能です。ただし著者の検証条件とは異なるため、応用の手順4・5には進みません。 |
| `UNKNOWN` | 権限・認証・通信状況を確認してから実習を続けてください。 |

事前情報は `evidence/before/aws-facts.json` に保存されます。同じラベル・同じ種類の証跡は上書きできません。既存の証跡を削除して再実行するのではなく、必要なデータを保管し、再実習時は新しい実習ディレクトリの利用を検討してください。

## 2. Tier 1：セキュリティ評価

### 2.1 SA3のインストールとOperator Roleの構築

```bash
python3 lab.py bootstrap
python3 lab.py tier1 --apply
```

`bootstrap`は上流のリリースタグを取得し、同梱のチェックサムを照合してSA3をインストールします。チェックサムは取得内容の照合であり、独立した署名検証ではありません。既存のuv版SA3がある場合は、`--force`による再インストールの影響を事前に確認してください。

### 2.2 Operator用プロファイルの設定

`tier1 --apply` の実行結果に表示されるOperatorプロファイルの設定ブロックを `~/.aws/config` に追記します。既存ファイル全体は置き換えないでください。

```bash
aws sts get-caller-identity --profile sa3-lab-agent
python3 lab.py kiro1
```

**確認：** 指定したテストアカウントの `SraAgentOperatorRole` を引き受けていること。`kiro1` により、KiroのMCP設定が生成されます。

### 2.3 Kiroから評価を実施

1. Kiroを起動し、File → Open Folderから、生成された **`agent-workspace/`** を開きます。実習ディレクトリ全体は開きません。
2. workspaceのMCP設定で `sra-agent` を接続します。
3. [PROMPTS_JA.md](PROMPTS_JA.md) のP1、P2を順に実行します。

初回の質問には、評価リージョンは東京、専用Security Tooling Account・Log Archive Accountはなし、と実情に合わせて回答します。

Kiroは実行内容を確認できる承認モード（Supervisedなど）で利用してください。MCPツールやターミナルのコマンドは無条件に自動承認せず、評価・根拠検索・ローカル保存に必要な操作のみ確認して承認します。AWSリソースの変更コマンドは承認しません。プロンプトの指示はIAMによる権限制御の代わりにはなりません。

**確認：**

- Security Hub CSPMの状態とSA3の観測事実が一致していること。
- Knowledge Baseが未構成の場合、根拠の検索や正式な計画保存に制約があること。
- モデルの自由文による改善案と、SA3の保存ツールによる実装計画を区別できること。

### 2.4 証跡を保存

```bash
python3 lab.py archive --label tier1
python3 lab.py collect --label tier1_end
```

`evidence/tier1/` に評価結果が保存されます。

Tier 1のみ実施する場合は、ここで終了し、[CLEANUP.md](CLEANUP.md)に進みます。続けて実装計画を生成する場合は、手順3に進みます。

## 3. Tier 2：改善計画の生成と保存

### 3.1 Knowledge Baseの構築

応用まで実施する場合は、この段階ではSecurity Hub CSPMをまだ有効化しません。

```bash
python3 lab.py tier2 --apply
```

公式テンプレートでKnowledge Baseを構築し、Operator Roleの権限を更新したうえで、SRAコーパスを取り込みます。取り込み用のuv環境には `aws login` に対応するCRT依存関係も追加します。

`Corpus ingestion complete` と表示されるまで待ちます。エラーで停止しても、AWSリソースは自動削除されません。[TROUBLESHOOTING.md](TROUBLESHOOTING.md)で原因を確認し、再実行するか、[CLEANUP.md](CLEANUP.md)からクリーンアップしてください。

### 3.2 MCP設定の更新と実装計画の生成

```bash
python3 lab.py kiro2
```

Kiroの同じworkspaceでMCPサーバーを再接続し、[PROMPTS_JA.md](PROMPTS_JA.md) のP3、P4を順に実行します。

**確認：**

- SRAのガイダンスと出典を取得できること。
- 計画にCheck ID、優先順位、依存関係、受け入れ条件、完了確認方法が含まれること。
- 表示された計画を確認してからローカル保存を承認すること。AWSリソースの変更は承認しません。
- 複数アカウント構成を前提とする提案など、自分の環境に直接適用できないものを区別すること。

### 3.3 変更前の評価・計画を保存

```bash
python3 lab.py archive --label tier2_before
python3 lab.py collect --label tier2_pre_repair
```

`evidence/tier2_before/sa3/` に `findings.json` と `user-stories.json` があることを確認します。ファイルの存在だけではなく、今回の評価と根拠に基づいた内容であることを確認してください。

応用まで実施する場合は、`before` と `tier2_pre_repair` の両方でHubが `NOT_SUBSCRIBED` のままであることを確認します。

Tier 2まで実施する場合は、ここで終了し、[CLEANUP.md](CLEANUP.md)に進みます。設定変更前後を比較する場合のみ、手順4に進みます。

## 4. Security Hub CSPMを有効化して再評価

### 4.1 Security Hub CSPMの有効化

この操作は、対象テストアカウントのリージョンにHubを新規作成します。デフォルトスタンダードは登録しません。既存Hubがある場合や未有効化を確認できない場合は、設定変更を中止してください。

```bash
python3 lab.py repair --apply
python3 lab.py collect --label after
python3 lab.py compare
```

**確認：**

- `NOT_SUBSCRIBED -> ENABLED` に変化すること。
- `evidence/after/aws-facts.json` の `securityhub_standards` が正常取得され、`get-enabled-standards` の結果に登録済みスタンダードがないこと。
- `evidence/facts-diff.json` に変更前後のAWS API情報が記録されていること。

これはHubの有効化を確認する操作であり、SRA準拠の判定ではありません。

### 4.2 変更後の再評価と計画の比較

実習者が変更前の評価・計画を `evidence/tier2_before/` に退避済みであることを確認します。同じKiroのworkspaceで [PROMPTS_JA.md](PROMPTS_JA.md) のP5を実行します。

再評価の差分レポートはworkspace直下の `sra-reassessment.md` に保存するよう指示しています。保存結果を確認してから、証跡を退避します。計画の再保存に失敗した場合はその旨を記録し、再保存済みと扱わないでください。

```bash
python3 lab.py archive --label tier2_after
```

**考えてみる：**

- Hubを有効化してもNGのままになるチェックはありますか。
- 判定が変わらなくても、`current_state` や残作業は変化しましたか。
- NG件数が増えた場合、新たな不備が生じたのか、評価可能な範囲が増えたのかを区別できますか。
- 計画の再生成・保存が完了した場合、変更前後の計画にどのような差があるでしょうか。

## 5. 同一条件で再評価する

AWSの設定を変えず、同じリージョン・対象サービス・モデルで [PROMPTS_JA.md](PROMPTS_JA.md) のP6、P7を実行します。

レポートはworkspace直下の `sra-repeat.md`、`sra-scope.md` に保存するよう指示しています。

```bash
python3 lab.py archive --label repeat
python3 lab.py collect --label repeat
```

Check ID・アカウント・リージョンをキーに比較し、評価不可・エラー・未出力をOKに数えないでください。`findings.json` だけでは、OKや評価不可を含めた全項目を確認できない場合があります。全チェックの結果も別途保存してください。

`archive` は `.sra/` 内の指定ファイルと、workspace直下の `sra-*` で始まるJSON・CSV・Markdownレポートを `evidence/<label>/sa3/` に保存します。それ以外の名前のレポートは自動保存されないため、手動で退避してください。

計画の再現性を主張する場合は、実際に更新・保存された計画ファイルを比較します。評価結果の一致だけでは、計画の一致を意味しません。

## 6. 結果の整理と終了

[WORKSHEET.md](WORKSHEET.md) をローカルの `evidence/` にコピーし、実行条件と結果を記録します。

著者の実測例は以下のとおりです。

| 項目 | 結果 |
| --- | --- |
| Hub未有効化時 | NG 29件 |
| Hub有効化後 | NG 30件（HIGH 14件、MEDIUM 16件）、OK 4件、評価不可 42件 |
| 初回の実装計画 | 6 Epic・13 User Story |

結果件数は環境により異なります。著者の数値に合わせるための設定変更は行わないでください。なお、再評価後の計画再保存と計画自体の再現性は、著者の実験では未検証です。

証跡を共有する場合は、AWSアカウントID、ARN、組織情報、リソース名、設定上の不備などを確認し、必要な箇所をマスクしてください。

## クリーンアップ

実施した段階に応じて、[CLEANUP.md](CLEANUP.md) に従い、実験専用のAWSリソースおよび不要なローカル設定を削除してください。

特にTier 2では、CloudFormation Stackを削除した後もS3バケットやKMSキーなどが残る場合があります。Stackの削除完了だけで終了とせず、残存リソースと請求状況を確認してください。

AWS Organizationsの削除は本ハンズオンの対象外です。

## ローカル検証

AWSに接続せず、PythonスクリプトのMockテストを実行できます。

```bash
python3 -m unittest discover -s tests -v
```

本公開版はローカルのMockテスト22件がすべて成功しています。Mockテストの成功は、AWS上でのデプロイ成功やCRT依存関係の実機互換性を保証するものではありません。

## トラブルシューティング

認証エラー、MCPの接続エラー、依存関係のエラー、Knowledge Baseの取り込み失敗などは [TROUBLESHOOTING.md](TROUBLESHOOTING.md) を参照してください。

## 参考資料

- [SA3公式紹介記事（日本語）](https://aws.amazon.com/jp/blogs/news/introducing-security-architect-agent-for-aws-an-mcp-server-for-aws-sra-alignment/)
- [SA3 v1.0.0（GitHub）](https://github.com/awslabs/security-architect-agent/tree/v1.0.0)
- [AWSセキュリティリファレンスアーキテクチャ](https://docs.aws.amazon.com/ja_jp/prescriptive-guidance/latest/security-reference-architecture/introduction.html)
- [AWS Security Hub CSPMの料金](https://aws.amazon.com/jp/security-hub/cspm/pricing/)
