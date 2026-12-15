---
name: worklog
description: 蒐集使用者在指定期間的 GitHub 貢獻（整個組織）、Google 行事曆會議與選用的 Jira 工作，依 rules.md 換算工時點數並寫入團隊 Google Sheet 的當週分頁。支援 --dry-run 唯讀預覽。使用者說 worklog、記工時、計點、填本週工作、試算或預覽工時時使用。
---

# worklog

**時區一律 Asia/Taipei（UTC+8）**：所有「今天／本週」、週別、日期欄都以台北時間計算（shell 用 `TZ=Asia/Taipei date ...`）。期間預設為「本週」（週一～週日）；使用者可指定「上週」「今天」「YYYY-MM-DD ~ YYYY-MM-DD」。
設定：環境變數 `WORKLOG_SHEET_ID`、`WORKLOG_MEMBER`（顯示名稱，寫入 member 欄；缺少時請使用者設定，不要猜，更不要用 GitHub 帳號代替）。需已 `gh auth login`、`gws auth login`。`gws` 會在 stderr 印 `Using keyring backend` 一行，解析 JSON 時一律加 `2>/dev/null`。**每一列的 `member` 欄都填 `$WORKLOG_MEMBER`**。
執行輔助腳本時，請使用本 skill 目錄中的 [tab_requests.py](tab_requests.py)。配點前讀取 [rules.md](rules.md)。本機設定見 [README.md](README.md)。

## 執行模式

先判斷模式，再解析期間和查找分頁。使用者在 worklog 請求中加上獨立參數 `--dry-run`，或要求「試算」「預覽」「唯讀」「不寫入」時，整次執行皆為唯讀。參數可放在期間前後，解析日期時忽略它，未指定期間則預覽本週。其他情況沿用正式流程。

**唯讀模式優先於下方所有寫入指示**，涵蓋所有週別與來源，未啟用 Jira 或 Jira 查詢失敗時也適用。參數由本技能辨識，不傳給下游工具。

1. Sheet 只可讀取。確認週分頁不存在時，在記憶體視為空表。讀取失敗時標示無法比對，不可當作空表。不得建立分頁、補登 Summary、寫入或取消資料、排序、修改篩選與勾選框。
2. 照常蒐集、計點、比對既有列與去重。跨週預計新增的 Jira Point 也納入後續週的去重。手動補充只列候選。略過流程第 5 至 8 步中的寫入操作及「Jira 寫入與回報」第 1 至 3 項的寫入與確認，差異與來源消失只列待確認。
3. 回報標示「唯讀預覽｜實際寫入 0 筆」，分週列出預計新增項目與點數、略過、差異、待確認及錯誤。預計新增與已入帳點數分開列示。回報後結束，不轉為正式執行。

## 分頁規則
每週一個分頁，名稱 `YYYY-Www (MM-DD週~MM-DD週)`，例：`2026-W49 (11-30一~12-06日)`（ISO 週，括號內為該週週一～週日的台北日期；`TZ=Asia/Taipei date -v-mon +%G-W%V`）。分頁名稱不能含 `/`。
找分頁時只比對開頭的 `YYYY-Www`（用 `spreadsheets get` 列出分頁標題）；期間跨週時各自寫入對應週的分頁。
正式執行且分頁不存在時用下面的 `tab_requests.py` 建立，並把完整分頁名稱寫進 `Summary` 的「工時點數彙整」表週別欄（先讀 `Summary!A:A` 找標題「工時點數彙整」，從其下表頭往下找第一個空格，到「總計」列為止；彙整公式靠這欄找分頁，列數用完就先在總計列上方插列並複製公式），並寫入表頭：
`date | member | category | title | points | source | link | key | 取消`（key 在 H，建立分頁時隱藏，只給程式去重用；`取消` 在 I，是勾選框，每列寫入 JSON 布林 `false`（不是字串），會議沒開成時由成員勾選，整列變灰加刪除線）
新分頁用 `python3 tab_requests.py <sheetId> '<新分頁標題>'` 產生 batchUpdate JSON，一次建立分頁（插在 Summary 後面，最新一週在最左）及設定下拉選單、類別顏色、凍結表頭、隱藏 key 欄與取消列樣式。用 `gws sheets spreadsheets batchUpdate` 提交這份 JSON，並在 `--params` 指定 `spreadsheetId`。**append 後**從回傳的 `updates.updatedRange` 取得最後一列，再用 `python3 tab_requests.py <sheetId> --checkbox-only <最後資料列>` 產生 batchUpdate JSON，設定 I2 到該列的勾選框。勾選框套到整欄會讓空列填滿 FALSE。
`date` 欄（A）為台北時間的 `YYYY-MM-DD (週)`，例：`2026-12-04 (五)`（週一～日 = 一二三四五六日；用 `valueInputOption=RAW` 寫入以免被轉成日期）。

## 流程
1. **GitHub**：`gh api user -q .login` 取得帳號；`gh search prs --author=@me --merged-at=<週一00:00台北轉UTC>..<下週一00:00台北轉UTC>（例：2026-11-29T16:00:00Z..2026-12-06T16:00:00Z，不要只傳日期，日期會以 UTC 切） --json number,title,url,repository,labels,closedAt` 加 `--limit 100`（預設只回 30 筆）抓 merged PR（跨整個組織，不指定 repo）。PR 列：date = `closedAt`（merged PR 即 merge 時間）轉台北時間、link = PR 網址、key = `github:<PR 網址>`、類別看標題（票號如 `FIN-516 ` 先略過，再看 `feat`／`refactor` 等前綴）。點數見 `rules.md`「預估點數」：先讀 PR 正文（`gh pr view <n> -R <repo> --json body`）開頭的「預估點數」，沒有再讀 `Refs`／`Closes`／`Fixes #N` 關聯 issue 正文的「## 預估點數」段；是數字就用它，「待估」或找不到就照固定點數。把估點來源（PR／issue #N）寫進回報，不寫進 title。Review：`gh search prs --reviewed-by=@me --updated=<from>..<to>`，加 `--limit 100`，用 `author.login` 排除自己的 PR；再用 `gh api repos/<repo>/pulls/<n>/reviews` 確認「自己」在期間內確實有提交 review（`submitted_at` 轉台北時間），只算有提交者（APPROVED、COMMENTED、CHANGES_REQUESTED 都算）。同一個 PR 期間內多次 review 只記一列，date 取期間內最早一次。title 寫 `Review: <PR 標題>`，key 用 `github-review:<PR 網址>`，類別開發、0.5 點。
2. **Jira（選用）**。使用 `twg` 的目前登入身分與預設站台。找不到 `twg` 時跳過此步驟。已安裝時依下方「Jira 試算」執行。腳本先以 `twg whoami` 確認本人。未登入時跳過 Jira。不可自行啟動登入或要求 API token。
3. **行事曆**：`gws calendar events list --params '{"calendarId":"primary","timeMin":"2026-11-30T00:00:00+08:00","timeMax":"2026-12-07T00:00:00+08:00","singleEvents":true,"orderBy":"startTime"}'`，略過全天與 declined 事件（needsAction 視為有參加）。會議列：key = `calendar:<事件 id>`（用 `singleEvents=true` 回傳的 `id`，重複事件即 instance id，不是 `recurringEventId`）、link = 事件的 `htmlLink`。
4. **歸類配點**：全部依 `rules.md`：PR 固定點數（不依行數估難度）、review 0.5、會議依「會議納入條件」（被邀請且未拒絕的有時間事件都納入，不看參與者與標題）與「會議類別」、時長取事件起訖。全天、declined、cancelled 事件不寫入。**程式不判斷事件算不算工作**，一律寫入且 `取消=false`，不算工作的由成員在 Sheet 勾「取消」；勾了之後 key 仍留在表裡，重跑不會又被加回來。
5. **去重寫入**：先 `gws sheets spreadsheets values get` 讀該週分頁 `H:H` 的 key（隱藏欄也讀得到），只 append 新列（`key` = `source:連結或事件id`）。去重以 `(member, key)` 為準：同一場會議的事件 id 在所有受邀者的行事曆相同，只比 key 會漏掉自己的列，所以同時讀 `B:B` 與 `H:H`。既有列不覆蓋。Jira 的新增、差異和來源消失另依下方「Jira 寫入與回報」處理，再一起排序。
6. **取消**：成員勾選 `取消` 的列視為不計點；重跑時不要改動該欄。只有下方 Jira 來源已無工時且本人明確同意取消時，才可勾選。`Summary` 分頁已自動排除已取消的列（各週 × 類別、各成員累計），不用另外算。
7. **排序**：寫入後依 `date` 欄（A）升冪排序該分頁：`sortRange`，範圍 A2:I1000，`dimensionIndex=0`。date 欄文字以 `YYYY-MM-DD` 開頭，文字排序即日期排序。分頁若有 basicFilter（例如成員隱藏別人的列），排序不會套到全部列：先 `get` 記下 `basicFilter`，同一次 batchUpdate 依序 `clearBasicFilter`、`sortRange`、`setBasicFilter`（還原原條件）。排序後驗證不會跟著列移動，所以排序完再對 `I2:I<最後資料列>` 重新套一次 BOOLEAN 勾選框（含他人的列）。
8. **核對 Summary**：寫入與排序後，用 `gws sheets spreadsheets values get` 讀 `Summary!A:H`（`2>/dev/null`），在「工時點數彙整」表找 A 欄等於該週完整分頁名稱的那一列（其他表也會出現同名分頁，但只有這一列的 `H` 有值）。找不到就先補貼分頁名稱，再重讀。把該列 `H`（總計）與你算的本週有效點數（排除 `取消=true` 的列）比對；不一樣就在回報最前面標明「Summary 與分頁不一致」及兩個數字，不要自己改公式。
9. **回報**：Jira 依下方回報。其他來源另外列出「key 已存在但內容與你算的不同」的列（例如成員改過點數、勾了取消、改過標題），只報告、不覆蓋；去重只看 `key`，不看 title。寫入／略過筆數、各類別有效點數（排除已取消）、被略過的事件（全天、declined、cancelled）。

## Jira 試算

每個台北 ISO 週分開執行，起迄日取使用者指定期間和該週的交集。只做唯讀試算時，全流程不得建立或修改任何分頁、排序或更新 Summary。不存在的週視為空表。

- 用 `gws sheets spreadsheets get` 列出所有週分頁。以 `gws sheets spreadsheets values get` 或 `batchGet` 取本週 A:I，使用 `UNFORMATTED_VALUE` 保留數字、布林及空欄位置。其他每週讀 B:B、H:H，按同一列號配對，保留所有 Point key（含取消列）。任一週讀取不完整時暫緩 Jira，不可用空表代替失敗的查詢。
- 將本週 A:I 資料列放入 `rows`，其他週的 `[member, key]` 配對放入 `other_points`。同批跨週執行時，前面各週已採用的 Point 也要納入後續週的比對。以 JSON 從 stdin 傳給本 skill 目錄的 [jira_rows.py](jira_rows.py)。以下只示範輸入格式，實際執行須帶入查得的資料。

```sh
printf '%s\n' '{"rows":[],"other_points":[["Demo","jira:123"]]}' | python3 jira_rows.py 2026-12-07 2026-12-13
```

- 腳本透過 `twg` 唯讀查詢 Jira，依 [rules.md](rules.md) 輸出 JSON。`enabled=false` 代表未啟用，略過 Jira 的寫入及規格票限制。若 `errors` 出現「Jira 這次沒有查到」，保留錯誤原因。若整體查詢失敗或腳本未正常輸出，放棄本次所有 Jira 異動，回報第一行顯示「Jira 這次沒有查到」與原因，繼續原有 GitHub、Review、行事曆流程。單票錯誤只暫緩該票，列出原因。

## Jira 寫入與回報

1. `add` 是完整 A:I 列。寫入前再核對本週 (member, key)，Point 另核對所有週的 B、H，含取消列。只 append 沒有重複的新列，沿用 RAW、取消勾選框、排序與 Summary 檢查。未完成新成員加入流程前不得寫入。
2. `differences` 逐筆列出目前點數、重算值、差額與依據，空白或非數字的差額顯示「無法計算」。詢問本人是否覆蓋。拒絕或未回覆就保留，下次仍有差異再詢問。`missing` 是完整週查不到本人工時的列，逐筆顯示「來源已無工時」，另問是否勾選取消。不得自動填 0 或刪列。
3. 本人同意後，每次用 `gws` 重讀該週 H:H 和 B:B，依 (member, key) 唯一定位，不能沿用試算時的列號。重讀該列 A:I 核對來源、點數與取消狀態，資料已變動就重算，已取消就略過。用 `gws sheets spreadsheets values update`、`valueInputOption=RAW` 只寫該列 E 儲存格的數字。明確同意取消時只寫 I 為布林 true。寫完立即讀回該列，確認 B、H 與寫入值，若不符立即停止 Jira 寫入並回報。
4. 分列實際新增、更新、略過筆數，列出新增的票號、標題和點數供本人檢查未連結 PR 的重複風險。列出 `skipped`（含工時捨入為 0）、`pending`、`errors` 和尚未處理的差異。`comparison` 列出有連結 PR 的票、本人週工時或 Point，註明依 GitHub 規則計點。唯讀時標示預計新增，實際寫入為 0。

## 手動補充

已啟用 Jira 時，口述或從對話整理的規格撰寫須先核對規格票。沒有規格票時，提示「請開立規格票並把工時登錄在規格票上」，不寫入手動補充列。已有票先核對 Jira 計點，避免重複。未啟用 Jira 時維持原流程。

口述補充（寫規格、訪談、文件等沒有 PR 或行事曆紀錄的工作）：確認項目、日期（台北）與類別；設計文件、簡報歸規劃，操作手冊、驗證報告等交付文件歸文件，預設 1 點，工時有不同再問使用者。以 `source=manual`、`key=manual:<date>:<title>`、有網址（artifact、文件連結）放 link、`取消=false` 寫入。文件工時無法從紀錄精確量測，可依內容與規模估算建議點數，但必須標示是估算，並經使用者確認後才寫入。使用者要求時，可掃描本機 Claude Code（`~/.claude/projects/*/*.jsonl`）與 Codex（`~/.codex/sessions/`）對話紀錄，依當週有活動的 session 整理候選項目；只列候選與建議點數，經使用者確認後才寫入。

## append 指令（僅限正式執行）
```bash
gws sheets spreadsheets values append \
  --params '{"spreadsheetId":"'$WORKLOG_SHEET_ID'","range":"'"'"'2026-W49 (11-30一~12-06日)'"'"'!A:I","valueInputOption":"RAW"}' \
  --json '{"values":[[...],[...]]}'
```
