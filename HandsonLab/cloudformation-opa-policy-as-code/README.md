# CloudFormationをOPAでデプロイ前検査する

## 学習目標

- ローカルで適合と違反を判別する。
- CIの想定失敗と検査そのものの異常を区別する。

## 検証範囲

既存の実験資料を公開用に整理したものです。このフォルダーからのAWS再デプロイは未実施です。以下の期待結果は参加者自身のログで確認してください。

関連：[検証記事](../../articles/aws-opa-cloudformation-policy-as-code.md)

## 実施手順

リポジトリルートから `cd HandsonLab/cloudformation-opa-policy-as-code` で移動して開始します。

### 1. 前提

ローカル編はAWSアカウント不要です。Conftest 0.70.1、Python 3とcfn-lint、makeを準備します。バージョンを記録してください。サンプルテンプレートは検査入力であり、デプロイしません。

```bash
conftest --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install cfn-lint
make test
```

### 2. 個別に確認

```bash
conftest verify --policy policy
conftest test templates/compliant.yaml --policy policy
conftest test templates/public-web.yaml --policy policy
conftest test templates/noncompliant.yaml --policy policy
```

最後のコマンドがポリシー違反で失敗するのが期待結果です。`make test`はこの想定失敗も確認し、全て想定どおりなら成功します。

検出対象はPublic CIDRからのSSH/RDP、これらを含むポート範囲、全プロトコルなどです。ポート443は対照例として許可します。`!Ref`や`Fn::If`等の動的値は本最小版の対象外です。

ローカル編はここまでで完了です。AWSアカウントを用意しない場合は結果の記録へ進んでください。

### 3. CodeBuild拡張編（任意）

専用CodeBuildプロジェクトをコンソールで作成します。Sourceにこのリポジトリを指定し、x86_64の標準Linuxイメージを選び、Buildspecパスを`HandsonLab/cloudformation-opa-policy-as-code/buildspec.yml`とします。

CodeBuildのSourceは `HandsonLab/` を含むリポジトリルートにしてください。ZIP版から実施する場合もSourceのルート直下に `HandsonLab/` がある構成にします。リポジトリルートが作業ディレクトリになるため、Buildspecは最初に本ハンズオンディレクトリへ移動する公開版に調整しています。Source取得とLogs書き込みの権限を用意し、CloudFormation作成権限は与えません。通常版で成功を確認した後、`buildspec-fail.yml`に切り替えて違反テンプレートによるBuild失敗を確認します。

CodeBuildは課金対象です。ダウンロード先へのネットワーク接続が必要です。これは検査ゲートの実験であり、後続の本番デプロイは実装していません。

## 結果の記録

[WORKSHEET.md](WORKSHEET.md)を必要に応じてローカルへコピーし、結果を記録してください。既存の記録は上書きしません。

```bash
mkdir -p evidence
test -e evidence/worksheet.md || cp WORKSHEET.md evidence/worksheet.md
```

## 困ったとき・終了時

[TROUBLESHOOTING.md](TROUBLESHOOTING.md)と[CLEANUP.md](CLEANUP.md)を参照してください。
