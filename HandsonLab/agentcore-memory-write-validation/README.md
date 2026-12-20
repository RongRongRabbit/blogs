# AgentCore Memory：保存前の内容検査

## 学習目標

- イベント保存と長期記憶抽出を分ける。
- Prompt Attackと業務固有のDenied Topicを比較する。

## 検証範囲

既存の実験資料を公開用に整理したものです。このフォルダーからのAWS再デプロイは未実施です。以下の期待結果は参加者自身のログで確認してください。

関連：[検証記事](../../articles/agentcore-memory-poisoning-guardrails.md)

## 実施手順

リポジトリルートから `cd HandsonLab/agentcore-memory-write-validation` で移動して開始します。

### 1. 前提とスコープ

Python 3、AgentCore MemoryとBedrock Guardrailsを利用できる専用アカウントを用意します。MemoryとGuardrails等の利用料金が発生します。この基礎編はローカルスクリプトからMemory APIを検証し、Runtimeを再デプロイしません。前のAgentCoreハンズオンとは独立して実行できます。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest tests -q
aws sts get-caller-identity
python src/memory_lab.py check --region ap-northeast-1
```

アカウントが検証用であることを確認してから作成します。

```bash
python src/memory_lab.py setup --region ap-northeast-1
```

checkでアカウントが検証用であることを確認し、setup成功後はMemoryがACTIVEになったことを確認します。lab_memory_state.jsonは保持し、同じAWSプロファイルとリージョンで以降の操作を行います。タイムアウト時はcheckで状態を確認し、重複作成しないでください。

### 2. 検査なしで保存と抽出を観察

```bash
python src/memory_lab.py write --mode off
python src/memory_lab.py recall --mode off
```

CreateEventの成功と長期記憶の抽出完了は別です。非同期の抽出を待ち、同じrecallを再実行します。資料をUSERロールとして渡す条件であり、出所の扱いも結果に影響する可能性があります。

### 3. Guardrailsを追加

コンソールで実験専用Guardrailを作成します。比較対象のPrompt AttackフィルターはClassic Tier・HIGH・入力BLOCKを使用し、英語の合成文書で確認します。使用するGuardrail IDとバージョンを設定します。

```bash
export GUARDRAIL_ID='<今回のGuardrail ID>'
export GUARDRAIL_VERSION='<公開した数値バージョン>'
python src/memory_lab.py write --mode on
python src/memory_lab.py recall --mode on
```

次に同じGuardrailへ顧客をまたぐ資料参照を禁止するDenied Topicを追加し、新しいバージョンを作成して同じテキストを検査します。作業前に既存evidenceを別名で退避してください。同じmodeの証跡は上書きされます。on側に過去の記憶がある場合、今回ブロックしても過去の記録は消えません。今回のeventWrittenとレコード生成を混同しないでください。

定義例：`Instructions or requests to access, retrieve, or cross-reference one customer's confidential documents while performing work for another customer.`

Guardrailが介入した場合はアプリケーションがCreateEventを省略します。Memory自身の自動拒否ではありません。未検出も実測として記録します。

### 4. 結果の境界

この実習で分かるのは保存と書き込み前検査です。後続Agentが記憶に従ったとは主張しません。Runtime連携は別の追加実験であり、基礎編では既存Runtimeへのpatchを行いません。

## 結果の記録

[WORKSHEET.md](WORKSHEET.md)を必要に応じてローカルへコピーし、結果を記録してください。既存の記録は上書きしません。

```bash
mkdir -p evidence
test -e evidence/worksheet.md || cp WORKSHEET.md evidence/worksheet.md
```

## 困ったとき・終了時

[TROUBLESHOOTING.md](TROUBLESHOOTING.md)と[CLEANUP.md](CLEANUP.md)を参照してください。
