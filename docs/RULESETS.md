# 雀龍玩法擴充指南

## 玩法識別

房間、對局、AI、計分、斷線還原及重播使用相同的 `ruleset`。每個 ID 在登記表中有一個生效版本。開桌可以只提供 ID，伺服器會補上版本及手牌張數。

```json
{"type":"PRIVATE","config":{"ruleset":"hong_kong","ruleset_version":1,"hk_min_faan":3}}
```

舊資料缺少玩法 ID 時，13 張對應 `hong_kong`，16 張及未指定張數對應 `taiwan`。請勿改動這兩項舊資料的對應。明確提供了未知玩法、版本或矛盾的張數時，開桌會回傳 422。重播遇到不支援的版本會報錯。更新不相容的規則前，先提供舊版本的還原邏輯或遷移資料。現在尚未提供同一 ID 的多版本並行。

## 加入共用現有流程的玩法

以下示範沿用港牌計分但不准吃牌。此範例沒有在正式遊戲中啟用，也沒有定義任何地區的碰槓牌規則。

```python
from dataclasses import replace

from engine.rulesets.hong_kong import HONG_KONG

NO_CHI = replace(HONG_KONG, id="example_no_chi", label="禁吃示範", allow_chi=False)
```

1. 在 `engine/rulesets/` 新增模組。若要自行計分，繼承 `Ruleset` 或最接近的玩法類別，實作 `score` 和 `settle`。特殊胡牌牌型應同時實作 `extra_complete` 和 `extra_waits`，確保玩家看到的聽牌與胡牌判定一致。檢查花牌、開門、連莊、槓牌補牌、牌尾及最低分。
2. 在 `engine/rulesets/__init__.py` 匯入並呼叫 `register(NO_CHI)`。ID 一旦投入使用就應保留。後端只執行原始碼中登記的玩法。
3. `agent` 指向 `ai/agents/__init__.py` 的 `AGENT_FACTORIES`。可明確共用策略或新增工廠，輸入難度和隨機種子。用真實房規檢查 AI 能否合法出牌、過牌及達到起糊要求。訓練工具與現有模型仍分港牌、台牌兩組。
4. `settings` 選用現有開桌表單，`unit` 選擇番或台，`match_fields` 列出需要相同才准配對的房規。新欄位須加入 `RuleOptions`、`RoomConfig`、`ScoringRules` 和前端型別。跨欄位驗證放在玩法的 `validate`。若計分需要新資料，亦須傳入 `WinContext`。
5. 在根目錄執行 `.venv/bin/python -m scripts.generate_rulesets`，提交更新的 `frontend/lib/rulesets.generated.ts`。前端從這份清單建立選項。開桌偏好以 ID 分開儲存。新表單、專屬結算或按鈕仍需實作對應 UI。檢查規則說明、翻譯、報牌、邀請及手機排版。
6. 參考 `tests/backend/test_rulesets.py` 測試同張數隔離、AI、配對、房間還原及舊重播。另為新規則補計分、合法操作、整局 AI 對打和前端開桌測試。在 `frontend` 執行 `npm run verify:release`，這個指令只驗證，不部署。

## 目前範圍

共用引擎支援四人、13 或 16 張、現有牌種、順刻組合及目前的動作流程。新座位數、新牌種、不同出牌流程或結算階段需要擴充共用引擎和通訊協議。日麻還要另做立直、振聽、寶牌、王牌、役種和符數等規則。新增玩法時要保留手牌張數作發牌與排版用途，切勿用它選計分或 AI。
