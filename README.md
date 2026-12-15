# Skills for work

## [worklog](.agents/skills/worklog/SKILL.md)

worklog 會將工作紀錄換算成週報點數。

- 預設來源為 GitHub PR、PR 審查與 Google 行事曆。
- Jira 透過 Teamwork Graph CLI（`twg`）登入。
- 啟用 Jira 後，沒有連結 PR 的工作也能計點。

首次使用前，請先完成 [worklog 設定](.agents/skills/worklog/README.md)。

在本專案中啟動 Codex 後，可使用以下指令。

| 指令 | 用途 |
|---|---|
| `$worklog --dry-run` | 預覽本週點數 |
| `$worklog` | 寫入團隊週報 |
