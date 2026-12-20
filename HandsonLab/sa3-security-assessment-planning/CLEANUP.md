# クリーンアップ

## 1. 証跡を保管し、MCPを停止する

KiroのSA3 MCPサーバーを停止します。`evidence/`と必要な`.sra/`を安全な場所へ保管してください。実アカウント情報を含むので、そのまま公開しません。

## 2. 今回作成したStackを確認する

CloudFormationコンソールで、config.jsonのデプロイ用プロファイルと同じアカウント・リージョン（初期値は東京）を選択し、次のStackを確認します。`SA3SingleLab`タグの値が自分のテストOrganization IDであること、今回作成したStackであることを確認してください。

| Stack | 注意点 |
| --- | --- |
| `SA3LabSecurityHubRepair` | 削除すると今回有効化したHubを削除するため、継続利用するなら保持する |
| `SA3SingleAssessmentRole` | 任意経路で作成した場合だけ対象 |
| `SraAgentKnowledgeBase` | 削除前に物理リソースIDを記録する |
| `SraAgentOperatorRole` | 最後に削除し、実習終了後のAssumeRoleを停止する |

`evidence/tier2-outputs.json` と `evidence/kb-resources.json` も保存してください。特に `SraAgentKnowledgeBase` のリソース一覧から、S3バケット2個とKMSキー3個の物理ID、およびOutputsから `SraProvenanceParameterName` を記録します。証跡ファイルがない場合も、削除前にコンソールで確認できます。

Stackは上から順に、実際に作成したものだけをコンソールから削除し、削除完了を待ちます。ただし `SraAgentOperatorRole` は次の残存リソースの処理後に削除します。実習スクリプトには自動削除機能はありません。

## 3. Retainされたリソースを確認する

Stack削除だけで全リソースが消えるとは限りません。取得したリリースの[公式Removing it](https://github.com/awslabs/security-architect-agent/tree/v1.0.0#removing-it)を確認してください。

| リソース | 確認・削除方法 |
| --- | --- |
| S3バケット（2個） | 記録したコンテンツ用・アクセスログ用の順に、必要なデータを保管後、S3コンソールでバージョン・削除マーカーも含めて空にして削除する。ログが遅れて到着する場合は再確認する |
| KMSキー（3個） | 記録した物理IDと照合し、他のデータの暗号化に使われていない実習専用キーだけを削除予約する。最短7日で、予約期間中は `PendingDeletion` を確認する |
| SSM Parameter Store | `SraProvenanceParameterName` に記録された実習専用パラメータが残っていれば削除する |
| S3 Vectors | 実習用Vector Bucket・Indexの残存を確認し、残っている場合のみ削除する |
| IAM | 最後に `SraAgentOperatorRole` のStackを削除し、実習用IAMリソースが残っていないことを確認する |

削除予約したKMSキーの保存料金は発生しません。鍵が削除されると暗号化データを復号できなくなるため、誤削除には十分注意します。参考：[AWS KMS料金](https://aws.amazon.com/jp/kms/pricing/)。

既存バケット・既存KMSキーを名前の類似だけで削除しないでください。Organizationsの削除やアカウント閉鎖は本ハンズオンの対象外です。AWS Organizations自体の削除は不要です。請求画面やCost Explorerでも、反映に時間がかかることを考慮して残存費用を確認します。

## 4. ローカル設定

実習専用で追加したAWS CLIプロファイル、生成されたMCP設定、不要になったSA3の証跡ファイルなどを整理します。既存の認証設定や他の実習データは保持してください。uvにインストールしたSA3を他でも利用している場合は、アンインストールしません。
