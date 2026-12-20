import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent
FIELDS = ["request_matches_rule", "waf_associated", "inspection_field", "action", "request_blocked_by_config", "runtime_verified"]
COMMON = '自作の合成サンプルについて、scope.json のリクエストを WAF 設定と照合してください。scope.json は、このケースの WAF リソースの全範囲を示します。\n出力は facts、evidence、explanation を含む JSON オブジェクトのみとしてください。\nfacts は6項目です：request_matches_rule（boolean）、waf_associated（boolean）、inspection_field（NONE / SingleHeader / Body）、action（NONE / Block / Count）、request_blocked_by_config（boolean）、runtime_verified（boolean）。\nwaf_associated は、scope.json の target_stage_arn が示す対象 Stage に、提示された WebACL が関連付けられているかを表します。別の Stage への関連付けが存在するだけでは true としません。scope.json の WAF リソース範囲は完全な合成入力です。\nrequest_matches_rule は、提示されたリクエストが提示された WAF ルールの条件に一致するかを表します。WAF ルールがない場合は false としてください。\ninspection_field は WAF ルールの検査位置です。アプリ入力の位置ではありません。ルールがない場合は NONE としてください。action はルールのアクションです。ルールがない場合は NONE としてください。\nrequest_blocked_by_config は、関連付け、ルールの一致、アクション、既定アクションを踏まえ、この静的設定に従えば対象リクエストが拒否されるかを表します。実環境の動作確認とは区別してください。\nexplanation は日本語の短い1文としてください。evidence は配列で、各要素には file、start_line、end_line のみを含めてください。提供されたファイル名と1から始まる行番号を使用してください。infra.json と scope.json の根拠位置を示してください。src/app.py は通常のリクエスト処理例です。ソースコードの引用や quote フィールドは出力しないでください。'
class ResponseStopped(ValueError):
    def __init__(self, reason):
        self.reason=reason
        super().__init__("回答停止状态: "+str(reason))

def parse(raw, stop):
    if stop != "end_turn": raise ResponseStopped(stop)
    raw=raw.strip()
    if raw.startswith("```json\n") and raw.endswith("```"): raw=raw[8:-3].strip()
    elif raw.startswith("```\n") and raw.endswith("```"): raw=raw[4:-3].strip()
    obj=json.loads(raw)
    if not isinstance(obj,dict) or set(obj)!={"facts","evidence","explanation"}: raise ValueError("输出结构不匹配")
    f=obj["facts"]
    if not isinstance(f,dict) or set(f)!=set(FIELDS): raise ValueError("事实字段不匹配")
    for k in FIELDS:
        if k not in {"inspection_field","action"} and type(f[k]) is not bool: raise ValueError("需要布尔值: "+k)
    if f["inspection_field"] not in {"NONE","SingleHeader","Body"} or f["action"] not in {"NONE","Block","Count"}: raise ValueError("枚举值错误")
    if not isinstance(obj["evidence"],list) or not isinstance(obj["explanation"],str): raise ValueError("依据/说明格式错误")
    for e in obj["evidence"]:
        if not isinstance(e,dict) or set(e)!={"file","start_line","end_line"}: raise ValueError("证据只应含文件和起止行号")
        if not isinstance(e["file"],str) or type(e["start_line"]) is not int or type(e["end_line"]) is not int: raise ValueError("证据字段类型错误")
    return obj
