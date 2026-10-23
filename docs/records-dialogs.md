# Records request dialogs

This update makes common request actions available without leaving the current list. It targets the previously supplied restructured project with the shared `core` app. The Schedule update remains in place.

## New request

On **Requests**, the entry form is always visible above the processing queue for Viber copy/paste. **Save request** saves and prepares the next entry, keeping the request type, date, Local and status in the browser session. The account and remarks start blank. **Ctrl + Enter** also saves. Invalid entries stay in the inline form with their original text. Editing or completing a queued request preserves any unsaved inline draft.

On a **category list**, choose **New request** to open the dialog. Fill the existing account, request type, date, Local, status, and remarks fields. The following buttons apply to that dialog:

- **Save request** saves the entry, closes the dialog, and refreshes the current list and counters.
- **Save and add another** saves the entry and opens a fresh form in the same dialog. Request type, date, Local, and status stay selected; account and remarks are cleared.
- Opening New request from a category list preselects that category's request type. Change Plan initially selects Upgrade; you can choose Downgrade.
- Duplicate and field validation errors appear inside the dialog and retain the entered values.

An entry may not appear in the current table if its date, Local, type, status, or account does not match that table's current filters. The successful save message confirms it was stored. Requests shows outstanding Processing entries regardless of date.

## View, edit, and history

Click a client name or **View** to open request details. The **Details** tab shows the request's historical account identity, full remarks, and accountability. **History** shows the newest 50 recorded activities. Activity before history tracking began is unavailable.

Users with change permission can choose **Edit request** in Details, or **Edit / Continue** in a row. Save changes to refresh the list in place. Filters, sorting, current page, and table/window scroll positions are retained. If an edit moves a request outside the active filters, that row disappears from the refreshed list as expected.

Updating remarks on a completed request preserves its original processor and completion time. A Processing-to-Completed transition records the current user; reopening clears current completion fields while retaining previous transitions in History. The shared Client identity is never renamed by editing a historical request.

Remarks-only edits log **Changed: Remarks**. In History, edited remarks read as comments: the actual remarks appear above the author, date/time stays aligned to the right, and the changed-field list appears as a small footer below the author. Audit Before/After labels are not displayed. When remarks are cleared, the deleted comment remains readable with a small `cleared` note. Created and Completed remain event entries.

Client / Account is listed when the account ID or client name actually changes. Equivalent spacing around the dash does not count as an identity change. An unchanged save creates no activity and changes no editor/timestamp. Stored audit text is preserved; older generic entries without captured remarks cannot supply their missing comment text. The active implementation map and AI handoff instructions are in [the development guide](DEVELOPMENT_GUIDE.md).

## Complete a request

Choose **Complete** in the queue or Details to mark the request Completed immediately. There is no review dialog or completion-note step. Existing remarks are preserved; use **Edit request** first when remarks need to change.

Completion records the processor/time and activity, refreshes the list and counters, and removes the request from the outstanding queue. Filters, scroll position and any unsaved inline Viber draft are retained. The button is disabled during submission; a failed save shows an error and allows retry. The same CSRF-protected POST form works without JavaScript.

If a request was already completed, a repeated completion does not replace the original processor/time or append the same note again.

The old completion-confirmation URL now displays Details for compatibility. Opening it never completes a request. The deleted `records/templates/records/dialogs/_complete.html` is no longer used. Records placeholders and validation examples use generic account/client wording.

## Dialog behavior and other controls

- Closing an edited form by Cancel, the close button, Escape, or the backdrop prompts **Keep editing / Discard changes** inside the current dialog. Navigating from an edited form to Details uses the same prompt.
- A browser leave-page confirmation protects unsaved modal input during navigation or refresh.
- Forms display loading/error feedback and block repeated submissions while a save is in progress. Connection or permission errors leave the form available for review.
- Tab and Shift+Tab stay inside the dialog. On small screens, the body scrolls while actions remain in the footer.
- **Copy** remains a direct queue action, including the fallback for internal HTTP hosts.
- **More** on category lists contains the existing filtered CSV and full filtered Print / PDF actions. Normal lists shorten long remarks to two lines; Details and print retain the full text.
- View-only users can read Details/History but cannot create, edit, or complete requests. These checks run on the server as well as controlling visible buttons.
- Ordinary full-page links/forms remain available when JavaScript is unavailable.

## Earlier dialog release: installation

This section describes the original dialog package. For the direct-completion
and generic-placeholder update, use [its installation notes](../UPDATE_DIRECT_COMPLETE_AND_PLACEHOLDERS.md).

The small `Records_Dialogs_Update.zip` is an update for an already restructured project, not a complete replacement application.

1. Extract it into a separate folder. Finish current edits before updating the running application.
2. Copy the included **records** folder into the project root containing `manage.py`. Allow folders to merge and included files to be replaced. **Do not delete the existing records folder.**
3. Merge the included **core** folder as well; it contains only the adjusted shared-shell regression test. It does not replace core application files.
4. Optionally copy the included guide into `docs`.
5. On the server PC, from the project root, collect static files using the service's actual Python executable:

   ```powershell
   .\venv\Scripts\python.exe manage.py collectstatic --noinput
   ```

6. Restart the existing application service and refresh the browser with **Ctrl+F5**.

No migration, dependency installation, path change, or folder deletion is required for this patch. Existing business URLs and direct POST operations are retained. New routes provide the New request page, request Details, and completion confirmation.

The full `ActivationRecords_Restructured.zip` also includes the Schedule and Records updates. Use the small Records patch if the restructure is already installed.

## Source map and rollback

| Purpose | Files |
| --- | --- |
| Create, edit, complete, audit writes | `records/views/requests.py` |
| Dialog response and safe return handling | `records/views/dialogs.py` |
| Public view names and routes | `records/views/__init__.py`, `records/urls.py` |
| Optional completion note validation | `records/forms.py` |
| Requests, category lists, dashboard links and standalone page | Updated files under `records/templates/records/` |
| Shared dialog layouts | New `records/templates/records/dialogs/` files |
| Load, save, refresh, copy and unsaved input handling | `records/static/records/js/requests.js` |
| Dialog, activity history and responsive styles | `records/static/records/css/requests.css` |
| Regression checks | `records/tests.py`, `core/tests.py` |

To roll back, restore the replaced files from your pre-update backup, run `collectstatic --noinput`, restart, and refresh again. Newly added dialog files can remain unused after the old views/templates are restored. Code rollback does not reverse requests, notes, or completion changes already saved to the database.

The original dialog release used synthetic data on a disposable PostgreSQL engine and Chromium on Linux. Those results describe that earlier package. The later comment-history and direct-completion updates used isolated SQLite data and Chromium/WhiteNoise; results and limits for the latest change are recorded in [its installation notes](../UPDATE_DIRECT_COMPLETE_AND_PLACEHOLDERS.md) and the changelog. The live Windows application and database were not accessed.
