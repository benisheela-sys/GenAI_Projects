# LinkedIn Post Approval Workflow (n8n)

An automated human-in-the-loop (HITL) **n8n** workflow that drafts and refines LinkedIn posts using two specialized OpenAI agents (`gpt-4o-mini`), pauses to request your decision via Gmail, and logs both **Approved** and **Declined** posts to Google Sheets for complete audit tracking.

## Overview

This workflow combines multi-agent AI content generation with a manual approval gate so nothing is finalized without your review:

1. **Form Submission (`On form submission`):** Submit a post topic through the built-in n8n web form (**LinkedIn Post Generator**).
2. **AI Agent Group:**
   * **Writer Agent:** Drafts a 120–150 word LinkedIn post with a strong line-one hook, one CTA, and up to 3 hashtags.
   * **Reviewer Agent:** Evaluates the draft on hook, clarity, and CTA, then rewrites the weakest section to produce a polished final post.
3. **Human Approval Group:**
   * **Gmail (`Send message and wait for response`):** Emails you the reviewed post with **Approve** and **Decline** buttons and pauses execution (configured with a 5-minute wait limit).
   * **IF Node (`If`):** Evaluates whether `{{ $json.data.approved }}` is `true`.
   * **Google Sheets (`Append row in sheet` / `Append row in sheet1`):** Logs the timestamp, topic, post content, and final status (`Approved` or `Declined`) into the `Post` tab of your `LinkedIn Posts` spreadsheet.

## Workflow Architecture

```text
[On form submission]
        │
        ▼
┌───────────────────────────────────────────┐
│                 AI Agent                  │
│                                           │
│  [Writer Agent] ◄── (OpenAI gpt-4o-mini)  │
│        │                                  │
│        ▼                                  │
│ [Reviewer Agent] ◄─ (OpenAI gpt-4o-mini)  │
└───────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────────────────┐
│                      Human Approval                      │
│                                                          │
│  [Gmail: Send message and wait for response]             │
│        │                                                 │
│        ▼                                                 │
│      [If] ── (True)  ──► [Append row in sheet]           │
│        │                 (Status: "Approved")            │
│        │                                                 │
│        └─── (False) ──► [Append row in sheet1]           │
│                          (Status: "Declined")            │
└──────────────────────────────────────────────────────────┘
```

## Tools & Prerequisites

* **n8n** (Cloud or Self-Hosted)
* **OpenAI API Key** (configured for `gpt-4o-mini`)
* **Gmail Account** connected via Google OAuth2
* **Google Sheets** connected via Google OAuth2 (with the **Google Sheets API** enabled in Google Cloud Console)

## Quick Start (Import Workflow)

1. Download or clone this repository containing `LinkedIn Post Approval.json`.
2. In your n8n dashboard, click **Add Workflow** → click the **`...`** menu (top right) → select **Import from File...** and choose `LinkedIn Post Approval.json`.
3. Create a Google Sheet named **`LinkedIn Posts`** with a tab named **`Post`** and the following headers in Row 1:

| Date | Topic | Final Post | Status |
| :--- | :--- | :--- | :--- |

4. Configure your credentials inside the **n8n credential store** and attach them to the corresponding nodes:
   * **OpenAI account:** `OpenAI Chat Model` & `OpenAI Chat Model1`
   * **Gmail account:** `Send message and wait for response`
   * **Google Sheets account:** `Append row in sheet` & `Append row in sheet1`
5. Update the **To** email address in the **Gmail** node to your own email address, and select your newly created **LinkedIn Posts** spreadsheet in both **Google Sheets** nodes.
6. Unpin any test data in **On form submission**, click **Save**, and activate the workflow.

## Node Configuration Summary

| Node | Type | Key Settings |
| :--- | :--- | :--- |
| **On form submission** | Form Trigger | Title: `LinkedIn Post Generator`, Required Field: `Topic` |
| **Writer Agent** | AI Agent (`gpt-4o-mini`) | Drafts a 120–150 word LinkedIn post from `{{ $json.Topic }}` |
| **Reviewer Agent** | AI Agent (`gpt-4o-mini`) | Scores `{{ $json.output }}` on hook, clarity, and CTA, then rewrites the weakest part |
| **Send message and wait for response** | Gmail (`sendAndWait`) | Double approval (`Approve` / `Decline`), Subject: `Approve LinkedIn Post: {{ $('On form submission').item.json.Topic }}`, Wait Limit: `5 minutes` |
| **If** | IF Node | Checks strict boolean: `{{ $json.data.approved }}` is `true` |
| **Append row in sheet** | Google Sheets (`append`) | True branch — logs `Date` (`yyyy-MM-dd hh:mm:ss`), `Topic`, `Reviewer Agent` output, and `Status: Approved` |
| **Append row in sheet1** | Google Sheets (`append`) | False branch — logs `Date` (`yyyy-MM-dd hh:mm:ss`), `Topic`, `Writer Agent` output, and `Status: Declined` |

## Prompts Used

### Writer Agent
```text
Write a LinkedIn post about: {{ $json.Topic }}
Hook in line one, 120-150 words, one call to action,
max 3 hashtags. Return the post only.
```

### Reviewer Agent
```text
Score the post below out of 10 on hook, clarity and CTA,
then rewrite its weakest part. Return the final post only.

{{ $json.output }}
```

## Example Output in Google Sheets

| Date | Topic | Final Post | Status |
| :--- | :--- | :--- | :--- |
| `2026-11-29 06:17:05` | Remote work | `<Reviewed LinkedIn post text...>` | `Approved` |
| `2026-11-29 06:25:12` | AI productivity | `<Drafted LinkedIn post text...>` | `Declined` |

## Customization & Security Notes

* **Wait Time:** The Gmail approval node is currently set to wait **5 minutes**. You can increase this (e.g., to **1 day**) under **Options → Limit Wait Time** in the Gmail node.
* **Privacy Before Publishing:** If you push `LinkedIn Post Approval.json` to a public repository, consider removing your personal email address, Google Sheet URL/ID, and pinned test data from the JSON file first.
* **Credentials:** All API keys and OAuth tokens are stored exclusively in the n8n credential store and are not exported in the workflow JSON.