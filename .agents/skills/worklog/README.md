# worklog：自動整理每週工時點數

在 Claude Code 或 Codex 輸入 `/worklog`，它會蒐集你這週做了什麼、換算成點數，寫進團隊共用的 Google Sheet。你只需要在 Sheet 上檢查、微調。

- 1 點 ≈ 1 小時，點數是估算值，可以隨時在 Sheet 上改。
- 時區一律使用台北時間（Asia/Taipei），每週從週一到週日。
- 已經寫入的列不會被覆蓋，重跑是安全的。

## 目前會抓取的來源

| 來源 | 抓什麼 | 怎麼算點數 | 類別 |
|---|---|---|---|
| GitHub merged PR | 你在整個組織內、該週 merge 的 PR | 有填「預估點數」就用它，否則依標題前綴固定點數 | 開發／維護／部署 |
| GitHub PR review | 你該週在別人的 PR 上提交的 review（同一個 PR 只算一列） | 每個 PR 0.5 點 | 開發 |
| Google 行事曆 | 有時間的事件，你是主辦人或受邀者且沒有拒絕 | 事件時長，以 0.5 點為單位四捨五入 | 規劃／其他 |
| 手動補充 | 沒有 PR 或行事曆紀錄的工作，例如寫規格、訪談、文件 | AI 估算建議點數（無依據時預設 1 點），經你確認後寫入 | 規劃／文件 |

補充說明：

- **行事曆**：不看參與者和標題，一律先寫入。沒開成或不算工作的事件（例如訂飲料）請在 Sheet 勾「取消」。全天事件、已拒絕、已取消的事件不會寫入。
- **預估點數**：PR 正文或關聯 issue 的「預估點數」欄位是數字時才採用；「待估」或沒有這欄，回到固定點數。
- **手動補充**：你可以請 AI 從本機的 Claude Code／Codex 對話紀錄整理候選項目。AI 會依對話內容和規模估算建議的類別與點數（這是估算，不是量測的工時），列給你看；每一項都要你確認或調整後才會寫入。
- 完整的配點、類別判斷和會議規則見 [rules.md](rules.md)。

### 想增加其他來源（例如 Jira）

歡迎發 PR 到這個 repo。一個新來源需要：

1. 在 [SKILL.md](SKILL.md) 的「流程」加一步，說明怎麼抓資料。
2. 每一列有穩定的 `key`，格式 `<來源>:<唯一識別>`，例如 `jira:ABC-123`。key 是去重的依據，同一成員的同一個 key 只會寫入一次。
3. 在 [rules.md](rules.md) 補上類別判斷與點數規則。
4. 在 `source` 欄使用新的來源名稱，`link` 欄放原始網址。

## 事前準備（每位成員做一次）

1. 安裝並登入 GitHub CLI 與 Google Workspace CLI：

   ```
   gh auth login
   gws auth login        # 需包含 spreadsheets、calendar
   ```

2. 把這個 skill 放進你的 agent 讀得到的位置。Claude Code 例：

   ```
   git clone https://github.com/jamielee1999/skills-for-work.git
   ln -s "$PWD/skills-for-work/.agents/skills/worklog" ~/.claude/skills/worklog
   ```

3. 在 `~/.zshrc` 設定兩個環境變數，然後重開終端機：

   ```
   export WORKLOG_MEMBER="你的顯示名稱"   # 寫入 member 欄
   export WORKLOG_SHEET_ID="<團隊 Sheet 的 ID>"
   ```

   Sheet ID 是網址 `/spreadsheets/d/` 後面、下一個 `/` 之前那一段。`WORKLOG_MEMBER` 必須和 `tab_requests.py` 的 `MEMBERS` 清單一致。

4. 確認你對該 Sheet 有編輯權限。

新成員第一次使用前，請先發 PR：在 `tab_requests.py` 的 `MEMBERS` 加上你的名字，並在 `Summary` 的「各成員累計」與「各成員 × 週別」兩張表各補上你。

## 每週怎麼用

1. 在 Claude Code 或 Codex 輸入 `/worklog`。預設是「本週」，也可以說「上週」、「今天」或指定日期範圍。
2. AI 會建立該週分頁（沒有的話）、寫入新的列、依日期排序，並核對 `Summary` 的總計。
3. 看它的回報：寫入了幾列、各類別有效點數、被略過的事件，以及內容和 Sheet 不同的列（只報告，不覆蓋）。
4. 到 Sheet 檢查，需要的話調整點數或類別，並勾「取消」排除不算工作的列。
5. 有手動補充的工作（規格、訪談、文件），告訴 AI 項目、日期和大概的工時。

## 在 Sheet 上做什麼

每週一個分頁，名稱像 `2026-W50 (12-07一~12-13日)`，最新一週排在 `Summary` 後面：

![分頁順序：Summary 在最前面，其後是最新一週](images/tabs.png)

週別分頁每列是一筆工作。`source` 標示來源，`category` 有顏色，勾右邊的「取消」整列會變灰加刪除線（下圖第 9 列）：

![週別分頁：每列一筆工作，已取消的列為灰色刪除線](images/week-tab.png)

`Summary` 分頁最上方是各成員在各週別的有效點數（已排除取消），往下還有各週 × 類別、各成員累計：

![Summary：各成員 × 週別](images/summary.png)


- **調整點數、類別、標題**：直接改。重跑時已存在的列不會被覆蓋。
- **排除不算工作的列**：勾右邊的「取消」，整列會變灰加刪除線。Summary 會自動排除。重跑不會再把它加回來。
- **Summary 分頁**：彙整各成員、各週別、各類別的有效點數（已排除取消）。最新一週的分頁會排在 Summary 後面。

## 常見問題

- **`WORKLOG_MEMBER` 沒設定**：AI 會停下來請你設定，不會用 GitHub 帳號代替。
- **我的 PR 沒出現**：確認 merge 時間落在該週（台北時間），且作者是你。
- **會議沒出現**：確認你沒有拒絕，且不是全天事件。
- **數字和 Summary 不一致**：AI 會在回報最前面標出兩個數字，請告知維護者檢查 Summary 的公式。
