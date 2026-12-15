# worklog 每週工時點數

worklog 會自動整理 GitHub、Google 行事曆和 Jira（選用）的工作紀錄，換算成每週工時點數。正式執行時，結果會寫入團隊共用的 Google Sheet。

| 操作 | 指令 |
|---|---|
| 預覽本週 | `/worklog --dry-run` |
| 預覽上週 | `/worklog 上週 --dry-run` |
| 預覽今天 | `/worklog 今天 --dry-run` |
| 預覽指定期間（按週彙整） | `/worklog 2026-12-01 ~ 2026-12-14 --dry-run` |
| 寫入本週工時 | `/worklog` |
| 寫入上週工時 | `/worklog 上週` |

在 Codex 中也可用 `$worklog` 呼叫技能。

## 事前準備

### 安裝並登入必要工具

1. 安裝 GitHub CLI，執行 `gh auth login` 登入 GitHub。
2. 安裝 Google Workspace CLI，執行 `gws auth login` 登入 Google，並確認授權涵蓋 `spreadsheets` 和 `calendar`。
### 安裝技能

使用 Codex 時，請在本專案中啟動 Codex。

使用 Claude Code 時，可用以下指令安裝。

```sh
git clone https://github.com/jamielee1999/skills-for-work.git
ln -s "$PWD/skills-for-work/.agents/skills/worklog" ~/.claude/skills/worklog
```

### 加入團隊工時表

新成員首次寫入前，請完成以下步驟。

1. 提交 PR，將你的顯示名稱加入 [tab_requests.py](tab_requests.py) 的 `MEMBERS`，並確認 PR 已合併。
2. 確認你有團隊 Sheet 的編輯權限。
3. 在 `Summary` 的「各成員累計」和「各成員 × 週別」兩張表中加入相同的顯示名稱。

### 設定環境變數

以下以 zsh 為例。請在 `~/.zshenv` 設定這兩個變數，若已有設定，請沿用原值。

```zsh
export WORKLOG_MEMBER="你的顯示名稱"
export WORKLOG_SHEET_ID="<團隊 Sheet 的 ID>"
```

- `WORKLOG_MEMBER` 必須與 `MEMBERS` 的名稱一致。
- `WORKLOG_SHEET_ID` 是試算表網址中 `/spreadsheets/d/` 與下一個 `/` 之間的字串。

開啟新的終端機後，從該視窗啟動 Codex 或 Claude Code。

## 啟用 Jira 整合（選用）

worklog 透過 Teamwork Graph CLI（`twg`）讀取 Jira。腳本需要 Python 3.9 以上版本。

1. 依 [Atlassian 官方安裝指南](https://developer.atlassian.com/cloud/twg-cli/getting-started/installation/) 安裝 `twg`。本專案已測試 1.6.0。
2. 若安裝時尚未登入，請在終端機執行 `twg login`。
3. 在瀏覽器完成 Atlassian 授權。
4. 執行 `twg whoami` 確認登入帳號。
5. 執行 `twg doctor` 確認站台為 `guoshi.atlassian.net`。
6. 在 Codex 或 Claude Code 執行 `/worklog 上週 --dry-run` 預覽結果。

worklog 使用 `twg` 目前登入的帳號，不需要另外建立 Jira API token。舊版的三個 Jira 環境變數已不再使用。

如果你尚未安裝或登入 `twg`，worklog 會略過 Jira，照常整理 GitHub 和 Google 行事曆的紀錄。

## 每週怎麼用

worklog 預設整理本週的工時。所有日期都以台北時間（Asia/Taipei）為準，每週從週一到週日。

### 預覽

加上 `--dry-run` 即可預覽所有已啟用來源的工時，即使沒有啟用 Jira 也能使用。你也可以直接說「幫我試算上週工時」或「預覽本週工時」。

預覽結果會標示「唯讀預覽｜實際寫入 0 筆」，並按週分別列出已記錄的點數、預計新增的項目與點數、既有資料的差異、略過原因及待確認項目。

![預覽示意圖。已記錄 4 點，預計新增 2 筆共 4 點，合計 8 點，未計入 Jira 待確認的 1.5 點。](images/dry-run.png)

預覽不會變更 Google Sheet。確認結果後，請另行執行正式寫入指令。例如，預覽上週工時後，執行 `/worklog 上週` 即可寫入。

### 正式執行

1. 若該週尚無分頁，worklog 會先建立分頁。
2. worklog 會將每筆新工作寫入一列，再將整個分頁的紀錄按日期排序。
3. worklog 會核對該週分頁與 `Summary` 的總計，並回報寫入筆數、各類別的有效點數及略過的事件。

重新執行時，worklog 會保留既有紀錄。若 Jira 點數有變動，或原有工時已不存在，worklog 會先詢問你是否更新點數或勾選「取消」。

## 來源與計點

1 點約等於 1 小時。完整規則見 [rules.md](rules.md)。

| 來源 | 納入範圍 | 點數 | 類別 |
|---|---|---|---|
| GitHub PR | 整個組織內由你提出且在該週合併的 PR | 預估點數或固定點數 | 開發／維護／部署 |
| GitHub PR review | 你該週在別人的 PR 上提交的 review | 同一 PR 每週 0.5 點 | 開發 |
| Jira（選用） | 未連結 PR 的票，包括你登錄過工時的票和符合條件的 SUP 票 | 優先採用你在該週登錄的工時 | 部署／維護／規劃／文件／開發 |
| Google 行事曆 | 有明確起訖時間，且由你主辦或你受邀後未拒絕的活動 | 依活動時長，以 0.5 點為單位四捨五入 | 規劃／其他 |
| 手動補充 | 訪談、文件等未記錄的工作 | 經你確認的預估點數 | 規劃／文件 |

### GitHub 和行事曆

worklog 優先採用 PR 說明中的「預估點數」。若 PR 未填寫這個欄位，worklog 會查詢關聯 Issue 的「預估點數」。沒有可用的數字時，則依類別採用固定點數。

行事曆不採計全天、已拒絕或已取消的活動。活動標題和參與者名單不影響是否採計。

### Jira

已連結 PR 的票沿用 GitHub 的計點方式，Jira 資料僅供對照。請確認預計新增的項目中，是否有與 GitHub 重複計點的工作。

#### 有登錄工時的票

所有 Jira 專案都支援按工時計點。即使你不是票的負責人，worklog 也會採計你登錄的工時。父票的工時會列為待確認。

worklog 會按週加總你在同一張票上登錄的工時，每週記錄一列。**即使只查今天，預覽和正式寫入都會採計符合查詢條件的票在整週的工時。**

每週加總後，以 0.5 點為單位四捨五入。若你在同一張票上當週累計的工時未滿 15 分鐘，worklog 只會在回報中列出，不會寫入 Sheet，也不會改採 Point 計點。

#### 沒有登錄工時的票

目前只有 SUP 專案支援按 Point 計點。符合以下所有條件時，worklog 會直接採用票上的 Point，1 Point 等於 1 點。

- 你當週沒有在這張票上登錄工時。
- 這張票目前由你負責，且在指定期間內首次完成。
- 票上已填寫 Point（含 0）。

若這張票曾由其他人負責、無法確認完成次數、重複完成、缺少 Point 或屬於父票，worklog 會將它列為待確認。同一張票的 Point 每人只計一次，即使跨週也不會重複計點。

#### 修改已登錄的工時

若根據 Jira 重新計算的點數與 Sheet 上的點數不同，worklog 會列出差額與計算依據。正式執行時，只有在你同意後才會更新 E 欄的點數。

查詢完整一週的資料時，若原本已登錄的工時不再出現，worklog 會在正式執行時另行詢問是否勾選「取消」。預覽時，上述兩種情況都只會列為待確認。

![正式執行示意圖。SUP-201 從 2 點重算為 3.5 點，差額為 1.5 點，確認前保留原值。](images/jira-update.png)

#### Jira 在 Sheet 中的紀錄方式

| 來源欄 | 採計依據 | 日期欄 | 用來辨識重複紀錄的 `key` |
|---|---|---|---|
| `jira-worklog` | 你在該票當週登錄的工時總和 | 你在該週首筆工時對應的工作日期 | `jira-worklog:<issueId>:<YYYY-Www>` |
| `jira` | 符合條件的 SUP 票上的 Point | 完成日 | `jira:<issueId>` |

### 手動補充

請告訴 AI 工作項目、日期和大概工時。你也可以請 AI 從本機的 Claude Code 或 Codex 對話中整理候選項目。

AI 會依工作內容和規模提供預估點數，缺乏估算依據時預設為 1 點。每個項目都要經你確認才會寫入。

如果你已啟用 Jira，請將撰寫規格的工時登錄在規格票上。若還沒有規格票，請先開票再登錄工時，worklog 不會將這類工作列為手動補充。

## 在 Sheet 上檢查工時紀錄

每週一個分頁，例如 `2026-W50 (12-07一~12-13日)`。最新一週排在 `Summary` 後面。

![週別分頁順序](images/tabs.png)

每列代表一筆工作。`source` 顯示工作來源，`category` 以顏色區分類別。你可以直接修改點數、類別或標題。

遇到未實際召開的會議或不算工作的活動，請勾選右側的「取消」。該列文字會變灰並加上刪除線，`Summary` 也會排除該筆點數。重新執行時，worklog 不會重複新增該列。

以下示意圖沿用預覽範例。新增兩筆工作後，SUP-201 仍保留原本的 2 點，第 9 列的站會已取消，當週有效點數為 8 點。

![週分頁示意圖。第 5 至 8 列包含 Jira 工時、行事曆、GitHub PR 和 Jira Point，第 9 列已勾選取消並顯示刪除線。](images/week-tab.png)

`Summary` 頂端顯示每位成員的每週有效點數。下方另有各週類別統計和成員累計。

![各成員的每週有效點數](images/summary.png)

## 常見問題

| 遇到的情況 | 檢查方式 |
|---|---|
| 缺少 `WORKLOG_MEMBER` | 請設定團隊使用的顯示名稱。worklog 不會代填 GitHub 帳號。 |
| 回報顯示「Jira 這次沒有查到」 | 請依回報的原因檢查登入狀態或網路連線。其他來源仍會照常處理。 |
| 我的 PR 沒出現 | 請確認你是該 PR 的作者，且合併時間落在指定期間內。 |
| 會議沒出現 | 請確認會議有明確的起訖時間、未被取消，且你沒有拒絕邀請。 |
| 總計和 Summary 不一致 | 回報開頭會列出兩個數字。請告知維護者檢查公式。 |

## 如何增加其他來源

1. 在 [SKILL.md](SKILL.md) 的流程中說明資料取得方式。
2. 為每列提供穩定的 `key`，例如 `jira:123`。同一成員的相同 key 用於去重。
3. 在 [rules.md](rules.md) 補上類別判斷與點數規則。
4. 在 `source` 欄使用新的來源名稱。
5. 在 `link` 欄放入原始網址。
6. 向本專案提交 PR。
