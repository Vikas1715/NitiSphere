"""Single source of truth for the in-app Help Centre and docs/USER_GUIDE.md.
Run: python scripts/help_content.py  -> writes frontend/src/help/articles.json and docs/USER_GUIDE.md
Every article describes behaviour that exists in this codebase."""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
CATS = [("start", "Getting started"), ("projects", "Projects and documents"), ("stages", "The six stages"), ("reports", "Reports"),
        ("team", "Team and collaboration"), ("account", "Your account"), ("platform", "Platform, security and help")]
A = []


def art(id, cat, title, summary, body, steps=None, links=None, faq=None, tips=None):
    A.append(dict(id=id, category=cat, title=title, summary=summary, body=body, steps=steps or [], links=links or [], faq=faq or [], tips=tips or []))


art("introduction", "start", "Introduction to NitiSphere Intelligence",
    "What the platform does and how a typical assessment flows.",
    ["NitiSphere Intelligence (Intelligence. Evidence. Impact.) helps teams prepare structured, evidence-linked RIA assessments. You describe a policy or regulatory issue, upload source documents, and six specialised AI agents draft one stage each: Rationale, Objective, Appraisal, Monitoring, Evaluation and Feedback. A central orchestrator then checks consistency between the stages and drafts an indicative work plan.",
     "Uploaded documents are always the primary evidence. Every finding carries a basis tag (for example Uploaded evidence, External source, AI-generated analysis or Assumption) so reviewers can see what is supported by a source and what is not.",
     "AI output is a draft. People review, edit and approve each stage; nothing is approved automatically."],
    ["Create a project and describe the issue.", "Upload documents and run document analysis.", "Run the six stages (or one stage at a time).", "Review, edit and approve each stage.", "Generate a report and export PDF or Word."],
    [("Create a project", "/projects/new"), ("Dashboard", "/")])

art("dashboard", "start", "Dashboard overview",
    "Reading the cards, review queue, tasks and activity on the dashboard.",
    ["The Dashboard shows four counters (total, active, awaiting review, approved or completed), then the sections below.",
     "Needs your review lists stages that are waiting for review in projects where you are an owner, reviewer or admin. Select Review to open that stage. My open tasks shows tasks assigned to you, soonest due date first; overdue dates are shown in red.",
     "Stage status across projects counts how many of your projects are Not started, Running, Needs review, Completed, Approved or Failed for each of the six stages. Recent projects shows progress as approved stages out of six. Team activity lists the latest human-readable events across your projects."],
    links=[("Open the dashboard", "/"), ("My tasks", "/tasks")])

art("create-project", "projects", "How to create a project",
    "Start a new assessment.",
    ["A project holds one assessment: its documents, evidence, stage outputs, comments, tasks, reports and team."],
    ["Select Create new project on the Dashboard (or New project in the sidebar).", "Enter a project name and, optionally, the sector.", "Describe the policy or regulatory issue (see the next article).",
     "Optionally add a description, an initial prompt and extra context.", "Tick Enable external research only if you want public sources used in addition to your documents.", "Select Create project. You land on the project Overview, where you can upload documents."],
    [("New project", "/projects/new")],
    tips=["The name and issue are required. You can edit all details later from the Overview tab if you are an editor or owner."])

art("enter-issue", "projects", "How to enter a policy or regulatory issue",
    "Write an issue statement that gives the agents enough to work with.",
    ["The issue statement is the starting point for every stage. A good statement names the problem, who is affected, the sector, and the decision being considered. Two to six sentences are usually enough.",
     "Use the optional Context field for background the documents do not cover (for example a consultation deadline or a jurisdiction), and the Initial prompt field for emphasis you want every agent to keep in mind. You can also add per-run instructions when you run a stage."],
    tips=["Avoid pasting confidential personal data into these fields.", "If the evidence you upload does not support a claim, the agents flag it as an information gap or unsupported statement instead of inventing a source."])

art("upload-documents", "projects", "How to upload documents",
    "Add source material to a project.",
    ["Documents are uploaded inside a project and need editor or owner access."],
    ["Open the project and select the Documents tab.", "Drag files into the drop area or choose files. You can upload several at once.", "Each file shows a status: uploaded, extracting, extracted (or partial) or failed.",
     "When extraction finishes, select Analyse documents to build the evidence library."],
    [("Projects", "/projects")],
    tips=["A project holds up to 50 documents.", "Files are checked by type and size before they are stored. Rejected files are listed with the reason.", "Extraction runs as a background job, so you can leave the page and return."],
    faq=[("A file is stuck on Extracting.", "Extraction jobs retry automatically. If a document ends as Failed, the message beside it explains why (for example a password-protected or empty file). Re-upload a corrected copy.")])

art("file-formats", "projects", "Supported file formats",
    "Which files can be analysed and the size limit.",
    ["Supported formats are PDF, Word (.docx), plain text (.txt), CSV (.csv) and Excel (.xlsx). Older .doc and .xls files are not supported; save them as .docx or .xlsx first.",
     "The maximum file size is shown on the Documents tab (25 MB by default; the administrator can change it). Scanned PDFs without a text layer can only be read if OCR is installed on the server. The platform tells you when OCR is unavailable and the document could not be read, rather than guessing its contents."],
    links=[("Projects", "/projects")])

art("document-analysis", "projects", "How document analysis works",
    "From uploaded file to evidence items.",
    ["After extraction, each document is split into overlapping text chunks that keep their page or sheet reference. Document analysis then reads the chunks with an AI provider and records short evidence items (facts, findings and statistics), each tied to the document and page it came from and classified to the stage where it is most useful.",
     "Analysis is limited per document to keep within free AI quotas, so very long documents are sampled across their length. If the AI provider is unavailable, the project shows the failure and nothing is marked analysed. Re-run analysis once the provider recovers.",
     "When you run a stage, the platform retrieves the most relevant chunks for that stage using keyword and similarity matching, removes near-duplicates and limits how many come from one document, so a single long file cannot crowd out the rest."],
    ["Open the Documents tab.", "Wait until files show Extracted.", "Select Analyse documents.", "Open the Evidence library tab to see the results."],
    [("Projects", "/projects")])

art("evidence-library", "projects", "Understanding the evidence library",
    "Browse, filter and verify evidence.",
    ["The Evidence library lists every evidence item for the project. You can filter by stage, source type (uploaded or external) and kind (fact, finding or statistic).",
     "Uploaded items show the document name and page reference. External items show a clear EXTERNAL label, the source title and a link you can open. Items created by the Mock AI provider are labelled MOCK and must not be used for decisions."],
    tips=["Check an evidence item against the original page before relying on it. The reference tells you where to look."])

art("evidence-references", "projects", "Understanding evidence references and page numbers",
    "How a claim in a stage links back to a source.",
    ["Inside a stage, each finding shows a basis tag and, where a source exists, reference codes such as [E3] for uploaded evidence or [S2] for an external source. The Evidence references used panel at the bottom of the stage maps each code to the file name or external source.",
     "Page numbers come from the extracted text: PDFs use page numbers, spreadsheets use sheet names and Word or text files are referenced by section where available. A finding with no source cited is shown as such. Unsupported claims are downgraded to assumptions or listed under Unsupported statements to review."],
    tips=["Indian regulatory references are always marked as needing expert verification. The platform does not verify citations against official sources."])

art("six-stages", "stages", "How the six RIA stages work",
    "What each stage produces and how they connect.",
    ["The six stages are fixed and run in this order: Rationale, Objective, Appraisal, Monitoring, Evaluation and Feedback. Each has its own agent with defined sections. Later stages receive a summary of earlier ones.",
     "Each stage shows one of these statuses: Not Started, Queued, Running, Completed, Needs Review, Approved or Failed. The statuses come from the server, so they stay correct if you reload or open the project on another device.",
     "Project progress is shown as separate measures: execution (stages produced), content (stages with usable sections), review and approval. A project can only be marked Approved or Completed when all six stages are approved."],
    links=[("Projects", "/projects")])

art("run-all", "stages", "How to run all six AI agents",
    "Generate every stage in one go.",
    ["Running needs editor or owner access. The work runs as a durable background job, so it continues if you leave the page, and a notification tells you when it finishes or fails."],
    ["Open the project Overview.", "Optionally type instructions for the agents.", "Select Run all six stages.", "Watch the statuses change from Queued to Running to Completed. The page updates automatically.",
     "Open the Stages tab to read each output."],
    tips=["If an approved stage exists, you are asked whether to skip it or overwrite it with a new draft. The approved version is always kept in version history.", "If the AI provider becomes unavailable, remaining stages are marked as not run and earlier outputs are preserved."])

art("rerun-stage", "stages", "How to run an individual stage again",
    "Re-generate one stage, for example after adding evidence.",
    ["Open the Stages tab, choose the stage, add optional instructions and select Rerun stage. The new output becomes a new version; previous versions stay in Version history. Stages after it are not changed automatically, so re-run them if they depend on the change; the orchestrator flags stages that may now be out of date."],
    ["Open the Stages tab and choose a stage.", "Type optional instructions, for example 'Focus on small businesses'.", "Select Rerun stage. If the stage is approved, confirm that you want a new draft.", "Compare versions with Version history."])

art("review-edit", "stages", "How to review and edit agent outputs",
    "Read the draft, correct it and keep a trail.",
    ["Each stage shows a summary, sections with findings and basis tags, assumptions, information gaps, unsupported statements, recommendations and references. Editors and owners can select Edit output to change the text.",
     "Saving creates a new version marked as edited; the AI version is not lost. If someone else saved a newer version while you were editing, the save is refused with a message so that nobody's work is overwritten silently. Reload to see their version, then re-apply your changes."],
    ["Open the Stages tab and choose a stage.", "Select Edit output.", "Change summaries, findings, assumptions or recommendations.", "Select Save as new version."],
    tips=["Use comments on the stage to discuss changes with reviewers before approving."])

art("approve-output", "stages", "How to approve an output",
    "Who can approve and what approval does.",
    ["Reviewers, owners and admins can approve a stage. Editors cannot approve their own work. Reviewers can also select Changes requested and must write a note explaining what to change; the author is notified.",
     "Editors can select Request review, which marks the stage In review and notifies reviewers. Approved stages are protected: running the stage again asks for confirmation and never deletes the approved version. When all six stages are approved, the project itself can be set to Approved and then Completed."],
    ["Open the stage and read it.", "Select Approved, or Changes requested with a note.", "Check the stage status changes to Approved or Needs Review."],
    tips=["Outputs produced by the Mock AI provider are labelled MOCK. They are samples, not analysis."])

art("reports", "reports", "How to generate PDF and DOCX reports",
    "Create a report from approved stage outputs and export it.",
    ["Reports are built from the current stage outputs and carry the NitiSphere branding, project name, date and any mock-output notice. Each generated or edited report is a new numbered version; earlier versions are kept."],
    ["Open the project and select the Reports tab.", "Select Generate new report.", "Optionally edit section titles and text; saving creates a new version.", "Select Download PDF or Download Word.", "Reviewers can set a report to In review, Approved or Changes requested."],
    [("All reports", "/reports")],
    tips=["Generate the report after the stages are reviewed, so it reflects the latest approved text."])

art("teams", "team", "How to create and manage a team",
    "Add people to a project and choose their role.",
    ["A project's team is its owner plus the members the owner adds. The Team tab lists each person with their picture, name, role and join date. Only the owner can add people, change roles or remove them. Removed members lose access immediately and their open tasks become unassigned.",
     "People who are not on the team cannot see the project, its documents or its comments, and cannot be mentioned."],
    ["Open the project and select the Team tab.", "Add an existing user by email, or send an invitation.", "Choose a role.", "Change a role from the list, or remove the member."],
    [("Team directory", "/team")])

art("invite-member", "team", "How to invite a team member",
    "Invite someone by email.",
    ["Owners can invite any email address. The person receives a link that opens an invitation page where they accept or decline. Invitations expire after seven days by default, and a resent invitation replaces the earlier link.",
     "If the server has no email configured, the invitation is still created and the Team tab says the email was not sent, and shows a link you can copy and send yourself. The platform never reports an email as sent unless the mail server accepted it. Invitations can be revoked while pending.",
     "The invitation can only be accepted by the signed-in account with the invited email address."],
    ["Open the Team tab and select Invite by email.", "Enter the email address and choose a role.", "Select Send invitation.", "Check the invitation status: Pending, Accepted, Declined, Expired or Revoked. Use Resend or Revoke as needed."],
    tips=["If the person has no account yet, they sign up with the same email and then open the link."])

art("comments", "team", "How to comment and reply",
    "Discuss the project, a stage or a report.",
    ["Reviewers, editors and owners can comment. Viewers can read but not post. Comments can be added to the whole project or to a specific stage. Reply to start a thread, Resolve to close a discussion, Edit your own comment (it shows 'edited'), or Delete a comment you wrote. Owners can delete any comment."],
    ["Open the Comments tab, or the comments box under a stage.", "Type your comment.", "Select Post comment. Use Reply under an existing comment to answer it."])

art("mentions", "team", "How to use @mentions",
    "Notify a teammate from a comment.",
    ["Type @ in a comment box and a list of project team members appears. Keep typing to filter by name or email, move with the arrow keys and press Enter or Tab to choose. The mention is saved as a link to that person, not as plain text, so renaming a colleague later does not break it.",
     "Only people who already have access to the project appear in the list and the server rejects mentions of anyone else. Mentioned people receive an in-app notification that opens the comment. Editing a comment notifies only people newly mentioned."],
    tips=["If you delete the @name text before posting, that person is not notified."])

art("notifications", "account", "How notifications work",
    "The bell, the notification centre and what triggers a notification.",
    ["Notifications are saved on the server, so they are still there after you sign out and back in. The bell in the top bar shows the unread count and a quick list; Notifications in the sidebar opens the full centre with category filters, unread-only, mark as read or unread, delete and mark all as read.",
     "You are notified when you are mentioned, someone replies to your comment, you are invited to or added to a project, your role changes or you are removed, a task is assigned to you, a document finishes processing or fails, an AI run completes or fails, a review is requested or a stage is approved or needs changes, a project status changes, or an administrator posts an announcement. You are never notified of your own actions.",
     "Email copies are sent only if the server has email configured and your preferences allow it. Without email, everything still appears in the app."],
    links=[("Notification centre", "/notifications")])

art("notification-settings", "account", "How to customise notification settings",
    "Choose what reaches you and how.",
    ["Settings has a Notification preferences tab with a row for each kind of notification and separate switches for in the app and by email. Email frequency can be immediate, a daily digest or off. Quiet hours pause emails during the hours you choose (in your local time); in-app notifications are still recorded. Reset to defaults restores the original choices."],
    ["Open Settings and choose Notification preferences.", "Tick or untick the in-app and email boxes.", "Choose the email frequency and, optionally, quiet hours.", "Select Save preferences."],
    [("Notification preferences", "/settings?tab=notifications")])

art("profile-pictures", "account", "How to manage profile pictures",
    "Upload, crop or remove your picture.",
    ["Your picture appears on comments, tasks, mentions and team lists. If you have none, your initials are shown. PNG, JPEG or WebP up to 2 MB are accepted. You can drag and zoom to crop a square. The server checks that the file is a real image and re-saves it as a 256 by 256 PNG, which removes hidden metadata. Pictures are private: only you, people you share a project with and administrators can see them."],
    ["Open Settings, Profile.", "Select Upload picture and choose a file.", "Drag and zoom the circle, then select Save picture.", "To go back to initials, select Remove."],
    [("Profile settings", "/settings")])

art("project-history", "projects", "How project history works",
    "The activity timeline and what it records.",
    ["The Activity tab shows a readable timeline such as 'Priya added Rahul as Reviewer' or 'Completed the Appraisal stage'. You can filter by category (project, documents, AI, comments, team, reviews) and select an entry to jump to the relevant tab. The underlying audit records are kept unchanged for administrators.",
     "Version history for stage outputs and reports is separate: every AI run, human edit and report edit is saved as a new numbered version."],
    tips=["The timeline shows only what the platform recorded. It does not guess at who changed text inside a version beyond the author of that version."])

art("roles", "team", "Understanding roles and permissions",
    "What each role can do. The server enforces these, not just the buttons.",
    ["Viewer: read the project, outputs, evidence and reports. Reviewer: everything a viewer can, plus comment, request changes and approve stages and reports. Editor: upload and delete documents, edit details, run and edit stages, create tasks and reports; cannot approve their own work, manage the team or delete the project. Owner: everything, including the team, invitations and deleting the project. Admin (a platform role): can see all projects and manage users and AI providers.",
     "People without a role on a project get a 'not found' response, so the existence of private projects is not revealed. Project lifecycle changes also depend on role: editors can set Draft, Active or In review; reviewers can set In review, Changes requested, Approved or Active; owners can do all."],
    links=[("Team directory", "/team")])

art("external-research", "projects", "How to use external research",
    "Optional public sources alongside your documents.",
    ["External research is off by default. Turn it on when creating the project or from Overview. When it is on, editors can select Run external research on the Evidence library tab. Items found are labelled EXTERNAL with their source title and link. They add to, and never replace, uploaded documents.",
     "The default source is Wikipedia, which is useful for background but is not an authoritative regulatory source; the administrator can configure Brave Search or turn external search off. Always open the link and verify before relying on an external item."])

art("ai-providers", "platform", "AI provider configuration and limitations",
    "Which AI services are used and what to expect.",
    ["The platform uses Gemini first, then falls back to OpenRouter free models, and can run a built-in Mock provider for demonstrations. Free tiers have request limits, so large assessments may pause or fail with a clear message; try again later. Administrators set API keys on the server (never in the browser) and can see provider status and usage in Admin.",
     "AI output can be wrong or incomplete. The platform requires structured output, validates it, links claims to sources and downgrades unsupported claims, but it cannot verify facts against reality. Mock output is clearly labelled and is not analysis. Review everything before use."],
    links=[("Admin (administrators only)", "/admin")])

art("troubleshooting", "platform", "Common errors and troubleshooting",
    "What to do when something does not work.",
    ["Cannot reach the server: a free-tier backend can take a minute to wake up. Wait and reload. Session expired: sign in again. 403 or 'only reviewers can approve': your role does not allow the action; ask the project owner. 404 on a project: you are not on the team or it was deleted. 409 'updated by someone else': reload and re-apply your edit. 429: too many requests; wait a minute.",
     "A document Failed: read the message beside it; try another format or re-upload. AI stage Failed: the message shows the provider reason; saved work is untouched, so use Rerun stage. No picture appears after upload: reload the page. Notifications missing: check Settings, Notification preferences, and whether the category is switched off. Email not arriving: email must be configured on the server; the invitation or notification status says whether it was sent."])

art("security-privacy", "platform", "Data security and privacy guidance",
    "How your data is protected and what you should avoid.",
    ["Access is checked on the server for every request, so hiding a button is never the only protection. Files are stored privately and are downloaded only through authenticated requests or short-lived links. Passwords are handled by the authentication provider and are never stored by this application. API keys stay on the server.",
     "Uploaded text is sent to the configured AI provider to produce analysis. Do not upload material you are not permitted to share with those providers, and avoid personal or classified data. Free AI tiers may use prompts to improve their models; check each provider's terms. Delete a project to remove its documents, evidence, outputs, reports and comments.",
     "Report suspected misuse to your administrator."])

art("faq", "platform", "Frequently asked questions",
    "Quick answers.",
    ["Short answers to common questions are listed below."],
    faq=[("Can the AI approve a stage?", "No. Only a person with the reviewer, owner or admin role can approve."),
         ("Will re-running a stage delete my approved version?", "No. A new draft version is created and the approved one stays in version history."),
         ("Why do I not see a colleague in the @mention list?", "Only people who are on the project team can be mentioned. Add them in the Team tab first."),
         ("Why did my invitation email not arrive?", "If the server has no email configured, no email is sent; the Team tab shows the status and a link to share. Otherwise check spam and the recipient address."),
         ("Can I use the platform without AI keys?", "Yes, in Mock mode, which produces clearly labelled sample output for testing the workflow only."),
         ("Is a project approved automatically when all stages are approved?", "No. A reviewer or owner sets the project to Approved, which is only allowed once all six stages are approved."),
         ("Where are my notifications kept?", "On the server, until you delete them."),
         ("Which browsers are supported?", "Current versions of Chrome, Edge, Firefox and Safari.")])

assert len(A) == 29, len(A)

if __name__ == "__main__":
    out = ROOT / "frontend/src/help"
    out.mkdir(parents=True, exist_ok=True)
    (out / "articles.json").write_text(json.dumps({"categories": [{"id": a, "title": b} for a, b in CATS], "articles": [dict(x, links=[{"label": l, "to": t} for l, t in x["links"]], faq=[{"q": q, "a": a} for q, a in x["faq"]]) for x in A]}, indent=1, ensure_ascii=False))
    md = ["# NitiSphere Intelligence: User Guide", "", "*Intelligence. Evidence. Impact.*", "",
          "This guide is generated from the same source as the in-app Help Centre (`scripts/help_content.py`), so the two always match.", "", "## Contents", ""]
    n = 0
    for cid, ct in CATS:
        md.append(f"**{ct}**")
        for a in A:
            if a["category"] == cid:
                n += 1; md.append(f"{n}. [{a['title']}](#{a['id']})")
        md.append("")
    n = 0
    for cid, ct in CATS:
        md += [f"## {ct}", ""]
        for a in A:
            if a["category"] != cid:
                continue
            n += 1
            md += [f'<a id="{a["id"]}"></a>', f"### {n}. {a['title']}", "", f"*{a['summary']}*", ""]
            for p in a["body"]:
                md += [p, ""]
            if a["steps"]:
                md += ["**Steps**", ""] + [f"{i}. {s}" for i, s in enumerate(a["steps"], 1)] + [""]
            if a["tips"]:
                md += ["**Good to know**", ""] + [f"- {t}" for t in a["tips"]] + [""]
            if a["faq"]:
                md += ["**Questions**", ""]
                for q, an in a["faq"]:
                    md += [f"- **{q}** {an}"]
                md.append("")
            if a["links"]:
                md += ["**In the app:** " + ", ".join(f"{l} (`{t}`)" for l, t in a["links"]), ""]
    (ROOT / "docs/USER_GUIDE.md").write_text("\n".join(md))
    print("articles:", len(A))
