# トラブルシューティング

| 状況 | 確認すること |
| --- | --- |
| Preflightで停止 | configのIDとプロファイル、Organizations全機能、管理アカウントか、アカウント数が1かを確認。別組織の脱退やメンバー削除で合わせない |
| HubがUNKNOWN | AWS CLIのエラーを確認。AccessDeniedを「未有効化」と扱わない |
| HubがすでにENABLED | 変更実験を中止。既存の保護を無効化しない |
| 既存の同名Stackが拒否される | SA3SingleLabタグがないStackは操作しない。共有・既存リソースとの衝突を確認 |
| checksum/cutoffが不一致 | configのタグと上流のconstraintsを確認。検証を飛ばしたりmainへ自動切替しない |
| KiroがSA3へ接続できない | agent-workspaceを開いているか、生成されたcommandの絶対パス、Operator profileのAssumeRoleを確認 |
| `MissingDependencyException`（login credential provider / CRT） | 取り込みには専用のuv環境で `botocore[crt]` が必要。本版では自動追加する。通常のvenvにpip installするだけでは解消しない場合がある。AWS CLI・uvのバージョンと認証状態を確認し、下記を参照 |
| KB構築後もガイダンスが取得できない | 取り込み状態、Operator権限の更新、Guardrail・provenance等の環境変数、MCP再接続を確認 |
| モデル・Bedrockのアクセスエラー | 利用リージョン、モデル利用条件、IAM権限を上流の該当リリースに沿って確認 |
| 同一accountのassessment roleを要求される | operatorの権限と上流ドキュメントを確認。任意のassessment-role経路は本ハンズオンでは未実機検証。権限を無条件に拡大しない |
| Archiveが既に存在する | 過去の証跡を削除せず新ラベルを使う。ただしrepair/compareはbefore、after、tier2_beforeを参照する |
| 新しい計画が保存されていない | ファイル更新時刻と保存ツールの結果を確認。差分レポートだけで計画更新済みと判断しない |

## Tier 2の取り込みで停止した場合

- 使用中の認証方式に応じてデプロイ用プロファイルを再認証し、`aws sts get-caller-identity --profile <デプロイ用プロファイル>` で対象アカウントを確認します。 `aws login` のSDK連携に必要なAWS CLI・CRTの要件は [Boto3の認証情報ドキュメント](https://docs.aws.amazon.com/boto3/latest/guide/credentials.html#login-with-console-credentials) を参照してください。
- 本版は `uv run --with "botocore[crt]" ...` で取り込みを実行します。依存解決エラーが出る場合はエラー内容を記録し、対象リリースの依存条件を確認してください。チェックサム検証の対象ファイル（upstream配下）を書き換えて回避しないでください。
- 今回作成したStackと取り込みジョブの状態をコンソールで確認します。ジョブが実行中なら完了を待ちます。Stackが正常な状態で原因が解消した場合は `python3 lab.py tier2 --apply` から再試行し、成功後に `python3 lab.py kiro2` を実行します。
- 継続しない場合は [CLEANUP.md](CLEANUP.md) に従って実験リソースを削除してください。エラー終了してもAWSの課金が止まるとは限りません。

AWS APIの差分にはタイムスタンプやエラー文字列の変化も含まれます。`compare`の出力だけでセキュリティ改善・悪化を判断しないでください。
