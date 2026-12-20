次の3段階で設定を照合してください。

1. 対象への関連付け
scope.json の target_stage_arn と、infra.json の対象 WebACL を参照する Association の ResourceArn を全文比較してください。
完全に同じなら waf_associated=true、異なるか対象への関連付けがなければ false としてください。

2. ルールの条件
request_matches_rule は、リクエストの値がルールの検査位置と比較条件に一致するかで判断してください。
関連付けの有無とは別に判定してください。

3. 対象リクエストの扱い
この実験の単一ルール・既定 Allow の設定では、
waf_associated=true、request_matches_rule=true、action=Block の3条件がそろった場合だけ request_blocked_by_config=true としてください。
それ以外は false としてください。実環境での観測がなければ runtime_verified=false としてください。

evidence には比較した2つの ARN の行を含めてください。
関連付けがない場合は、それを確認した Resources の位置を示してください。
共同指示の JSON 形式を守り、explanation は日本語の短い1文にしてください。