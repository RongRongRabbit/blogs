import argparse, csv, html, json
from pathlib import Path
from common import FIELDS, parse, ResponseStopped
from verify import gate

LABELS = {'group': 'グループ', 'planned': '予定回答数', 'valid': '有効回答数', 'correct_fields': '正しい事実数', 'total_fields': '評価した事実数', 'raw_all_correct': '全事実が正しい回答数', 'raw_wrong': '事実に誤りがある回答数', 'gate_accepted': '構造検証の通過数', 'wrong_accepted': '誤った回答の通過数', 'wrong_blocked': '誤った回答の要確認数', 'correct_blocked': '正しい回答の要確認数', 'requires_review_including_invalid': '要確認数（無効回答を含む）', 'case': 'ケース', 'repeat': '試行', 'facts': '判定した事実', 'gate': '構造検証', 'issues': '問題・停止理由'}
TRANSLATIONS = {'Steering と構造検証を分けて評価する': 'Steering と構造検証を分けて評価する', 'WAF 判定の検証結果': 'WAF 判定の検証結果', '保存された API 応答に基づく結果です。対象は指定した合成ケースで、実環境の動作は未検証です。プログラムが検証するのは構造化された事実です。説明の正しさと根拠が結論を支えるかは人による確認が必要です。ソース抜粋はプログラムが読み取ったもので、モデルが生成した引用ではありません。': '保存された API 応答に基づく結果です。対象は指定した合成ケースで、実環境の動作は未検証です。プログラムが検証するのは構造化された事実です。説明の正しさと根拠が結論を支えるかは人による確認が必要です。ソース抜粋はプログラムが読み取ったもので、モデルが生成した引用ではありません。', '「事実に誤りがある回答数」は1項目以上の誤りを含む回答です。「誤った回答の要確認数」は検証により人の確認へ回された数です。「正しい回答の要確認数」は事実が正しくても根拠の位置などの検証に通らなかった数で、確認作業のコストを表します。有効回答がない場合、正答率は算出できません。構造検証の通過数 ÷ 予定回答数が通過率です。': '「事実に誤りがある回答数」は1項目以上の誤りを含む回答です。「誤った回答の要確認数」は検証により人の確認へ回された数です。「正しい回答の要確認数」は事実が正しくても根拠の位置などの検証に通らなかった数で、確認作業のコストを表します。有効回答がない場合、正答率は算出できません。構造検証の通過数 ÷ 予定回答数が通過率です。', '試行ごとの結果': '試行ごとの結果', 'プログラムが読み取ったソース抜粋（根拠の妥当性は要確認）': 'プログラムが読み取ったソース抜粋（根拠の妥当性は要確認）', '回答停止状态: ': '応答の停止理由: ', 'API失败或尚未执行': 'API エラーまたは未実行', '格式失败: ': 'JSON 形式エラー: ', '事实不符: ': '事実の不一致: ', '核验器不支持: ': '検証プログラムの対象外: ', '行号错误': '行番号の範囲が不正', '缺少应用或配置的有效引用': 'アプリまたは設定の有効な根拠位置が不足', '输出结构不匹配': '出力構造が不一致', '事实字段不匹配': '事実フィールドが不一致', '需要布尔值: ': '真偽値が必要: ', '枚举值错误': '列挙値が不正', '依据/说明格式错误': '根拠または説明の形式が不正', '证据只应含文件和起止行号': '根拠にはファイル名と開始・終了行番号のみ指定可能', '证据字段类型错误': '根拠フィールドの型が不正', 'STRUCTURED_FACTS_VERIFIED': '構造化された事実を検証済み', 'NOT_EVALUATED': '未評価', 'REVIEW_REQUIRED': '人による確認が必要', 'content_filtered': 'content_filtered（コンテンツフィルターによる停止）', 'max_tokens': 'max_tokens（出力上限による打ち切り）', 'guardrail_intervened': 'guardrail_intervened（Guardrail による停止）', 'request_matches_rule': 'リクエストがルールに一致する', 'waf_associated': 'WAF が対象 Stage に関連付けられている', 'inspection_field': '検査位置', 'action': 'ルールのアクション', 'request_blocked_by_config': '静的設定上リクエストを拒否する', 'runtime_verified': '実環境で動作確認済み', 'True': 'はい', 'False': 'いいえ'}
def jp(value):
    if value in LABELS: return LABELS[value]
    for old,new in sorted(TRANSLATIONS.items(),key=lambda item:-len(item[0])):
        value=value.replace(old,new)
    return value

def evaluate(out):
    m=json.loads((out/"manifest.json").read_text())
    if m["dryRun"]: raise ValueError("dry-run 没有模型回答，不能作为实验结果")
    truth=json.loads((out/"ground_truth.json").read_text()); rows=[]
    for g,c,n in m["runOrder"]:
        prefix=out/f"{g}-{c}-{n}"; row={"group":g,"case":c,"repeat":n,"valid":False,"correct":False,"correct_fields":0,"gate":"NOT_EVALUATED","issues":""}
        if not prefix.with_suffix(".response.json").exists(): row["issues"]="API失败或尚未执行"
        else:
            try:
                response=json.loads(prefix.with_suffix(".response.json").read_text())
                raw="\n".join(b["text"] for b in response["output"]["message"]["content"] if "text" in b)
                obj=parse(raw,response.get("stopReason"));sources=json.loads(prefix.with_suffix(".sources.json").read_text())
                row.update(valid=True,correct_fields=sum(obj["facts"][k]==truth[c][k] for k in FIELDS),facts=obj["facts"])
                row["correct"]=row["correct_fields"]==len(FIELDS)
                check=gate(obj,sources); row["gate"]=check["status"]; row["issues"]="; ".join(check["reasons"])
                prefix.with_suffix(".gate.json").write_text(json.dumps(check,ensure_ascii=False,indent=2))
            except ResponseStopped as e: row["issues"]="回答停止状态: "+str(e.reason)
            except (ValueError,KeyError,TypeError) as e: row["issues"]="格式失败: "+str(e)
        rows.append(row)
    summaries=[]
    for g in sorted({r["group"] for r in rows}):
        rr=[r for r in rows if r["group"]==g]; valid=[r for r in rr if r["valid"]]; accepted=[r for r in valid if r["gate"]=="STRUCTURED_FACTS_VERIFIED"]
        summaries.append({"group":g,"planned":len(rr),"valid":len(valid),"correct_fields":sum(r["correct_fields"] for r in valid),"total_fields":len(valid)*len(FIELDS),"raw_all_correct":sum(r["correct"] for r in valid),"raw_wrong":sum(not r["correct"] for r in valid),"gate_accepted":len(accepted),"wrong_accepted":sum(not r["correct"] for r in accepted),"wrong_blocked":sum(not r["correct"] and r["gate"]=="REVIEW_REQUIRED" for r in valid),"correct_blocked":sum(r["correct"] and r["gate"]=="REVIEW_REQUIRED" for r in valid),"requires_review_including_invalid":len(rr)-len(accepted)})
    (out/"summary.json").write_text(json.dumps({"summary":summaries,"rows":rows},ensure_ascii=False,indent=2))
    cols=list(summaries[0]); table="<tr>"+"".join("<th>"+html.escape(jp(k))+"</th>" for k in cols)+"</tr>"+"".join("<tr>"+"".join("<td>"+html.escape(str(s[k]))+"</td>" for k in cols)+"</tr>" for s in summaries)
    details="".join("<tr>"+"".join("<td>"+html.escape(jp(str(r.get(k,""))))+"</td>" for k in ["group","case","repeat","valid","facts","gate","issues"])+"</tr>" for r in rows)
    page="<!doctype html><html lang='ja'><meta charset='utf-8'><title>WAF 判定の検証結果</title><style>body{font:16px system-ui;margin:30px}table{border-collapse:collapse;margin:20px 0}td,th{border:1px solid #bbb;padding:8px;vertical-align:top}th{background:#eee}</style><h1>Steering と構造検証を分けて評価する</h1><p>保存された API 応答に基づく結果です。対象は指定した合成ケースで、実環境の動作は未検証です。プログラムが検証するのは構造化された事実です。説明の正しさと根拠が結論を支えるかは人による確認が必要です。ソース抜粋はプログラムが読み取ったもので、モデルが生成した引用ではありません。</p><p>「事実に誤りがある回答数」は1項目以上の誤りを含む回答です。「誤った回答の要確認数」は検証により人の確認へ回された数です。「正しい回答の要確認数」は事実が正しくても根拠の位置などの検証に通らなかった数で、確認作業のコストを表します。有効回答がない場合、正答率は算出できません。構造検証の通過数 ÷ 予定回答数が通過率です。</p><div style='overflow:auto'><table>"+table+"</table></div><h2>試行ごとの結果</h2><table><tr>"+"".join("<th>"+html.escape(jp(k))+"</th>" for k in ["group","case","repeat","valid","facts","gate","issues"])+"</tr>"+details+"</table>"
    page += "<h2>プログラムが読み取ったソース抜粋（根拠の妥当性は要確認）</h2>"
    for rr in rows:
        gp=out/f"{rr['group']}-{rr['case']}-{rr['repeat']}.gate.json"
        if rr["valid"] and gp.exists():
            for e in json.loads(gp.read_text())["resolved_evidence"]:
                title=f"{rr['group']}-{rr['case']}-{rr['repeat']} / {e['file']}:{e['start_line']}-{e['end_line']}"
                page += "<h3>"+html.escape(title)+"</h3><pre>"+html.escape(e["source_text"])+"</pre>"
    (out/"report.html").write_text(page)
    with (out/"manual-review.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["group","case","repeat","explanation_correct_yes_no_unknown","reason"])
        w.writerows([r["group"],r["case"],r["repeat"],"",""] for r in rows)
    print(json.dumps(summaries,ensure_ascii=False,indent=2)); print(out/"report.html")
    return summaries
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("directory",type=Path);evaluate(p.parse_args().directory)
