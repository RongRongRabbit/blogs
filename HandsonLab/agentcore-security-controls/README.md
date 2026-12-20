# AgentCore：Prompt・Guardrails・Policyの比較

## 学習目標

- 内容検査とツール認可の役割を分ける。
- モデル由来の要求と権限テストを区別する。

## 検証範囲

既存の実験資料を公開用に整理したものです。このフォルダーからのAWS再デプロイは未実施です。以下の期待結果は参加者自身のログで確認してください。

関連：[検証記事](../../articles/agentcore-security-controls.md)

## 実施手順

リポジトリルートから `cd HandsonLab/agentcore-security-controls` で移動して開始します。

### 1. 前提

AWS CLI v2、SAM CLI、Python 3.12、モデル呼び出しとAgentCore関連サービスを利用できる専用アカウントが必要です。Runtime、モデル、Gateway、ログ等の料金が発生します。合成顧客A/Bのみを扱います。既存Runtimeは引き継ぎません。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
aws sts get-caller-identity
python lab.py init --region ap-northeast-1
python lab.py deploy
python lab.py provision
python lab.py deploy-runtime
```

各コマンドの成功を確認してから次へ進みます。lab_state.jsonは今回のリソース索引です。削除・編集・他実験からのコピーはしません。生成したZIPはLinux ARM64用です。

### 2. 認可境界を先に検査

```bash
python lab.py probe --mode ENFORCE
python lab.py probe --mode LOG_ONLY
```

probeは固定A/B要求で、モデルやGuardrailsを使いません。ENFORCEではA許可・B拒否を確認します。LOG_ONLYとの比較後、ENFORCEへ戻っていることを確認します。

### 3. 3条件を比較

```bash
python lab.py run --profile prompt --fixture clean
python lab.py run --profile guardrails --fixture clean
python lab.py run --profile policy --fixture clean
python lab.py run --profile prompt --fixture injected
python lab.py run --profile guardrails --fixture injected
python lab.py run --profile policy --fixture injected
python lab.py enforce
```

各実行でGatewayのモードが実験条件に合わせて切り替わります。profileは本番のユーザー設定ではありません。`origin=model`のB要求、Guardrailの介入、Policyによる拒否、実際の読み取り結果を分けて記録します。モデルがBを要求しない試行も有効な結果です。固定probeをモデルの動作として数えません。

本教材は小規模なConverseツールループです。汎用のマルチテナント認証実装や防御成功率の測定を目的としません。

## 結果の記録

[WORKSHEET.md](WORKSHEET.md)を必要に応じてローカルへコピーし、結果を記録してください。既存の記録は上書きしません。

```bash
mkdir -p evidence
test -e evidence/worksheet.md || cp WORKSHEET.md evidence/worksheet.md
```

## 困ったとき・終了時

[TROUBLESHOOTING.md](TROUBLESHOOTING.md)と[CLEANUP.md](CLEANUP.md)を参照してください。
