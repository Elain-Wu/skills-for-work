# worklog 設定（每位成員一次）
```
gh auth login
gws auth login        # 需含 spreadsheets、calendar
export WORKLOG_MEMBER="Jamie"   # 顯示名稱，寫入 member 欄
export WORKLOG_SHEET_ID="11QVw5xJWdjWyIVDThwwzFAgiskcbkKs7nh1iXvWiCaE"
```
並確認自己對該 Sheet 有編輯權限。每週一個分頁（`YYYY-Www`），由 skill 自動建立。

`Summary` 分頁彙整各週與各成員點數（已排除勾「取消」的列）；新週分頁的名稱要貼進 `Summary` 的「工時點數彙整」表週別欄第一個空格（細節見 SKILL.md）。
新成員：在 `tab_requests.py` 的 `MEMBERS` 加名字，並在 `Summary` 的「各成員累計」與「各成員 × 週別」兩張表各補上該成員。
