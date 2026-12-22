# Casework staff guide

This guide covers the staff workspace for Public Records Act casework. The
system keeps legal status, message transport, personal read state, and team
work disposition separate. A convenient UI action never changes another one
by implication.

## Start on Today

The menu has three stops: **Today**, **New request**, and **Settings**.

**Today** lists every open case once, most urgent first: late cases on top,
then by the date each one is due next. Each row shows the case's title, its
number and requester, and one button: the next step for the stage the case is
in, such as *Send acknowledgment*, *Set the scope*, *Review 40 records*, or
*Close the case*. The button opens the case where that step is done. A grey
button means the case is waiting on the requester.

Above the list, small links name work that is not on a case yet: email with
no matching request, email that couldn't be read, letters that bounced, and
decisions waiting for a person. Each opens the Email tab or the Decisions page
that handles it.

The search box finds any case, open or closed, by number, requester, or words
in the request.

**New request** logs a phone, mailed, or in-person request. **Settings** holds
configuration and, under *Reports*, JLARC reporting, the audit log, and the AI
evaluation and agreement reports. District settings opens on *Main* -- the AI
switches, the day-5 safety net, the AI models (picked from the approved list),
and the trust ladder -- with every other limit and timeout under *Advanced
settings*; the search box finds any of them. Review, Decisions, and Oversight open from
their links on Today and Settings. Old Inbox links and bookmarks open the
Requests or Email page that does that job now.

## Requests

The menu is **Today · Requests · Email · New request · Settings**.

**Requests** lists every request, open ones by default, soonest due first,
with requests that have new requester email flagged at the top. The status
box switches to closed requests, every status, or one status. The filters
above the list narrow it to what needs doing, each with the count of open
requests it holds:

- **5-day response due**: received requests with no delivered RCW 42.56.520
  response. A draft or an approval does not satisfy the deadline; only a
  confirmed delivery does. Each case's Intake stage shows the steps left.
- **New email**: requests with a requester email nobody has handled. Read and
  handle it on the request's Messages tab.
- **Unpaid fee**: a fee or deposit unanswered for thirty days.
- **Assigned to me**: requests you own or have work assigned on.

Tick requests to act on several at once: **Deny as bot requests** sends each
an RCW 42.56.080(3) denial from the named template and closes it as denied in
one click; **Draft notices for these cases** drafts a completion closure or a
general notice for each, to read and send together.

## Email

**Email** holds mail that came in but is not on a request yet, in three tabs:
**No matching request**, **Couldn't be read** (the parser refused it; *Review*
shows its headers and text from the stored copy, with attachments named but
never opened), and **Bounced** (our letters that did not deliver). In *Review*,
an email that is not on a case yet goes to one place: **Add to a case** (by
request number, including a closed one) or **Open a new request** (the sender,
or a forward's original sender, becomes the requester and the email text the
request). A held email is taken off hold first: the parser is tried again,
and if it still refuses, the text you read is filed and its attachments stay
with the held original. Each step needs a reason and is audited
(`inbound.held_message_released`, `request.opened_from_email`). Every row
can be ticked and dismissed as not a request. The menu badge is the total
waiting across the three. An Application Admin sees only **Bounced**, with no
requester or message content.

Each row also carries the dispositions an officer needs:

- **Open case** goes to that message inside its case.
- **Mark handled** and **No action** set team work state; neither changes legal
  status, and No action requires a written reason.
- **Not a records request…** appears only on a case that was auto-created from
  an unmatched email. It asks for a written reason, closes the case under the
  retained-evidence closure, and marks the row handled in the same action.
  Nothing is deleted and no requester message is sent. There is no automatic
  version of this decision and none will be added.

**Prepare acknowledgment** on an *Awaiting statutory response* row opens the
case's Messages tab with the acknowledgment composer already open. The Messages
tab shows the same four-step statutory tracker as Overview, with a button for
the step that is actually outstanding: prepare the draft, review and approve
it, or open the approved message to queue it. Each remains a separate,
human-confirmed action, because a draft is not a response and neither is an
approval.


When advisory AI is on, an open case whose intake label nobody has answered
shows **AI suggests** and the label (for example "Duplicate of PRR-…") under
its subject, with a **Correct** link. Correct records that you agree and
opens the case with the matching action already filled in -- merge, add to an
existing case, or close as not a request. Nothing happens until you read and
submit that action. To disagree, open the case and choose **Not correct**.

## The Cases table

The **Cases** and **All cases** views list the cases themselves rather than the
messages on them, which is the only way to see a web-form request that has no
email row anywhere.

**Cases** lists open cases only. **All cases** opens on **All open** too; its
status menu also offers **All closed** (Fulfilled, Denied, and every Closed
status), **Every status**, and any single status. The message views (Needs
attention, Handled, All messages, and the rest) likewise show mail on open
cases by default, with a **Case state** menu for closed cases or every case.
Their chip counts are the open-case numbers.

A case with requester mail nobody has handled yet is marked the way unread mail
is marked: a dot beside the case number and a bold row. Hovering the dot, or
reaching it with a screen reader, says how many messages are waiting. The
row's **⋯** menu opens the case or marks it caught up; marking caught up
disposes every waiting requester-email row on that case at once and changes
nothing about the messages or the case's legal status. Selecting several cases
and using **Mark caught up** in the selection bar does the same for each of
them, one at a time, so each keeps its own audit entry.

Clicking anywhere in a row opens the case, and so does pressing Enter on a
focused row. A click that lands on the checkbox, a link, or the row menu
belongs to that control instead.

**Next due** is the date the case owes an answer by next, with a small label
saying under which rule:

| Label | What it means |
|---|---|
| **5-DAY** (amber) | The RCW 42.56.520 five-business-day response has not been sent. Strict liability; this is the one that is law. |
| **Estimate** | The completion date the District promised this requester. |
| **Target** | The District's own working target, 60 calendar days from the first response, used where no estimate was given. Not a statutory deadline. |
| **FERPA access** | The 34 CFR 99.10(b) 45-calendar-day access date for a parent or eligible-student matter. |

A litigation matter shows no date here: there is no requester and no statutory
clock, and counsel's date lives in the **Estimated** column instead.

**Subject** is a one-line label, never the request itself — the request wording
is the legal record and is never edited. For a Records Officer it is the AI
case title where one has been proposed, marked **AI**; for everyone else, and
for any case without one, it is the opening of the request text.

**Latest note** shows the most recent internal note, with its author and time
on hover.

Sorting a column asks the server to reorder the whole result set, not the page
on screen, and the ordering goes in the URL so a sorted list is a link you can
send to a colleague. A notice above the table says which order is showing and
offers **Restore default order**, which returns to flagged-first, then soonest
due.

## Work inside a case

A case opens on four things: when it is due (in plain words, such as "3 days
late"), its title, about two lines on what was asked, and one large button for
the next step, the same step Today shows. Records Officers see the AI title and
summary; everyone else sees the opening of the request itself. When you are
already on the stage where the step is done, the button jumps down to that work.

Under it, the **stage rail** runs the case in order: Intake, Scope, Collect,
Review, Redact, Release, Close. Each stage shows whether it is done, current,
blocked (with the reason, such as waiting on the requester's clarification or
deposit), or upcoming, and how much open work is already waiting there. The
current stage is the earliest one with open work. Every stage is shown to every
role so progress reads the same for everyone; only the stages your role may
open are links. Each stage is headed by what it asks and how much is open; its
work follows directly below.

A long request, such as a forwarded email thread, opens folded to its first
lines; **Show full request** shows all of it. The text is never edited.

- **Intake**: immutable request text, owner, deadlines, lifecycle progress,
  the intake label, intake attachments, time entries, the running log, and
  authorized legal actions.
- **Scope** (Records Officer): the scoping trail with **Re-scope**, then the
  request-intent advisory and the Vault count. Once a collection exists the
  advisory and count fold under one "Scope" step; open it to scope again.
  A Vault search can take up to four hours. To change its terms while it runs,
  choose **Stop search**, or edit the terms and choose **Stop and count these
  terms**. Stopping collects nothing, and the stop is written to the audit log.
  What you type or paste into the Vault search stays there while you work
  elsewhere, even if a newer automatic count arrives, until you count it or
  choose **Discard my changes**. It is kept only in your browser tab: signing
  out or closing the tab clears it. A search over 1,000 characters is kept
  whole, but has to be shortened or split before it can be counted.
- **Collect**: one card per collection naming its source (for example
  "Google Workspace (Gmail)"), its state, the records it created, and how many
  are still unreviewed, with **View records**, **Supersede**, and **Re-scope**
  on the card. Below the cards: collection assignments, preservation work,
  Vault handoffs, and **Upload records**. Camera exclusion remains a reasoned
  human action and footage is never auto-denied.
- **Review**: **Review one by one** (the keyboard flight) or the **Record
  list** with filters, clusters, redaction, exemption citations, and second
  review. Admins see the record list read-only. Review one by one shows each
  record as readable text under its subject (email markup removed; **t**
  switches to the page image; a document with more than one page has ← and →
  buttons, and the arrow keys, to read every page), the AI suggestion when
  there is one, and a progress bar for the whole case. **r** or **n** decides
  and moves to the next record; identical copies on the page (same text,
  subject, and sending domain) are folded into one row and decided together.
  **f** opens a full-screen focus mode (**Esc** leaves it).
  When every record has a decision the stage says *All done*, with **Go to
  Redact** (and **Nothing to redact: go to Release**). In the record
  dialog nothing is chosen until you pick an outcome, unless the AI has a
  completed suggestion.
- **Redact**: the case's AI redaction proposal groups, when there are any
  (click one to see every proposal in it on its page, select some or all, and
  accept or dismiss them together; a dismissal needs one reason),
  above the redaction workspace: the case's responsive records on the left,
  the selected record's page in the centre, and the legal basis, note, and
  **Add redaction** on the right. Drag a box over what to hide, pick the basis
  (it stays chosen for the next record), and press **Enter**. Until you add it,
  you can drag from inside the box to move it, or drag a corner or side to
  resize it; this works on an AI suggestion too. To draw a new box where one
  already sits, press **Esc** first or start outside it. **j**/**k** move
  between records, **←**/**→** turn pages, **Esc** clears a draft; zoom goes
  to 200%. The record's redactions are listed under the form with **Remove**
  (a reason is required) and **Build redacted PDF**. There is no second
  review: a redaction with its exemption citation is ready to build. AI suggestions for the record appear only when
  there are undecided ones.
- **Release**: installments, fees, packages, exemption-log readiness, and
  downloads. Opening it does not release records.
- **Close**: the read-only closure blocker report and the same closing actions
  as Intake. Opening it does not close the case.

**Messages** and **Activity** sit beside the rail rather than in it: message
work happens at every stage. Old links to the pre-rail tabs (Overview,
Collection, Records, Releases) still work and open the stage that now holds
that work.

The description on Intake is the legal record of what was requested and is
never edited after intake. Clarification creates new evidence instead.

### Closing a case

**Close case…** on Intake and Close is available to everyone who works cases here, not
only Records Officers. It records one of two endings — *Closed – Withdrawn* or
*Closed – Abandoned* — and requires a written reason, which goes on the
timeline and into the audit trail under your name. If the case is awaiting
clarification, closing it cancels the open cycle at the same moment and
fabricates no response.

**Change status** is a different control and stays with the Records Officer:
it moves a case between working states, and it does not offer withdrawal or
abandonment. Fulfilment, denial, no responsive records, closing an email as
not a records request, and reopening a closed case all remain Records
Officer decisions.

### Uploading records to a case

When you already have the files — a department emailed them, a custodian
handed over a drive, you scanned a paper file — use **Upload records** at the
**Collect** stage. It is a Records Officer action; liaisons and admins see the
stage without the button.

Choose one or more files and select **Upload**. Each file is scanned for
malware and stored unchanged before it appears in the list as an
**Unreviewed** record with source system `upload`, ready for the same review,
redaction, and release steps as anything Vault collected. The dialog then
shows what happened to each file:

- **Added** — the file is now a record on this case.
- **Already on this case** — a byte-identical file is already here, so no
  second copy was made.
- **Rejected: malware detected** — nothing was kept.
- **Rejected: scanning unavailable** — the scanner could not be reached, so
  the file was refused rather than accepted unscanned. Try again later, and
  tell the application administrator if it persists.
- **Rejected: empty file** — the file had no content.
- **Not added: case was closed** / **Not added: no longer authorized** — the
  case closed, or your Records Officer role was removed, while the upload was
  running. Files listed as **Added** before that point stay on the case; the
  rest were not added.

The district sets how many files one upload may carry and how large each file
and the whole upload may be (Configuration > District settings, under
Records handling). An upload over a limit is refused as a whole before
anything is stored. A closed case does not take new records: reopen it first.
Each added record is written to the audit log under your name with the file
name, size, and SHA-256 digest; the record's custodian stays blank because it
names where a record was found, not who uploaded it.

### Deciding every record a filter matches

On the **Review** stage's **Record list**, filter to the set you mean (for example one sender
domain, or the **Unreviewed** state) and choose **Select all N matching**,
then an outcome and **Review all matching**. The confirmation shows how many
records the outcome will change and lists any it will skip (withheld,
duplicate, superseded, already decided, or carrying active redactions). If
the matching records change before you confirm, the decision is refused and
the count is shown again. Each record is audited in your name.

### Superseding an over-broad Vault collection

A Vault export can bring in far more mail than the request asked for. When
that happens, choose **Supersede** on that collection's card on the
**Collect** stage. It is a Records Officer action, available once the
collection has finished, and needs a written reason of at least 20
characters. The reason is kept in the audit log and the case timeline, so
describe the scope problem without naming students or quoting records.

Every record from that export that nobody has reviewed yet leaves the review
queue, the work counts, and the release list. Nothing is deleted: the records
stay on the case under the **Superseded** filter in the **Record list**, and
any of them can still be reviewed one at a time. Records a reviewer already
decided are not changed. A later collection that finds one of the same
messages puts it back in review as **Unreviewed**. Superseded records count as
decided for a no-records closure. The supersession, every record it moved,
your reason, and the count are written to the audit log under your name.

### The district knowledge pack

**Configuration > Knowledge** (Records Officers only) holds what you know
about where district records live, so the intent advisory scopes a search the
way you would:

- **Role accounts**: which district account held a role, such as a school's
  principal or the HR director, and from when until when. Leave a date blank
  for an open end. Ranges for one role may overlap, for a handover or shared
  role; the advisory is given every holder.
- **Noise senders**: sender domains, addresses, and mailing lists that are
  district mass mail. The advisory is told never to search for them.
- **System search notes**: how each registry system is actually searched, in
  your own words. Re-seeding the registry never changes them.

Every add, edit, and removal is written to the audit log under your name. The
pack is advisory input only: it routes nothing, holds nothing, and reaches no
requester. Use role titles and district accounts, never student names.

### An email that belongs to a case you already have

When a requester follows up from a fresh email thread, intake opens a new case
for it rather than guessing which existing case it belongs to. When you
recognize the real case, use **Add to an existing case…** — from the
auto-created case's Overview. Give the case number and say why.

That is one action, not two: the message and all of its attachments move to
the case you name, and the leftover case closes as not a records request with
your reason and the destination case number on its timeline. Nothing is
deleted and no requester message is sent. If either half cannot be done,
neither is.

### Internal notes

Every case has an **Internal notes** panel on Overview: what you did, who you
spoke to, what the case is waiting on. Anyone who can open the case can write
one, and the newest one shows in the Cases table so the next person scanning
does not have to open anything to find out what happened last.

Three things are worth knowing before you write one:

- **It is never sent.** No letter, production, or export includes a note.
- **It cannot be edited or deleted.** A note records what somebody knew and
  when. Correct one by writing another that says so, the way you would in a
  paper case file.
- **It may itself be a public record.** "Internal" means it is not part of
  this case's response to this requester — not that it is confidential. A note
  about a public records request is very likely disclosable on a request for
  it. Write it so you would not mind reading it back.

The running log beside it records what the *system* did; notes record what the
*people* did.

## Read and handle messages

Message search and filters are server-side. At most 50 summaries are mounted at
once; use **Load more** and **Show newer** to move between bounded pages. A full
message body is fetched only after selecting its summary.

Compose offers a **Submission receipt (courtesy)**. It confirms to the
requester that the District received the request; it is explicitly not the
five-business-day response and does not change the deadline or the request
status. Only one may exist per request. Authored message types (general,
responsive records, closure, denial) offer **Start from district template**,
which fills an editable starting point that you remain the author of.

The labels answer different questions:

| Label | Meaning |
| --- | --- |
| New / Read | Your personal receipt state. It does not affect teammates. |
| Needs attention | The team still has an active next action. |
| Waiting | The team is blocked on an external or later event. |
| Handled | The team action is complete. |
| No action required | A reversible Records Officer decision with a category and substantive reason. |
| Draft / Approved / Queued / Sent / Failed / Cancelled / Received | Message transport evidence, not request lifecycle. |

Use **Mark read** or **Mark unread** for your personal state. Use **Set waiting**,
**Mark handled**, or **Reopen team work** for shared disposition. **No action
required** is Records Officer-only, requires a substantive reason, and can be
reopened. None of these actions changes the request's legal status.

New arrivals are staged. The polite announcement says how many are available,
and **Show new messages** applies them when you choose. Your focused message,
selection, and scroll position remain stable until then.

## Keyboard and assistive technology

Use **Skip to main content** to bypass navigation. All shell links, queue
filters, summaries, actions, tabs, and dialogs support ordinary Tab,
Shift+Tab, Enter, Space, and Escape behavior. The selected queue and message
also have non-color state through `aria-pressed`, text, borders, and badges.

Dialogs move focus to their first field, keep focus inside while open, close
with Cancel or Escape when safe, and restore focus to the trigger. Validation
errors receive focus through the shared error presentation. At 200% zoom and a
320 CSS-pixel viewport, use the responsive menu and normal vertical scrolling;
horizontal page scrolling is not required.

## Compatibility links and help

Existing scoped bookmarks for Tasks, Preservations, Record items,
Installments, Time entries, and Correspondence redirect to the canonical case
tab while preserving validated filters or selection. Back and Forward remain
usable because obsolete routes are replaced in browser history.

If an action is missing, first confirm the signed-in role and the case tab. A
Not Authorized page is a server-enforced boundary, not a navigation problem.
For failed message transport, use Configuration → Correspondence operations;
for legal or statutory judgment, hand the case to a Records Officer.
