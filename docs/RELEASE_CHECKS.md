# 雀龍發布前檢查

在 repo 根目錄執行 `cd frontend && npm run verify:release`。
正式發布使用 `npm run release:prod`，會先完成同一組檢查，再執行 Vercel production deploy。任何步驟失敗都會停止，避免跳過測試發布。

執行前先安裝專案 Python 與前端依賴，並執行 `pnpm exec playwright install chromium`。Python 使用 repo 的 `.venv`，沒有時會透過 `uv run --no-sync` 執行。

檢查順序包含後端規則與重連測試、前端 lint、型別、production build，再以 Chromium 執行目前全部 E2E。建置使用 `.next-prod`，E2E 使用 `.next-e2e`，與本機開發分開。

GitHub 的 Private table regression workflow 會在 `fork/taiwan-platform` push 時執行後端牌局測試及同一個 `verify:release` 命令。瀏覽器測試失敗時會保存 screenshot、trace 和錯誤內容 7 天。個別平台的手動部署功能仍可能繞過這個流程，日常發布應使用上述命令。

目前玩家流程包含免登入開桌、名字與房間碼加入、邀請、兩種玩法規則、手機與平板轉屏、固定廣東話報牌、結算返回，以及操作限制說明。舊測試中已隱藏的快速配對、每日補助和教練入口假設已改為目前的玩家流程，並檢查首頁繼續隱藏這些入口。

操作限制由後端規則引擎計算，只放在該座位自己的 view 中。旁觀者不會收到；前端顯示不會更改合法動作或計分。最低起糊提示只在可評估的完整胡牌牌型出現，未成牌的普通手牌不顯示推測番數。
