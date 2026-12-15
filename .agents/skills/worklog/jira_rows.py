"""Plan Jira rows for one Taipei ISO week. Never write to Sheets."""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from math import isfinite
from urllib.parse import urlsplit

TAIPEI = timezone(timedelta(hours=8))
DAY = timedelta(days=1)
POINT_FIELDS = {"SUP": "customfield_11100"}


def local_day(value):
    # Older Python versions require a colon in Jira offsets such as +0800.
    value = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", value)
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("缺少時區")
    return stamp.astimezone(TAIPEI).date()


def monday(day):
    return day - DAY * day.weekday()


def week_id(day):
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02}"


def work_key(issue_id, day):
    return f"jira-worklog:{issue_id}:{week_id(day)}"


def rounded_points(seconds):
    return ((seconds + 900) // 1800) / 2


def category(title, issue_type):
    text = title.lower()
    if any(word in text for word in ("上線", "部署", "release", "deploy")):
        return "部署"
    if issue_type.lower() == "bug":
        return "維護"
    if any(word in text for word in ("規格", "需求", "spec")):
        return "規劃"
    if any(word in text for word in ("手冊", "文件")):
        return "文件"
    return "開發"


def history_flags(history, account):
    changed = False
    resolutions = 0
    for event in history:
        for item in event["items"]:
            field = item.get("fieldId") or item.get("field")
            if field == "assignee":
                changed |= any(item[k] not in (None, "", account) for k in ("from", "to"))
            if field == "resolution" and item["to"]:
                resolutions += 1
    reasons = ["換過人"] if changed else []
    if resolutions == 0:
        reasons.append("無法確認完成次數")
    elif resolutions > 1:
        reasons.append("重開過")
    return reasons


def my_week(logs, account, start):
    first = monday(start)
    entries = {}
    for log in logs:
        if log["author"]["accountId"] != account:
            continue
        day = local_day(log["started"])
        if first <= day < first + 7 * DAY:
            entries[log["id"]] = (day, log["timeSpentSeconds"])
    return list(entries.values())


def sheet_row(issue, member, site, day, points, source):
    fields = issue["fields"]
    kind = category(fields["summary"], fields["issuetype"]["name"])
    stamp = f"{day} ({'一二三四五六日'[day.weekday()]})"
    key = work_key(issue["id"], day) if source == "jira-worklog" else "jira:" + issue["id"]
    return [stamp, member, kind, issue["key"] + " " + fields["summary"], points,
            source, f'https://{site}/browse/{issue["key"]}', key, False]


def difference(current, row, reason):
    try:
        value = float(str(current))
    except ValueError:
        value = None
    if value is not None and not isfinite(value):
        value = None
    if value == row[4]:
        return None
    return dict(key=row[7], title=row[3], current=current, proposed=row[4],
                delta=None if value is None else row[4] - value, reason=reason)


def evaluate(issue, account, member, site, start, end, logs):
    """Return a report bucket and item. Filter padded JQL matches locally."""
    fields = issue["fields"]
    kind = fields["issuetype"]
    parent = bool(fields["subtasks"]) or kind["hierarchyLevel"] >= 1
    resolved = fields["resolutiondate"]
    done = (resolved and (fields["assignee"] or {}).get("accountId") == account
            and start <= local_day(resolved) <= end)
    if not done and not any(start <= day <= end for day, _ in logs):
        return "outside", None
    point_field = POINT_FIELDS.get(issue["key"].split("-")[0])
    point = fields.get(point_field)
    seconds = sum(duration for _, duration in logs)
    info = dict(issue=issue["key"], seconds=seconds, point=point)
    if not issue["no_pr"]:
        return "comparison", dict(info, reason="另有連結 PR，依 GitHub 規則計點")
    reasons = []
    if parent:
        reasons.append("父票工時" if logs else "父票彙總 Point")
    if logs:
        amount = rounded_points(seconds)
        if not amount and not reasons:
            return "skipped", dict(info, reason="週工時四捨五入為 0")
        day = min(d for d, _ in logs)
        source, reason = "jira-worklog", f"本人本週合計 {seconds} 秒"
    else:
        if not point_field:
            reasons.append("專案未設定 Point")
        if type(point) not in (int, float) or not isfinite(point):
            reasons.append("沒有工時也沒有可用 Point")
        reasons.extend(history_flags(issue["history"], account))
        day, amount = local_day(resolved), point
        source, reason = "jira", f"{issue['key']} Point {point}"
    if reasons:
        return "pending", dict(info, reason="、".join(reasons))
    return "row", (sheet_row(issue, member, site, day, amount, source), reason)


def report(enabled=True):
    return dict(enabled=enabled, add=[], differences=[], missing=[], pending=[],
                comparison=[], skipped=[], errors=[])


def cancelled(row):
    return len(row) > 8 and str(row[8]).upper() == "TRUE"


def plan(issues, account, member, site, start, end, rows, other_points):
    result = report()
    existing = defaultdict(list)
    for row in rows:
        if len(row) >= 8 and row[1] == member and str(row[7]).startswith(("jira:", "jira-worklog:")):
            existing[row[7]].append(row)
    previous = {key for name, key in other_points if name == member}
    full = start == monday(start) and end == start + 6 * DAY
    unseen = {k for k in existing if k.startswith("jira-worklog:") and k.endswith(":" + week_id(start))}
    for issue in issues:
        key = work_key(issue["id"], start)
        try:
            if issue.get("error"):
                raise ValueError(issue["error"])
            logs = my_week(issue["logs"], account, start)
            bucket, item = evaluate(issue, account, member, site, start, end, logs)
            if logs:
                unseen.discard(key)
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            unseen.discard(key)
            result["errors"].append(dict(issue=issue["key"], reason=str(error)))
            continue
        if bucket == "outside":
            continue
        if bucket != "row":
            result[bucket].append(item)
            continue
        row, reason = item
        key = row[7]
        old = existing.get(key, [])
        if len(old) > 1:
            result["pending"].append(dict(key=key, reason="重複 key"))
        elif old and cancelled(old[0]):
            result["skipped"].append(dict(key=key, reason="已取消"))
        elif row[5] == "jira" and key in previous:
            result["skipped"].append(dict(key=key, reason="其他週已記錄"))
        elif row[5] == "jira" and work_key(issue["id"], start) in existing:
            result["pending"].append(dict(key=key, reason="已有同週工時列，需核對來源"))
        elif row[5] == "jira-worklog" and "jira:" + issue["id"] in existing:
            result["pending"].append(dict(key=key, reason="已有同週 Point 列，需核對來源"))
        elif not old:
            result["add"].append(row)
        elif old[0][5] != row[5]:
            result["pending"].append(dict(key=key, reason="來源不符"))
        else:
            change = difference(old[0][4], row, reason)
            if change:
                result["differences"].append(change)
            else:
                result["skipped"].append(dict(key=key, reason="點數相同"))
    if full:
        for key in sorted(unseen):
            old = existing[key]
            if len(old) != 1 or old[0][5] != "jira-worklog":
                result["pending"].append(dict(key=key, reason="重複 key 或來源不符"))
            elif not cancelled(old[0]):
                result["missing"].append(dict(key=key, title=old[0][3], reason="來源已無工時"))
    return result


class JiraError(Exception):
    """Abort the entire Jira plan, including any tentative additions."""


class TicketError(Exception):
    """Incomplete data for just one issue."""


class Disabled(Exception):
    """TWG is not installed or has no active login."""


def twg(*args):
    command = ["twg", "--mode", "agent", *args, "-o", "json", "--output-summary", "none"]
    try:
        proc = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL,
                              text=True, timeout=60)
    except FileNotFoundError as error:
        raise Disabled from error
    except subprocess.TimeoutExpired as error:
        raise JiraError("twg 查詢逾時") from error
    except OSError as error:
        raise JiraError("無法執行 twg") from error

    # TWG can emit structured failures on stderr. Never relay raw account data.
    try:
        payload = json.loads(proc.stdout.strip() or proc.stderr)
    except ValueError as error:
        raise JiraError("twg 未回傳有效 JSON") from error
    if not isinstance(payload, dict):
        raise JiraError("twg 回應格式錯誤")
    if proc.returncode or payload.get("error") or payload.get("ok") is False:
        info = payload.get("error") or {}
        code = str(info.get("code", "TWG_ERROR")).upper()
        if not re.fullmatch(r"[A-Z0-9_]+", code):
            code = "TWG_ERROR"
        if args == ("whoami",):
            message = str(info.get("message", "")).lower()
            if any(word in code for word in (
                "NOT_LOGGED_IN", "AUTH_REQUIRED", "NO_AUTH", "MISSING_CREDENTIALS",
                "UNAUTHENTICATED", "AUTH_MISSING", "NOT_AUTHENTICATED", "NO_CREDENTIALS",
            )) or "not logged in" in message or "no credentials" in message:
                raise Disabled
        if code in ("TWG_NOT_FOUND", "TWG_ISSUE_NOT_FOUND") or info.get("status") == 404:
            raise TicketError("找不到 Jira 票")
        raise JiraError(f"twg {code}，請用 twg doctor 檢查登入、站台及連線")
    if payload.get("errors") or payload.get("partial"):
        raise JiraError("twg 回傳部分資料")
    return payload


def pages(*args, search=False):
    """Follow TWG cursors. A final JQL page can omit pageInfo."""
    seen = set()
    records = {}
    cursor = []
    while True:
        page = twg("jira", "workitem", *args, "--first", "100", *cursor)
        data = page["data"]["issues"] if search else page["data"]
        if not isinstance(data, list):
            raise TicketError("twg 清單格式錯誤")
        for item in data:
            if item["id"] in records:
                raise TicketError("twg 分頁紀錄重複")
            records[item["id"]] = item
        info = page.get("pageInfo")
        if info is None and search:
            return list(records.values())
        if not isinstance(info, dict) or not isinstance(info.get("hasNextPage"), bool):
            raise TicketError("twg 分頁資訊不完整")
        if not info["hasNextPage"]:
            return list(records.values())
        token = info.get("nextCursor")
        if not data or not token or token in seen:
            raise TicketError("twg 分頁游標缺漏或重複")
        seen.add(token)
        cursor = ["--after", token]


def search(jql, fields="key"):
    return pages("query", jql, "--fields", fields, search=True)


def collect(start, end):
    fields = ",".join(["summary", "issuetype", "subtasks", "resolutiondate",
                       "assignee", *POINT_FIELDS.values()])
    queries = [
        f'worklogAuthor = currentUser() AND worklogDate >= "{start-DAY}" AND worklogDate <= "{end+DAY}"',
        f'assignee = currentUser() AND resolved >= "{start-DAY}" AND resolved <= "{end+DAY}"',
    ]
    candidates = {}
    site = None
    for query in queries:
        for ticket in search(query, fields):
            url = urlsplit(ticket["url"])
            if url.scheme != "https" or not url.hostname or (site and site != url.hostname):
                raise JiraError("Jira 票單站台不一致")
            site = url.hostname
            candidates[ticket["id"]] = dict(id=ticket["id"], key=ticket["key"], fields=ticket)

    keys = [issue["key"] for issue in candidates.values()]
    no_pr = set()
    for pos in range(0, len(keys), 50):
        batch = ",".join(keys[pos:pos + 50])
        query = f"key in ({batch}) AND development[pullrequests].all = 0"
        no_pr.update(item["id"] for item in search(query))

    midnight = datetime.combine(monday(start), datetime.min.time(), TAIPEI)
    lower = int(midnight.timestamp() * 1000)
    upper = int((midnight + 7 * DAY).timestamp() * 1000)
    for issue in candidates.values():
        issue["no_pr"] = issue["id"] in no_pr
        try:
            issue["logs"] = pages("worklog", "query", "--issue-id", issue["key"],
                                  "--started-after", str(lower - 1), "--started-before", str(upper))
            issue["history"] = pages("changelog", "query", "--issue-id", issue["key"])
        except (TicketError, ValueError, KeyError, TypeError, AttributeError) as error:
            issue["error"] = f"單票讀取失敗 {error}"
    return site, candidates.values()


def run(start, end, snapshot, env):
    try:
        if start > end or monday(start) != monday(end):
            raise JiraError("每次請提供同一台北週的起迄日")
        if not env.get("WORKLOG_MEMBER"):
            raise JiraError("缺少 WORKLOG_MEMBER")
        rows, other = snapshot["rows"], snapshot["other_points"]
        if not isinstance(rows, list) or not isinstance(other, list):
            raise JiraError("週報資料格式錯誤")
        account = twg("whoami")["data"]["accountId"]
        if not account:
            raise Disabled
        site, issues = collect(start, end)
        return plan(issues, account, env["WORKLOG_MEMBER"], site, start, end, rows, other)
    except Disabled:
        return report(False)
    except (JiraError, TicketError, ValueError, KeyError, TypeError, AttributeError) as error:
        result = report()
        result["errors"].append(dict(reason=f"Jira 這次沒有查到：{error}"))
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", type=date.fromisoformat)
    parser.add_argument("end", type=date.fromisoformat)
    args = parser.parse_args()
    try:
        snapshot = json.load(sys.stdin)
    except ValueError:
        snapshot = {}
    result = run(args.start, args.end, snapshot, os.environ)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
