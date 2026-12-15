import unittest
from unittest.mock import patch

from tests.worklog.support import END, SITE, START, fixture, jira_client, jira_rows as j

URL = "https://github.com/org/api/pull/8"
OTHER = "https://github.com/org/ui/pull/8"


def pr(url=URL, title="feat: example", points=3):
    return ["2026-12-07 (一)", "Demo", "開發", title, points, "github", url, "github:" + url, False]


class Matching(unittest.TestCase):
    def setUp(self):
        f = fixture()
        self.ticket = f["search"]["issues"][0]
        self.fields = self.ticket["fields"]
        self.ticket.update(no_pr=False, logs=[], history=f["changelog"]["values"])
        self.logs = f["worklog"]["worklogs"]
        self.data = dict(rows=[], history={}, prs=[dict(row=pr(), branch="feat/sup-8")],
                         links={"SUP-8": dict(same=[URL], separate=[])}, log_ids={})

    def run_plan(self):
        with patch.object(jira_client, "twg", return_value=fixture_identity()), \
                patch.object(jira_client, "collect", return_value=(SITE, [self.ticket])):
            r = j.run(START, END, self.data, {"WORKLOG_MEMBER": "Demo"})
        self.assertFalse(r["errors"])
        self.assertIn("hold_prs", r)
        return r

    def test_verified_zero_excludes_only_same_repo(self):
        self.fields["customfield_11100"] = 0
        self.data["prs"].append(dict(row=pr(OTHER, "SUP-80 fix"), branch="main"))
        r = self.run_plan()
        self.assertEqual(r["exclude_prs"], [URL])
        self.assertEqual(r["add"][0][4], 0)

    def test_branch_is_only_a_candidate(self):
        self.data["links"] = {}
        r = self.run_plan()
        self.assertEqual(r["hold_prs"], [URL])
        self.assertFalse(r["add"])
        self.assertTrue(r["pending"])

    def test_unverified_worklog_pending_pr(self):
        self.ticket["logs"] = self.logs
        self.data["links"] = {}
        r = self.run_plan()
        self.assertEqual(r["add"][0][4], .5)
        self.assertEqual(r["hold_prs"], [URL])

    def test_distinct_scope_keeps_both(self):
        self.data["links"]["SUP-8"] = dict(same=[], separate=[URL])
        r = self.run_plan()
        self.assertFalse(r["hold_prs"] + r["exclude_prs"])
        self.assertEqual(r["add"][0][4], 2)

    def test_no_point_or_not_assignee_keeps_github(self):
        for field in ("assignee", "customfield_11100", "resolutiondate"):
            saved = self.fields[field]
            self.fields[field] = None
            r = self.run_plan()
            self.assertFalse(r["hold_prs"] + r["exclude_prs"] + r["add"])
            self.fields[field] = saved

    def test_previous_pr_equal_total_still_switches(self):
        old = pr(points=2)
        old[0] = "2026-12-01 (二)"
        self.data.update(history={"2026-W49": [old]}, prs=[])
        r = self.run_plan()
        self.assertFalse(r["add"])
        self.assertEqual(r["switches"][0]["delta"], 0)
        self.assertEqual(r["switches"][0]["previous"][0]["week"], "2026-W49")

    def test_cancelled_source_blocks_recreation(self):
        old = pr()
        old[8] = True
        self.data["rows"] = [old]
        self.assertFalse(self.run_plan()["add"])

    def test_worklog_replaces_point(self):
        point, = self.run_plan()["add"]
        self.data["rows"] = [point]
        self.ticket["logs"] = self.logs
        r = self.run_plan()
        self.assertFalse(r["add"])
        self.assertEqual(r["switches"][0]["delta"], -1.5)
        point[8] = True
        self.data["rows"].append(r["switches"][0]["replacement"])
        self.assertFalse(self.run_plan()["switches"])

    def test_moved_log_and_new_week(self):
        self.ticket["logs"] = self.logs
        old = pr()
        old[0], old[4:8] = "2026-12-01 (二)", [3, "jira-worklog", "", "jira-worklog:123:2026-W49"]
        self.data.update(history={"2026-W49": [old]}, log_ids={old[7]: ["10"]})
        r = self.run_plan()
        self.assertFalse(r["add"])
        self.assertEqual(r["moves"][0]["from_week"], "2026-W49")
        self.ticket["logs"].append(dict(self.logs[0], id="9", started="2026-12-01T09:00:00Z",
                                        timeSpentSeconds=10800))
        self.data["log_ids"][old[7]] = ["9"]
        r = self.run_plan()
        self.assertEqual(r["add"][0][4], .5)
        self.assertEqual(r["comparison"][0]["cumulative"], 3.5)

    def test_prior_worklog_cannot_be_topped_up_by_point(self):
        self.ticket["logs"] = [dict(self.logs[0], started="2026-12-01T09:00:00Z")]
        self.assertFalse(self.run_plan()["add"])

    def test_old_week_detects_move_even_when_emptied(self):
        self.ticket["logs"] = self.logs
        old, = self.run_plan()["add"]
        self.data.update(rows=[old], log_ids={old[7]: ["10", "11", "12"]})
        self.fields["resolutiondate"] = None
        for log in self.logs:
            log["started"] = "2026-12-15T10:00:00Z"
        r = self.run_plan()
        self.assertTrue(r["moves"])
        self.assertFalse(r["missing"])

    def test_deleted_all_logs_does_not_recreate_point(self):
        self.ticket["logs"] = self.logs
        old, = self.run_plan()["add"]
        self.data.update(rows=[old], log_ids={old[7]: ["10", "11", "12"]})
        self.ticket["logs"] = []
        r = self.run_plan()
        self.assertFalse(r["add"])
        self.assertTrue(r["switches"])
        self.assertFalse(r["missing"])

    def test_reverse_switch_needs_confirmation(self):
        point, = self.run_plan()["add"]
        self.data.update(rows=[point])
        self.fields["customfield_11100"] = None
        r = self.run_plan()
        self.assertEqual(r["switches"][0]["replacement"], pr())
        self.assertIn(URL, r["hold_prs"])

    def test_reverse_switch_does_not_recreate_cancelled_pr(self):
        original = pr()
        self.data["rows"] = [original]
        switch, = self.run_plan()["switches"]
        original[8] = True
        self.data["rows"].append(switch["replacement"])
        self.fields["customfield_11100"] = None

        result = self.run_plan()
        self.assertFalse(result["switches"] + result["add"])
        self.assertEqual(result["hold_prs"], [URL])
        self.assertIn("已取消", result["pending"][0]["reason"])

    def test_previous_ai_estimate_and_current_pr(self):
        old = pr()
        old[5], old[7] = "ai", "ai:SUP-8"
        self.data["history"] = {"2026-W49": [old]}
        self.fields["resolutiondate"] = None
        r = self.run_plan()
        self.assertTrue(r["switches"])
        self.assertEqual(r["hold_prs"], [URL])

    def test_cancelled_point_never_falls_back_to_pr(self):
        point, = self.run_plan()["add"]
        point[8] = True
        self.data["rows"] = [point]
        self.fields["customfield_11100"] = None
        self.assertIn(URL, self.run_plan()["hold_prs"])

    def test_prior_pr_without_detail_cannot_trigger_switch(self):
        self.data.update(prs=[], links={}, history={"2026-W49": [pr(title="SUP-8 feat")]})
        self.ticket.update(logs=self.logs, no_pr=True)
        r = self.run_plan()
        self.assertTrue(r["pending"])
        self.assertFalse(r["switches"] + r["add"])

    def test_new_work_after_completed_switch(self):
        self.ticket["logs"] = self.logs
        old = pr()
        old[8] = True
        old_log = pr()
        old_log[4:8] = [3, "jira-worklog", "", "jira-worklog:123:2026-W49"]
        self.data.update(history={"2026-W49": [old, old_log]}, log_ids={old_log[7]: ["9"]})
        self.ticket["logs"].append(dict(self.logs[0], id="9", started="2026-12-01T09:00:00Z"))
        self.assertTrue(self.run_plan()["add"])

    def test_existing_point_loses_eligibility(self):
        old, = self.run_plan()["add"]
        self.fields["resolutiondate"] = None
        self.data.update(rows=[old], links={}, prs=[])
        r = self.run_plan()
        self.assertTrue(r["pending"])
        self.assertFalse(r["add"])

    def test_two_prs_one_estimate(self):
        self.data["prs"].append(dict(row=pr(OTHER), branch="main"))
        self.data["links"]["SUP-8"]["same"].append(OTHER)
        self.fields["customfield_11100"] = None
        r = self.run_plan()
        self.assertCountEqual(r["hold_prs"], [URL, OTHER])

    def test_worklog_moved_with_replacement_already_confirmed(self):
        self.ticket["logs"] = self.logs
        dest, = self.run_plan()["add"]
        old = dest.copy()
        old[7], old[8] = "jira-worklog:123:2026-W49", True
        ids = ["10", "11", "12"]
        self.data.update(rows=[dest], history={"2026-W49": [old]},
                         log_ids={old[7]: ids, dest[7]: ids})
        r = self.run_plan()
        self.assertFalse(r["moves"])
        self.assertTrue(r["skipped"])

    def test_closed_scope_without_point_does_not_remove_pr(self):
        self.fields["assignee"] = {"accountId": "another"}
        self.data["links"] = {}
        r = self.run_plan()
        self.assertFalse(r["exclude_prs"] + r["hold_prs"])

    def test_duplicate_history_key_across_members(self):
        old = pr()
        old[1] = "Another"
        self.data["history"] = {"2026-W49": [old]}
        r = self.run_plan()
        self.assertEqual(len(r["add"]), 1)

    def test_previous_work_is_not_a_second_new_pr(self):
        old = pr()
        self.data.update(history={"2026-W49": [old]})
        self.fields["resolutiondate"] = None
        self.assertEqual(self.run_plan()["hold_prs"], [URL])

    def test_missing_prior_ids_does_not_allow_cancelled_work_to_return(self):
        self.ticket["logs"] = self.logs
        old, = self.run_plan()["add"]
        old[7], old[8] = "jira-worklog:123:2026-W49", True
        self.data.update(history={"2026-W49": [old]})
        self.assertFalse(self.run_plan()["add"])

    def test_after_point_switch_worklog_recalculates(self):
        point, = self.run_plan()["add"]
        self.ticket["logs"] = self.logs
        work, = self.run_plan()["add"]
        point[8] = True
        self.data["rows"] = [point, work]
        self.logs[0]["timeSpentSeconds"] += 3600
        r = self.run_plan()
        self.assertTrue(r["differences"])
        self.assertFalse(r["pending"])

    def test_padded_issue_without_current_activity_is_ignored(self):
        self.fields["resolutiondate"] = "2026-12-06T10:00:00Z"
        self.data.update(history={"2026-W49": [pr(title="SUP-8 feat")]}, links={}, prs=[])
        r = self.run_plan()
        self.assertFalse(r["pending"] + r["comparison"])

    def test_manual_change_cannot_hide_moved_date(self):
        self.ticket["logs"] = self.logs
        row, = self.run_plan()["add"]
        self.data["rows"] = [row]
        self.logs.pop(0)
        r = self.run_plan()
        self.assertEqual(r["pending"][0].get("new_date"), "2026-12-08 (二)")

    def test_missing_sup_field_is_unknown(self):
        del self.fields["customfield_11100"]
        self.assertEqual(self.run_plan()["hold_prs"], [URL])

    def test_replaced_ids_even_if_total_unchanged(self):
        self.ticket["logs"] = self.logs
        work, = self.run_plan()["add"]
        self.data.update(rows=[work], log_ids={work[7]: ["10", "11", "99"]})
        r = self.run_plan()
        self.assertTrue(r["pending"])
        self.assertFalse(r["add"])

    def test_cross_week_cancellation_never_appends_point(self):
        self.ticket["logs"] = self.logs
        old, = self.run_plan()["add"]
        self.ticket["logs"] = []
        old[7], old[8] = "jira-worklog:123:2026-W49", True
        self.data.update(history={"2026-W49": [old]})
        self.assertFalse(self.run_plan()["add"])

    def test_linked_pr_and_prior_point_no_worklog_in_query_week(self):
        point, = self.run_plan()["add"]
        point[0] = "2026-12-01 (二)"
        self.fields["resolutiondate"] = "2026-12-01T09:00:00Z"
        self.data.update(history={"2026-W49": [point]})
        result = self.run_plan()
        self.assertEqual(result["exclude_prs"], [URL])
        self.assertFalse(result["add"] + result["switches"])

    def test_partial_query_does_not_move_unrelated_work(self):
        self.ticket["logs"] = self.logs
        old, = self.run_plan()["add"]
        self.data.update(rows=[old], log_ids={old[7]: ["10", "11", "12"]})
        self.logs[0]["started"] = "2026-12-01T09:00:00Z"
        with patch.object(jira_client, "twg", return_value=fixture_identity()), \
                patch.object(jira_client, "collect", return_value=(SITE, [self.ticket])):
            result = j.run(END, END, dict(self.data, prs=[], links={}), {"WORKLOG_MEMBER": "Demo"})
        self.assertFalse(result["moves"] + result["missing"] + result["pending"])

    def test_multiple_confirmed_urls_same_point_once(self):
        self.data["prs"].append(dict(row=pr(OTHER), branch="main"))
        self.data["links"]["SUP-8"]["same"].append(OTHER)
        r = self.run_plan()
        self.assertCountEqual(r["exclude_prs"], [URL, OTHER])
        self.assertEqual([row[4] for row in r["add"]], [2])

    def test_cancelled_point_in_other_week_is_not_rebuilt(self):
        row, = self.run_plan()["add"]
        row[8] = True
        row[0] = "2026-12-01 (二)"
        self.data["history"] = {"2026-W49": [row]}
        self.assertFalse(self.run_plan()["add"])

    def test_two_tickets_cannot_claim_a_shared_pr(self):
        self.data["links"]["SUP-9"] = dict(same=[URL], separate=[])
        r = self.run_plan()
        self.assertFalse(r["add"])
        self.assertIn(URL, r["hold_prs"])

    def test_unavailable_pr_ticket_holds_only_that_pr(self):
        self.data["prs"].append(dict(row=pr(OTHER), branch="feature/FIN-999"))
        r = self.run_plan()
        self.assertEqual(r["hold_prs"], [OTHER])
        self.assertEqual(r["exclude_prs"], [URL])

    def test_cross_week_without_matching_ids_needs_review(self):
        self.ticket["logs"] = self.logs
        old, = self.run_plan()["add"]
        old[7] = "jira-worklog:123:2026-W49"
        self.data.update(history={"2026-W49": [old]})
        r = self.run_plan()
        self.assertTrue(r["pending"])
        self.assertFalse(r["add"])


def fixture_identity():
    return {"data": fixture()["myself"]}


class Collection(unittest.TestCase):
    def test_pr_only_looks_up_by_key_and_loads_all_weeks(self):
        f = fixture()
        issue = f["search"]["issues"][0]
        ticket = dict(issue["fields"], id="123", key="SUP-8", url=f"https://{SITE}/browse/SUP-8")
        seen = []
        def search(query, *args):
            seen.append(query)
            return [ticket] if query == "key in (SUP-8)" else []

        data = dict(rows=[], history={}, prs=[dict(row=pr(), branch="feat/SUP-8")],
                    links={"SUP-8": dict(same=[URL], separate=[])}, log_ids={})
        with patch.object(jira_client, "twg", return_value=fixture_identity()), \
                patch.object(jira_client, "search", side_effect=search), \
                patch.object(jira_client, "pages", side_effect=[[], f["changelog"]["values"]]) as pages:
            result = j.run(START, END, data, {"WORKLOG_MEMBER": "Demo"})
        self.assertIn("key in (SUP-8)", seen)
        self.assertNotIn("--started-after", pages.call_args_list[0].args)
        self.assertEqual(result["exclude_prs"], [URL])
