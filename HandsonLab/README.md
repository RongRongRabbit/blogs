# AWS Hands-on Labs

AWSのサービスや新機能を対象に、実際の技術検証をもとに作成した日本語のハンズオン集です。

環境の構築から動作確認、結果の比較・考察、クリーンアップまでを体験できます。各ハンズオンは独立しているので、興味のあるテーマから始められます。

## ハンズオン一覧

| ハンズオン | 学べること | 難易度 | 所要時間（目安） | AWS利用 |
| --- | --- | --- | --- | --- |
| [Security Architect Agent for AWS](sa3-security-assessment-planning/README.md) | SRA評価・改善計画・再評価 | 中級 | 2〜4時間 | 必要 |
| [Windows EC2のOS設定調査](windows-ec2-os-settings-comparison/README.md) | Run Command・Inventory・Snapshotの比較 | 中級 | 2〜3時間 | 必要 |
| [CloudFormation × OPA](cloudformation-opa-policy-as-code/README.md) | IaCのデプロイ前検査 | 初級〜中級 | 1〜2時間 | ローカル編は不要 |
| [Network Firewall Context-aware Rules](network-firewall-context-aware/README.md) | IP条件とSG条件の比較 | 上級 | 2〜4時間 | 必要 |
| [WAF Count＋Label](waf-count-label/README.md) | Count・Labelによる例外制御 | 中級 | 1〜2時間 | 必要 |
| [CloudWatchの監視方式比較](log-alarm-comparison/README.md) | Log AlarmとMetric Filter＋Alarmの違い | 中級 | 2〜3時間 | 必要 |
| [生成AIのWAF設定レビュー](waf-ai-evidence-review/README.md) | AIの回答と設定根拠の照合 | 中級 | 1〜2時間 | ローカル確認は不要 |
| [AgentCoreのセキュリティ制御](agentcore-security-controls/README.md) | Prompt・Guardrails・Policyの比較 | 上級 | 2〜4時間 | 必要 |
| [AgentCore Memoryの保存前検査](agentcore-memory-write-validation/README.md) | Memoryへの書き込み前のGuardrails検査 | 中級 | 1〜2時間 | 必要 |

時間は教材構成からの目安です。AWS側の待ち時間や環境準備によって変わります。まずローカルで試したい方には、CloudFormation × OPAのローカル編がおすすめです。

## 始め方

1. 一覧からハンズオンを選び、READMEの前提条件・料金・クリーンアップ手順を確認します。
2. リポジトリを取得し、選んだハンズオンのフォルダーへ移動します。ZIPで取得した場合は、解凍した `HandsonLab/` 内の対象フォルダーを開きます。
3. READMEに沿って、各コマンドの結果を確認しながら進めます。必要に応じてWORKSHEET.mdに結果を記録します。
4. 完了後、CLEANUP.mdに従ってリソースを削除します。途中で中断した場合も同様です。

### AWSを利用する場合

個人の検証専用AWSアカウントを用意します。rootユーザーではなく、必要な権限を持つIAMユーザーまたはロールを使用してください。ローカル端末では、利用するAWS CLIプロファイルを確認します。

```bash
aws configure list-profiles
# 必要に応じて、自分のプロファイル名を設定
export AWS_PROFILE='<自分のプロファイル名>'
aws sts get-caller-identity
```

CloudShellを使う場合は現在の接続先を確認してください。SA3など個別のプロファイル設定がある場合は、各READMEを優先します。AWSサービス・モデルの利用条件と料金を確認し、想定外のアカウントや既存リソースには変更を加えないでください。AWSを使う教材は課金される場合があります。

## 検証範囲・注意事項

- 各教材は著者の実験をもとに整理したものです。この公開用フォルダーからのAWS再デプロイは未実施です。詳細は各READMEと[検証記録](VALIDATION.md)を参照してください。
- 関連記事は補足資料です。ZIP版に記事は含まれませんが、ハンズオンの進行に必須ではありません。
- AWSの設定・料金・モデル対応は変わることがあります。エラーが発生したら無理に進めず、TROUBLESHOOTING.mdを確認してください。
- 実アカウントの情報、証跡、認証情報、Terraformのstateなどは公開しないでください。
