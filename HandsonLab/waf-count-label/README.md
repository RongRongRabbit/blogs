# AWS WAF：CountとLabelで例外を限定する

## 学習目標

- Countの非終了動作とLabelによる後続判定を理解する。
- 例外とデフォルトAllowの関係を確認する。

## 検証範囲

既存の実験資料を公開用に整理したものです。このフォルダーからのAWS再デプロイは未実施です。以下の期待結果は参加者自身のログで確認してください。

関連：[検証記事](../../articles/aws-waf-sqli-body-count-label.md)

## 実施手順

リポジトリルートから `cd HandsonLab/waf-count-label` で移動して開始します。

### 1. 前提と構築

Terraform 1.5以上、AWS CLI、curl、専用AWSアカウントを用意します。ALB、WAF、Public IPv4等の料金が発生します。EC2やデータベースは作成せず、ALBの固定レスポンスを使います。

```bash
aws sts get-caller-identity
terraform init
terraform fmt -check
terraform validate
terraform plan
```

検証用アカウント、リージョン、作成対象のみがplanに表示されることを確認します。既存リソースの変更・削除が表示された場合は中止します。

```bash
terraform apply
```

### 2. ルールを読む

`waf.tf`ではSQLi_BODYだけをCountへ変更し、付与されたLabelとURI・HTTPメソッドを後続Blockルールで評価します。POST /loginの例外はCustom Allowで終了する実装ではありません。Blockルールから除外し、最終的にWeb ACLのデフォルトAllowで通過する構成です。他のSQLiルールは元の動作を維持します。

### 3. 比較する

```bash
bash test.sh
```

| ケース | 期待HTTP結果 |
| --- | --- |
| 通常のPOST /login | 200 |
| 検証用SQLi類似文字列を含むPOST /login | 200 |
| 同じ文字列を含むPOST /normal | 403 |

ALBとWAF設定の反映を待ち、出力のHTTPコードを自分で確認します。元のtest.shはHTTPコードをassertしないため、終了コード0だけで合格と判断しません。WAFのSampled RequestsでもLabelと終了ルールを確認します。検証は今回の専用ALBだけに行います。特定パスの全攻撃対策を保証する設定ではありません。

## 結果の記録

[WORKSHEET.md](WORKSHEET.md)を必要に応じてローカルへコピーし、結果を記録してください。既存の記録は上書きしません。

```bash
mkdir -p evidence
test -e evidence/worksheet.md || cp WORKSHEET.md evidence/worksheet.md
```

## 困ったとき・終了時

[TROUBLESHOOTING.md](TROUBLESHOOTING.md)と[CLEANUP.md](CLEANUP.md)を参照してください。
