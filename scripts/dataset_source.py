"""Source content for the Helix Data Corp document set (fictional company).

Each entry is written in Markdown and rendered by build_dataset.py into the
target format (md, docx, pdf or txt). Access rules are written separately to
data/access_rules.json. One document (it_vendor_contract_notes) deliberately
has NO access rule, to prove the default-to-most-restrictive behaviour.
"""

EVERYONE = ["intern", "employee", "engineer", "hr_manager", "finance_manager",
            "legal_counsel", "it_admin", "exec"]
STAFF = [r for r in EVERYONE if r != "intern"]

DOCS = [
# ----------------------------------------------------------------- HR
dict(doc_id="hr_travel_policy", title="Travel and Expense Policy", department="HR",
     sensitivity="internal", allowed_roles=EVERYONE, fmt="md", last_updated="2026-09-01", body="""
# Travel and Expense Policy

## Purpose
This policy explains what Helix Data Corp pays for when employees and interns travel on company business. It applies to all business trips, domestic and international.

## Booking
All flights and hotels must be booked through the company travel portal, TripDesk. Bookings made outside TripDesk are reimbursed only with written approval from your manager.

### Flights
Flights shorter than 6 hours must be booked in economy class. Business class is allowed for flights of 6 hours or longer, with approval from a Vice President.

### Hotels
The nightly hotel cap is $250 in standard cities and $350 in high-cost cities (New York, London, San Francisco, Zurich). Stays above the cap require a written exception.

## Meals
Employees can claim up to $75 per day for meals while travelling. Alcohol is not reimbursable. Client meals are covered under the Client Entertainment section and are not counted against the daily meal limit.

## Allowance Summary

| Expense | Limit | Approval needed |
|---|---|---|
| Meals | $75 per day | None |
| Hotel (standard city) | $250 per night | None |
| Hotel (high-cost city) | $350 per night | None |
| Business class flight | 6+ hour flights only | Vice President |
| Ground transport | Actual cost | Receipts required |

## Receipts and Claims
Submit receipts within 30 days of the trip ending. Claims submitted after 60 days are not reimbursed.
"""),

dict(doc_id="hr_leave_policy", title="Leave Policy", department="HR",
     sensitivity="internal", allowed_roles=EVERYONE, fmt="docx", last_updated="2026-01-15", body="""
# Leave Policy

## Paid Time Off
Full-time employees receive 24 days of paid time off (PTO) per calendar year. PTO accrues monthly at 2 days per month. Up to 5 unused PTO days can be carried over into the next year; any balance above 5 days expires on 31 December.

## Sick Leave
Employees receive 10 days of paid sick leave per year. A doctor's note is required for absences longer than 3 consecutive days.

## Parental Leave
The primary caregiver receives 26 weeks of fully paid parental leave. The secondary caregiver receives 4 weeks of fully paid parental leave, which must be taken within 12 months of the birth or adoption.

## Interns
Interns receive 1 day of paid leave for every month of their internship and are not eligible for parental leave.

## Requesting Leave
Request leave in the HR portal, PeopleHub, at least 2 weeks in advance for planned absences of more than 3 days.
"""),

dict(doc_id="hr_code_of_conduct", title="Code of Conduct", department="HR",
     sensitivity="public", allowed_roles=EVERYONE, fmt="pdf", last_updated="2025-11-10", body="""
# Code of Conduct

## Our Commitment
Helix Data Corp expects every employee, contractor and intern to act with integrity, treat colleagues with respect and follow the law in every country where we operate.

## Gifts and Hospitality
Employees may accept gifts from customers or vendors only if the value is $100 or less. Gifts above $100 must be declined or reported to the Ethics Office within 5 business days. Cash and gift cards may never be accepted, whatever the amount.

## Conflicts of Interest
Disclose any outside job, board seat or investment in a competitor, customer or vendor to your manager and the Ethics Office before you accept it.

## Speaking Up
Report suspected misconduct to your manager or through the confidential Ethics Hotline, which is available 24 hours a day. Helix Data Corp does not tolerate retaliation against anyone who reports in good faith.
"""),

dict(doc_id="hr_remote_work", title="Remote and Hybrid Work Policy", department="HR",
     sensitivity="internal", allowed_roles=EVERYONE, fmt="md", last_updated="2026-03-20", body="""
# Remote and Hybrid Work Policy

## Hybrid Schedule
Helix Data Corp works on a hybrid model. Employees in office-assigned roles are expected in the office on Tuesday, Wednesday and Thursday. Monday and Friday are flexible remote days.

## Fully Remote Roles
Fully remote roles must be approved by a department head and HR. Fully remote employees must live in a country where Helix Data Corp has a registered entity.

## Home Office Support
Every employee receives a one-time home office stipend of $500 for furniture and equipment. Employees also receive an internet allowance of $50 per month, paid through payroll.

## Working From Abroad
Employees may work from another country for up to 20 working days per year with manager approval, subject to a tax and immigration check by HR.
"""),

dict(doc_id="hr_onboarding_guide", title="New Hire Onboarding Guide", department="HR",
     sensitivity="internal", allowed_roles=EVERYONE, fmt="txt", last_updated="2026-05-05", body="""
# New Hire Onboarding Guide

## Your First Day
You will receive your laptop and badge on day 1 at the reception desk. IT will help you enrol in multi-factor authentication before you log in for the first time.

## Your Onboarding Buddy
Every new hire is paired with an onboarding buddy from their team for the first 30 days. Your buddy is your first point of contact for questions about tools, people and processes.

## Training
Complete the mandatory security awareness and code of conduct training within your first 14 days.

## Check-ins
Your manager will hold check-ins at 30, 60 and 90 days. The 90-day review confirms that probation has been completed.
"""),

dict(doc_id="hr_salary_bands", title="Salary Bands 2026", department="HR",
     sensitivity="confidential", allowed_roles=["hr_manager", "exec"], fmt="docx", last_updated="2026-02-01", body="""
# Salary Bands 2026

## Scope
These bands apply to all salaried roles in the United States for the 2026 compensation cycle. They are confidential and may be shared only with HR business partners and executives.

## Engineering Bands

| Level | Title | Minimum | Maximum |
|---|---|---|---|
| L3 | Software Engineer | $95,000 | $120,000 |
| L4 | Senior Software Engineer | $125,000 | $160,000 |
| L5 | Staff Engineer | $165,000 | $210,000 |
| L6 | Principal Engineer | $215,000 | $265,000 |

## Merit Increases
The 2026 merit increase budget is 4.5% of base payroll. Promotions carry a minimum increase of 8%.
"""),

dict(doc_id="hr_performance_review", title="Performance Review Process", department="HR",
     sensitivity="internal", allowed_roles=EVERYONE, fmt="md", last_updated="2026-02-14", body="""
# Performance Review Process

## Review Cycle
Performance reviews happen twice a year, in April and October. Each review covers the previous six months.

## Rating Scale
Managers rate employees on a 5-point scale, from 1 (does not meet expectations) to 5 (far exceeds expectations).

## Steps
1. The employee writes a self-assessment.
2. The manager collects feedback from at least 3 peers.
3. The manager writes the review and proposes a rating.
4. Ratings are calibrated across the department before they are shared.

## Performance Improvement Plans
An employee rated 1 in two consecutive cycles is placed on a 60-day performance improvement plan.
"""),

dict(doc_id="hr_benefits_overview", title="Employee Benefits Overview", department="HR",
     sensitivity="internal", allowed_roles=STAFF, fmt="pdf", last_updated="2026-01-05", body="""
# Employee Benefits Overview

## Health Insurance
Helix Data Corp pays 90% of medical, dental and vision insurance premiums for employees and 75% for their dependents.

## Retirement
The company matches 401(k) contributions dollar for dollar up to 4% of base salary. Matching contributions vest immediately.

## Wellness
Each employee receives a wellness allowance of $600 per year, which can be spent on gym memberships, fitness classes or mental health apps.

## Learning
Employees can spend up to $2,000 per year on courses, books and conferences that relate to their role.
"""),

dict(doc_id="hr_workforce_plan_2027", title="Workforce Plan 2027", department="HR",
     sensitivity="restricted", allowed_roles=["hr_manager", "exec"], fmt="docx", last_updated="2026-11-20", body="""
# Workforce Plan 2027

## Summary
Leadership has approved a reduction in force of 8% of headcount in the first quarter of 2027, concentrated in the legacy billing and on-premise support teams.

## Timeline
Affected employees will be notified in the week of 18 January 2027. Severance is 12 weeks of base pay plus 2 weeks per year of service.

## Hiring
Hiring will be frozen in all departments except Engineering (AI Platform) and Security until 1 July 2027.
"""),

dict(doc_id="hr_intern_program", title="Intern Program Handbook", department="HR",
     sensitivity="internal", allowed_roles=EVERYONE, fmt="md", last_updated="2026-04-01", body="""
# Intern Program Handbook

## Program Length
The summer internship runs for 12 weeks, from early June to late August.

## Stipend
Interns receive a stipend of $3,000 per month, paid on the last working day of each month. Interns who relocate receive a one-time relocation allowance of $1,500.

## Mentorship
Every intern is assigned a mentor who meets with them at least once a week.

## Final Presentation
Interns present their project to their department in the final week of the program. Return offers are decided within 2 weeks of the final presentation.
"""),

# ----------------------------------------------------------------- Finance
dict(doc_id="fin_q3_2026_results", title="Q3 2026 Financial Results", department="Finance",
     sensitivity="confidential", allowed_roles=["finance_manager", "exec"], fmt="pdf", last_updated="2026-10-15", body="""
# Q3 2026 Financial Results

## Headline Results
Helix Data Corp reported Q3 2026 revenue of $48.2 million, up 18% year over year. Subscription revenue was $41.6 million, 86% of total revenue.

## Key Figures

| Metric | Q3 2026 | Q3 2025 |
|---|---|---|
| Revenue | $48.2M | $40.8M |
| Gross margin | 71% | 68% |
| Operating income | $6.1M | $3.9M |
| Net revenue retention | 117% | 112% |

## Commentary
Growth was driven by the Enterprise tier and expansion in the EMEA region, which grew 27% year over year. Operating expenses grew more slowly than revenue for the third consecutive quarter.
"""),

dict(doc_id="fin_q2_2026_results", title="Q2 2026 Financial Results", department="Finance",
     sensitivity="confidential", allowed_roles=["finance_manager", "exec"], fmt="md", last_updated="2026-07-14", body="""
# Q2 2026 Financial Results

## Headline Results
Q2 2026 revenue was $44.5 million, up 15% year over year. Gross margin was 70%.

## Cash
The company ended the quarter with $92 million in cash and short-term investments.

## Outlook
Finance expects revenue growth to accelerate in the second half of 2026 as Enterprise deals signed in Q2 go live.
"""),

dict(doc_id="fin_budget_2027", title="FY2027 Budget Plan", department="Finance",
     sensitivity="restricted", allowed_roles=["finance_manager", "exec"], fmt="docx", last_updated="2026-11-30", body="""
# FY2027 Budget Plan

## Total Budget
The FY2027 operating expense budget is $160 million, an increase of 9% over FY2026.

## Allocation by Department

| Department | Share of budget | Amount |
|---|---|---|
| Engineering | 42% | $67.2M |
| Sales and Marketing | 31% | $49.6M |
| General and Administrative | 17% | $27.2M |
| Customer Success | 10% | $16.0M |

## Capital Expenditure
Capital expenditure is capped at $8 million, mostly for data centre hardware in the EU region.
"""),

dict(doc_id="fin_expense_reimbursement", title="Expense Reimbursement Procedure", department="Finance",
     sensitivity="internal", allowed_roles=EVERYONE, fmt="md", last_updated="2026-06-12", body="""
# Expense Reimbursement Procedure

## Submitting a Claim
Submit every expense claim in SpendWise, the company expense tool. Attach an itemised receipt for each expense over $25.

## Approval
Your manager approves all claims. Claims over $500 also need approval from the department's finance partner.

## Payment
Approved claims are paid into your salary account within 10 business days.

## Rejected Claims
If a claim is rejected, SpendWise notifies you with the reason. You can correct and resubmit it once.
"""),

dict(doc_id="fin_procurement_policy", title="Procurement Policy", department="Finance",
     sensitivity="internal", allowed_roles=STAFF, fmt="pdf", last_updated="2026-03-03", body="""
# Procurement Policy

## Purchase Orders
A purchase order (PO) is required for any purchase over $2,500. Raise POs in the procurement system before you commit to a vendor.

## Competitive Quotes
Purchases over $10,000 require at least three written quotes from different vendors. The Procurement team keeps the quotes on file for audit.

## New Vendors
New vendors must pass a security and financial review before their first purchase order is issued. The review takes about 10 business days.
"""),

dict(doc_id="fin_corporate_card", title="Corporate Card Policy", department="Finance",
     sensitivity="internal", allowed_roles=STAFF, fmt="txt", last_updated="2026-02-20", body="""
# Corporate Card Policy

## Eligibility
Corporate cards are issued to employees who travel or buy software for their team at least once a month. Interns are not eligible.

## Limits
The standard corporate card limit is $5,000 per month. Higher limits require approval from the finance director.

## Rules
The card may never be used for personal expenses. Reconcile all card transactions in SpendWise by the 5th of the following month.
"""),

dict(doc_id="fin_board_summary_nov_2026", title="Board Meeting Summary November 2026", department="Finance",
     sensitivity="restricted", allowed_roles=["exec"], fmt="md", last_updated="2026-11-12", body="""
# Board Meeting Summary November 2026

## Acquisition
The board approved the acquisition of DataLoom, a data pipeline start-up, for $22 million in cash. Closing is expected in February 2027.

## Funding
The board discussed raising a Series D round of up to $120 million in the second half of 2027.

## Leadership
The board approved the search for a new Chief Revenue Officer.
"""),

dict(doc_id="fin_pricing_guidelines", title="Pricing and Discount Guidelines", department="Finance",
     sensitivity="confidential", allowed_roles=["finance_manager", "exec"], fmt="docx", last_updated="2026-08-08", body="""
# Pricing and Discount Guidelines

## List Prices
Enterprise tier list price is $90 per user per month, billed annually.

## Discount Authority

| Discount | Who can approve |
|---|---|
| Up to 10% | Account executive |
| 10% to 25% | Sales director |
| Above 25% | Chief Financial Officer |

## Multi-year Deals
Three-year contracts may receive an additional 5% discount without further approval.
"""),

# ----------------------------------------------------------------- Engineering
dict(doc_id="eng_incident_response", title="Incident Response Runbook", department="Engineering",
     sensitivity="internal", allowed_roles=STAFF, fmt="md", last_updated="2026-07-30", body="""
# Incident Response Runbook

## Severity Levels

| Severity | Definition | Page within |
|---|---|---|
| SEV1 | Full outage or data loss for customers | 5 minutes |
| SEV2 | Major feature degraded for many customers | 15 minutes |
| SEV3 | Minor issue with a workaround | Next business day |

## Incident Commander
Every SEV1 and SEV2 incident has an incident commander, who coordinates the response and posts updates in the incident channel every 30 minutes.

## Postmortems
A blameless postmortem is required for every SEV1 and SEV2 incident. The postmortem must be published within 5 business days of the incident being resolved.
"""),

dict(doc_id="eng_code_review", title="Code Review Guidelines", department="Engineering",
     sensitivity="internal", allowed_roles=EVERYONE, fmt="md", last_updated="2026-04-18", body="""
# Code Review Guidelines

## Approvals
Every pull request that changes production code needs approval from 2 reviewers, at least one of whom owns the affected service.

## Pull Request Size
Keep pull requests under 400 changed lines. Larger changes should be split into a stack of smaller pull requests.

## Response Time
Reviewers should respond to a review request within 1 business day.

## Automated Checks
All CI checks, including unit tests and the security scanner, must pass before a pull request can be merged.
"""),

dict(doc_id="eng_deployment_process", title="Deployment Process", department="Engineering",
     sensitivity="internal", allowed_roles=STAFF, fmt="docx", last_updated="2026-09-09", body="""
# Deployment Process

## Deployment Windows
Production deployments are allowed Tuesday to Thursday between 09:00 and 16:00 UTC. Deployments on Monday and Friday need approval from the engineering manager on call.

## Code Freeze
There is a company-wide code freeze from 20 December to 5 January every year. Only SEV1 fixes may be deployed during the freeze.

## Canary Releases
Every release goes to a 5% canary for 30 minutes. The release is promoted to 100% only if the error rate stays below 0.5%.

## Rollback
Any engineer may roll back a release without approval if they see customer impact.
"""),

dict(doc_id="eng_architecture_overview", title="Platform Architecture Overview", department="Engineering",
     sensitivity="confidential", allowed_roles=["engineer", "it_admin", "exec"], fmt="pdf", last_updated="2026-06-01", body="""
# Platform Architecture Overview

## Hosting
The Helix platform runs on Kubernetes in AWS, in two regions: us-east-1 (primary) and eu-west-1 (EU customers).

## Data Stores
Transactional data is stored in PostgreSQL 16. Event streams run on Apache Kafka, and analytics data is stored in a columnar warehouse.

## Disaster Recovery
The recovery point objective (RPO) is 15 minutes and the recovery time objective (RTO) is 4 hours.
"""),

dict(doc_id="eng_oncall_policy", title="On-call Policy", department="Engineering",
     sensitivity="internal", allowed_roles=STAFF, fmt="txt", last_updated="2026-05-22", body="""
# On-call Policy

## Rotation
On-call rotations last one week, from Monday 10:00 to the following Monday 10:00 local time.

## Response Time
The on-call engineer must acknowledge a page within 15 minutes.

## Compensation
Engineers receive an on-call stipend of $400 for each week they are on call, plus one day off after any week with a night-time page.
"""),

dict(doc_id="eng_api_style_guide", title="API Style Guide", department="Engineering",
     sensitivity="public", allowed_roles=EVERYONE, fmt="md", last_updated="2025-12-01", body="""
# API Style Guide

## Conventions
All public APIs are REST over HTTPS. JSON field names use snake_case.

## Versioning
The API version is part of the URL path, for example /v1/datasets. Breaking changes require a new major version, and the old version is supported for 12 months after the new one is released.

## Pagination
List endpoints use cursor-based pagination with a default page size of 50 and a maximum of 200.
"""),

dict(doc_id="eng_security_assessment_2026", title="Security Assessment 2026", department="Engineering",
     sensitivity="restricted", allowed_roles=["it_admin", "exec"], fmt="docx", last_updated="2026-10-28", body="""
# Security Assessment 2026

## Findings
The external penetration test found 3 critical vulnerabilities in the legacy billing service. All 3 remain unpatched pending the billing migration.

## Remediation
Compensating controls, including a web application firewall rule and IP allow-listing, have been applied. Full remediation is due by 31 March 2027.
"""),

# ----------------------------------------------------------------- Legal
dict(doc_id="legal_privacy_policy", title="Privacy Policy", department="Legal",
     sensitivity="public", allowed_roles=EVERYONE, fmt="pdf", last_updated="2026-05-25", body="""
# Privacy Policy

## Data We Collect
Helix Data Corp collects account information, usage data and support conversations to provide and improve our services.

## Retention
We keep customer personal data for 24 months after an account is closed, and then delete or anonymise it.

## Your Rights
Customers in the EU and UK have rights under GDPR, including access, correction and deletion. Contact our Data Protection Officer at privacy@helixdata.example.
"""),

dict(doc_id="legal_nda_guidance", title="NDA Guidance", department="Legal",
     sensitivity="internal", allowed_roles=EVERYONE, fmt="md", last_updated="2026-03-11", body="""
# NDA Guidance

## Standard Template
Use the Helix mutual NDA template for all new business discussions. The standard confidentiality term is 3 years from signature.

## Changes
Any change to the template wording, including term, governing law or non-solicitation clauses, requires review by the Legal team.

## Signing
NDAs can be signed by any director or above. Store every signed NDA in the contract repository within 2 business days.
"""),

dict(doc_id="legal_contract_approval", title="Contract Approval Matrix", department="Legal",
     sensitivity="internal", allowed_roles=STAFF, fmt="docx", last_updated="2026-04-04", body="""
# Contract Approval Matrix

## Approval Levels

| Contract value | Approver |
|---|---|
| Up to $50,000 | Department manager |
| $50,000 to $250,000 | Vice President |
| Over $250,000 | Chief Financial Officer and General Counsel |

## Non-standard Terms
Contracts with unlimited liability, exclusivity or automatic renewal longer than 1 year always need Legal review, whatever their value.
"""),

dict(doc_id="legal_litigation_summary", title="Pending Litigation Summary", department="Legal",
     sensitivity="restricted", allowed_roles=["legal_counsel", "exec"], fmt="md", last_updated="2026-11-05", body="""
# Pending Litigation Summary

## Quantix Patent Dispute
Quantix Systems alleges that the Helix query engine infringes two of its patents. Outside counsel estimates the probable exposure at $3.5 million, and a litigation reserve of $3.5 million has been recorded.

## Former Contractor Claim
A former contractor has filed a wage claim of $85,000. Legal expects to settle for less than $40,000.
"""),

dict(doc_id="legal_records_retention", title="Records Retention Schedule", department="Legal",
     sensitivity="internal", allowed_roles=EVERYONE, fmt="txt", last_updated="2026-01-30", body="""
# Records Retention Schedule

## Retention Periods
Financial records, including invoices and ledgers, are kept for 7 years. Employee HR files are kept for 6 years after the employee leaves. Business email is kept for 3 years unless it is under legal hold.

## Legal Hold
When Legal issues a legal hold, the affected records must not be deleted until Legal releases the hold, even if the retention period has passed.
"""),

# ----------------------------------------------------------------- IT
dict(doc_id="it_password_policy", title="Password and MFA Policy", department="IT",
     sensitivity="internal", allowed_roles=EVERYONE, fmt="md", last_updated="2026-02-28", body="""
# Password and MFA Policy

## Passwords
Passwords must be at least 14 characters long. Passwords are changed only when there is evidence of compromise, not on a fixed schedule.

## Multi-factor Authentication
Multi-factor authentication (MFA) is required for every company account. Administrators must use a hardware security key as their second factor.

## Password Manager
Store work passwords only in the company password manager, KeyVault.
"""),

dict(doc_id="it_acceptable_use", title="Acceptable Use Policy", department="IT",
     sensitivity="internal", allowed_roles=EVERYONE, fmt="pdf", last_updated="2026-03-15", body="""
# Acceptable Use Policy

## Company Devices
Company laptops are for business use. Limited personal use is allowed if it does not interfere with work or break the law.

## Storage
Company data must not be stored in personal cloud storage accounts. USB storage devices are blocked on all company laptops.

## Software
Install software only from the company self-service portal. Requests for other software go to the IT service desk.
"""),

dict(doc_id="it_vpn_setup", title="VPN Setup Guide", department="IT",
     sensitivity="internal", allowed_roles=EVERYONE, fmt="docx", last_updated="2026-08-19", body="""
# VPN Setup Guide

## Client
Helix uses WireGuard for remote access. Install the WireGuard client from the self-service portal.

## Connection Settings
Connect to vpn.helixdata.example on UDP port 51820. Your personal configuration file is available in the IT portal under My Devices.

## Troubleshooting
If the VPN does not connect, check that your MFA enrolment is complete and restart the WireGuard client before contacting the IT service desk.
"""),

dict(doc_id="it_asset_inventory", title="IT Asset Inventory 2026", department="IT",
     sensitivity="confidential", allowed_roles=["it_admin", "exec"], fmt="md", last_updated="2026-09-30", body="""
# IT Asset Inventory 2026

## Laptops
The company manages 1,240 laptops. Laptops are replaced on a 3-year refresh cycle.

## Licences
The company holds 1,300 seats of the office productivity suite and 450 seats of the design suite.
"""),

# Undeclared access rules on purpose -> must default to most restrictive.
dict(doc_id="it_vendor_contract_notes", title="SSO Vendor Contract Notes", department="IT",
     sensitivity=None, allowed_roles=None, fmt="md", last_updated="2026-10-02", body="""
# SSO Vendor Contract Notes

## Renewal
The annual renewal for the single sign-on vendor is $180,000, due on 1 March 2027.

## Negotiation
IT is negotiating a 3-year term in exchange for a 12% discount.
"""),
]
