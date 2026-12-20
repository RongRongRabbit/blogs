# 生成AIによるWAF設定レビューを根拠と照合する

## 学習目標

- ルール一致とStage関連付けを区別する。
- モデルの結論と引用根拠を検証する。

## 検証範囲

既存の実験資料を公開用に整理したものです。このフォルダーからのAWS再デプロイは未実施です。以下の期待結果は参加者自身のログで確認してください。

## 実施手順

リポジトリルートから `cd HandsonLab/waf-ai-evidence-review` で移動して開始します。

### 1. 前提とローカル確認

ローカル確認にはPython 3が必要です。AWS認証情報やAWSリソースは不要です。モデルによる比較まで実施する場合はBedrock Converseを利用できるAWSプロファイルを用意します。WAFはデプロイしません。入力は合成設定です。モデル呼び出しは課金対象です。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v test_poc.py
python verify_local.py
python run.py --dry-run
```

ローカル確認はここまでです。dry-runではモデルを呼び出しません。AWSを使わない場合は結果の記録へ進めます。

### 2. A/Bを比較（モデル利用・任意）

```bash
test -e env || cp env.example env
```

`env`のプロファイル、リージョン、モデルIDを利用可能な値へ変更します。既存の環境変数が優先されるため、既に別のAWS_PROFILE・AWS_REGION・MODEL_IDが設定されている場合は意図した値に揃えてください。接続先を確認してから実行します。

```bash
aws sts get-caller-identity --profile '<envに設定した自分のプロファイル名>'
```

```bash
python run.py --groups A B --cases Q4 --repeats 1
```

実際に出力された実行ディレクトリを指定します。

```bash
python evaluate.py 'results-stage/<実行ディレクトリ名>'
```

Q4はBlockルールがdev Stageへ関連付けられ、評価対象prodには関連付けられていないケースです。条件一致と対象への関連付けを分けて判断できるか確認します。対照例Q2も比較する場合は別実行で`--cases Q2 Q4`を指定し、実行を混ぜません。

### 3. 根拠を検証

A/Bのモデル・入力・出力条件は共通で、Bに照合手順を加えます。正解ファイルはモデルに送信しません。独立検証は限定した静的設定を読み取ります。引用行が存在することと、その行が結論を裏付けることは別なので人が確認します。

モデルの不正形式、打ち切り、フィルタリングも結果に含めます。少数試行から精度向上を一般化しません。これは実WAFの通信試験ではありません。

## 結果の記録

[WORKSHEET.md](WORKSHEET.md)を必要に応じてローカルへコピーし、結果を記録してください。既存の記録は上書きしません。

```bash
mkdir -p evidence
test -e evidence/worksheet.md || cp WORKSHEET.md evidence/worksheet.md
```

## 困ったとき・終了時

[TROUBLESHOOTING.md](TROUBLESHOOTING.md)と[CLEANUP.md](CLEANUP.md)を参照してください。
