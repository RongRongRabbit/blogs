# 公開用教材の検証記録

9つのハンズオンを独立して実施できるよう整理しています。以下は公開用の修正とローカル検証の範囲です。元の実験フォルダーは変更していません。

## 今回の公開版（2026-12-21）

AWSリソースの作成・変更・削除、モデル呼び出し、Gitへのcommit/pushは行っていません。

| 対象 | 結果 |
| --- | --- |
| SA3 | Mock単体テスト22件成功 |
| 生成AIによるWAF設定レビュー | 単体テスト10件、独立ローカル検証、dry-run成功（モデル呼び出しなし） |
| Network Firewall | ルールグループのタグ確認のMock 3件成功（タグなし・不一致を拒否、一致時のみ更新コマンドへ進む） |
| Python / JSON / Shell | Python 20ファイル、JSON 11ファイル、Shell 2ファイルの構文確認 |
| CloudWatch手順 | 日本語の詳細手順とクリーンアップに再整理。埋め込みPython 2件の構文確認 |
| 文書 | プレースホルダーを除くbashコードブロック81件の構文、ZIP内の相対ファイルリンクを確認。ZIPに含まれない関連記事リンク8件は任意参照 |
| 公開用ファイル | OSメタデータ・Pythonキャッシュ・生成済みdry-run結果を除外 |

注：コマンドの構文確認とMockは実機でのAPI成功、権限の充足、AWSリソースの正常な削除を保証するものではありません。

## 整理前の公開用教材で記録されていた検証

以下は元の検証記録から引き継いだ結果であり、今回の環境で再実行したものではありません。

| 対象 | 元の記録 |
| --- | --- |
| CloudFormation × OPA | Rego 6テスト、適合例4件、違反例2件の想定失敗、cfn-lintを確認 |
| AgentCore制御 | SDK形状・HTTP契約等の16テストを確認 |
| AgentCore Memory | Mockテスト2件を確認 |
| AgentCore CloudFormation | cfn-lintで指摘なし |
| Windows CloudFormation | Fn::Sub不要の警告あり |
| Network Firewall CloudFormation | 当時のcfn-lintがContext StoreのIAM Actionを未認識という警告あり |

## 残る確認

- 公開版からのAWS新規構築・実行・クリーンアップは未実施です。特に修正したCloudWatch手順、タグ付きNetwork Firewallテンプレート、CRT追加後の依存関係は実機未確認です。
- 今回の環境にはTerraform、Conftest、cfn-lint、Boto3、pytestがないため、Terraformのinit/validate、OPAおよびAgentCore系の依存関係を必要とするテスト、CloudFormationのlintは再実行していません。
- AWSのサービス対応、リージョン、権限、モデルとSDKの利用条件は実行前に確認してください。
- Durable Part 1/Part 2は今回の公開用教材に含みません。
