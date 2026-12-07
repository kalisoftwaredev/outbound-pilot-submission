# Reproduce the account ranking

The script turns a researcher's evidence ledger into a dated account-level decision. It runs offline with Python 3.9 or newer and the standard library. It has no paid dependencies, credentials or email-sending capability.

## Run

Unzip the download and open a terminal in the directory containing `qualify.py`. The following reproduces the case-study decision date:

```bash
python3 qualify.py reviewed_accounts.csv qualified_accounts.csv --as-of 2026-12-06
```

Use the same command with a different output path to preserve the supplied results. Omit `--as-of` to use the current UTC date. Update the source evidence and verification date after a human recheck if the ledger has aged past the 90-day window.

To try the rules without using any actual companies:

```bash
python3 qualify.py synthetic_examples.csv example_decisions.csv --as-of 2026-12-06
python3 -m unittest -v test_qualify
```

The synthetic example yields six rows: two qualified, one hold, two review, one excluded. The two ranked accounts are Atlas and Beacon. All fixture domains are reserved examples.

## Inputs

Supply a UTF-8 CSV with the following headers. Keep all twenty, including the three contact columns when no contact is available. Additional columns are ignored by the export.

| Fields | Expected evidence |
|---|---|
| `domain`, `company` | One purchasing account per canonical company domain. Use the corporate domain without a scheme or path. |
| `hq_country`, `hq_city`, `size_low`, `size_high`, `firmo_url` | Reviewed headquarters and employee band plus a link supporting them. Use the same integer twice for an exact count. Retain additional sources in the research ledger if different pages establish the two facts. |
| `product_fit`, `product_url` | Researcher answers yes, no or unknown after checking for an enterprise-facing, hosted developer or data-infrastructure product. Link the evidence. |
| `soc_url`, `soc_excerpt`, `soc_context` | Company page or corporate trust subdomain. Copy a short excerpt. Use adjacent wording from the same public page if needed, such as a document-section heading. Together these must identify the company's own existing SOC 2 Type II report. |
| `verified_on` | Date the source evidence was checked, YYYY-MM-DD. |
| `signal_type`, `signal_fact`, `signal_url` | Enter one strongest distinct signal, its factual description and the supporting page. Scores appear below. |
| `incumbent` | Use `confirmed` when research documents that the account already automates answering inbound questionnaires, `none_found` following a check without affirmative evidence, or `unknown` when unresolved. Retain the supporting source with the research notes. A trust-center badge alone cannot establish adoption of questionnaire automation. |
| `contact_name`, `contact_title`, `contact_url` | Optional named contact and public source. Leave all three blank if unresearched. |

## Decision rules

1. Confirm US HQ and an employee band fully inside 50-500, a reviewed segment fit, and evidence URLs. A band wholly outside the range or a documented non-US HQ fails the relevant gate. A band crossing either boundary requires human review.
2. Require company-controlled SOC evidence, recognizable Type II or Type 2 wording and report language. Reject missing, stale, future-dated or obviously prospective evidence for manual review. Every copy of a duplicate domain goes to review. An external trust-host domain requires finding an eligible company-domain page or keeping the row under review.
3. A confirmed incumbent creates a hold. An unresolved incumbent stays visible in the export as an uncertainty. For ranking, `policy` = 4 (a published buyer-specific review procedure identifies both eligibility and the responsible role or team), `custom` = 3 (other direct evidence of handling specific buyer questionnaires, including historical evidence), `standard` = 2 (a completed standardized questionnaire is available), `review` = 1 (buyers have a documented review process beyond the mere existence of a SOC report), and `enterprise` = 0 (only an enterprise or regulated-workload proxy). Do not score a generic template as a completed buyer questionnaire.
4. Sort eligible rows by score descending, with company name alphabetically breaking ties. Ranks are queue positions. For incomplete or duplicate records, `review` takes precedence over an exclusion or hold. All known failed eligibility checks appear in the reason. Clear baseline exclusions take precedence over incumbent holds.

## Output and QA

The output carries the input fields and five decision fields: `rank`, `status`, `score`, `reason`, and `contact_record`. Only qualified records receive a rank. The score represents the strength of the public evidence. Equal scores mean equal evidence tier even when queue positions differ. A source-linked contact is marked `sourced`. Missing or partial contact data is identified separately. A qualified row is eligible for prospect research. Sending requires its own contact and channel checks, client suppression check and review.

The tests cover US and size gates, threshold boundaries, stale dates, duplicate domains, unrelated look-alike hosts, report wording, known incumbents, priority ordering, input order independence, optional contact completeness and the CLI's behavior on malformed input. The script checks the CSV schema, keeps failed records in the output and replaces the destination only after a successful run.

## Manual verification and limits

Open each source, verify the identity of the reporting entity, capture the shortest supporting passage and check for acquisition, headquarters or size conflicts. Record a verification date even when citing an older report. Use targeted research to check for existing questionnaire workflows and verify the five contact roles. Open the pages again before sending. Public sources can be outdated, plan-gated or rate-limited. A dated listing supports existence of a report. Read the actual report to establish the report's current coverage.

The script never fetches a URL, reads the private audit report, verifies a mailbox or infers workload, active buying intent, ownership or savings. It cannot adjudicate whether a page refers to the vendor or its hosting provider, or whether a researcher classified a signal correctly. The evidence links and short extracts make those decisions inspectable. Running the offline stage uses zero paid API calls. Acquisition of evidence, contact research, staff time and optional commercial tools are separate costs.

## Included research run

The reviewed ledger includes 16 target accounts and Prefect as a real hold. The ranked output has two policy, three custom, four standard, four review and three enterprise signals among its 16 qualified accounts. The five highest-ranked accounts have a sourced contact. For every other account, the contact fields are intentionally blank.
