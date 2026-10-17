# Schedule quick fill and dialogs

This update adds a faster way to set one member's schedule, plus compact dialogs and table scrolling. It targets the previously supplied restructured project with the shared `core` app.

## Fill a member's dates

1. Open the month and choose **Edit Schedule**.
2. Click **Fill** beside the member's name.
3. Choose a regular shift, such as **8am-5pm**. The date range starts as the entire displayed month; change **From** and **To** for a shorter range.
4. Optionally select weekly rest days. For example, selecting **Sun** uses the rest-day shift on every Sunday inside the range. Leave all weekdays unchecked to use the regular shift every day. If multiple active rest labels exist, choose the one to use.
5. Review the preview. **Fill blanks only** is the default and preserves existing work, rest, leave, and inactive historical assignments. Choose **Replace dates in range** when deliberately replacing an existing pattern; the preview warns about existing dates that will change, including leave.
6. Click **Apply to row**, then adjust individual dates for exceptions.
7. Click **Save Schedule** to write the changes to the database.

The fill affects only the selected member and dates within the displayed month. Overnight shifts use their existing shift definitions. A date range cannot cross into another month. Weekly rest selection is unavailable when no active rest-day shift is configured.

**Undo fill** reverses the latest applied fill before saving. A later manual change is kept when its current value differs from the fill's applied value. Undo history is held only on the current page and is cleared when the page reloads. Leaving with unsaved changes triggers the browser's normal confirmation prompt.

## Member dialogs and other actions

- **Add member** opens the team/name dialog. Enter the same name and team to restore a previously removed member with their historical assignments.
- The **…** beside a member opens **Member options**. Apply a name change, then use **Save Schedule**. Move up/down and remove are available for the same rows as before.
- Removal asks for confirmation inside Member options and hides the active row while retaining historical assignments.
- Add, move, and remove submit immediately and reload the page. Save or undo current schedule edits before these actions; their submit buttons are disabled while edits are pending.
- **More** contains **Export CSV** and **Print schedule**.

## Scroll the table

On a mouse, drag the bar above the table or unused table space. Shift dropdowns and other controls still respond normally. You can also focus the bar/table and press arrow keys, use the scrollbars, or use a trackpad. On a touch device, swipe the table normally.

## Install the small update ZIP

Use this sequence if the shared-platform restructure is already installed. The small ZIP is a patch, not a complete replacement project.

1. Extract the ZIP into a separate folder. Finish any current schedule edits before updating the running application.
2. Copy the included `technical_schedule` folder into the project root that contains `manage.py`, allowing Windows to **merge the folders and replace the included files**. Do not delete the existing folder; the patch does not include its models, views, migrations, or other required files.
3. Copy the included `docs/schedule-quick-fill.md` if you want the guide alongside the project.
4. On the server PC, from the project root, collect the updated static files with the Python executable used by the service:

   ```powershell
   .\venv\Scripts\python.exe manage.py collectstatic --noinput
   ```

5. Restart the existing application service using your normal procedure. Refresh the browser with **Ctrl+F5**.

No database migration, dependency installation, path change, or folder deletion is required for this schedule-only patch. Your existing service, environment settings, database, and upload locations stay in place.

### Included source files

| File | Action |
| --- | --- |
| `technical_schedule/templates/technical_schedule/schedule.html` | Replace |
| `technical_schedule/templates/technical_schedule/_schedule_modals.html` | Add |
| `technical_schedule/static/technical_schedule/js/schedule.js` | Replace |
| `technical_schedule/static/technical_schedule/css/schedule.css` | Replace |
| `technical_schedule/tests.py` | Replace with the expanded regression suite |

The updated full-project ZIP also includes these files and revised project documentation. You need only the small patch if the earlier restructure is already installed.

## Verify and roll back

Try a member/date range, weekly rest days, Undo, a manual exception, Save Schedule, and table dragging. Confirm a read-only user can still view the schedule without edit controls.

To roll back the interface, restore the previous template, JavaScript, CSS, and tests from your backup; remove the added `_schedule_modals.html` if desired. Run `collectstatic --noinput`, restart the service, and refresh the browser again. Rolling back code does not undo schedule assignments you have already saved.

All 51 Django tests and 13 browser acceptance groups passed with synthetic data. See `validation-report.md` in the full source package for the environment and test coverage.
