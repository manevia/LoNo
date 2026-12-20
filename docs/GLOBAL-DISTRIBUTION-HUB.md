# LoNo Global Distribution and Media Partnerships Hub — R1
## Repository review and implementation boundary

Base: `integration/phase-4d` at `734649b`. This staging branch has substantial work
not on main, including station scheduling, viewer-side playlist playout, station health,
adaptive broadcasting, editorial publishing, discovery, public opt-in embeds, and teams.
Main has an independent homepage resilience fix (`b927d27`); preserve it during eventual
integration rather than replacing main. The active production configuration has not been
changed or audited live in this milestone.

Existing infrastructure:
- FastAPI + Motor/MongoDB; established admin, audit and station models.
- React dashboard and creator Studio; media server, OBS/RTMP/SRT ingest and social relays.
- Station monitoring and EPG, public discovery and local opt-in media embeds.
- PWA/remote TV mode and device packages under apps/. These are not evidence of store approval.
- Station playout is synchronized in viewers, not yet a single always-on broadcast-grade
  contribution signal. Prove ingest, playout, encoding, failover, replay and monitoring
  before supplying satellite operators with a clean continuous signal.
- Existing creator features do not automatically enforce third-party contractual rights.
  Do not treat them as licensed distribution mechanisms.

## R1 — internal deal and distribution planning register

Admin → Media partnerships. One record per partner and narrowly scoped proposal/agreement.
A partner may have multiple records. No actual partner accounts or external connections are
created. DStv, CANAL+, StarTimes, local broadcasters, Netflix, YouTube, Amazon, Roku,
Samsung, LG and podcast platforms are **prospects**, not established partners.

Scope: incoming/outgoing/mutual; linked station, content, external asset or service reference;
model (external link, authorized embedded player, licensed retransmission, satellite channel
carriage, content licensing, co-production, advertising, app distribution, simulcast);
territory codes, bounded rights window, rights holder, written permission/contract reference,
official information URL without credentials, delivery method, technical requirements,
commercial terms/fees/revenue-share summary, review notes and three explicit review checks.
R1 is a register, not a contract repository, payment system, credential vault, or permission
engine for existing public media. No contact information or confidential agreement attachments
are needed; store reference IDs and non-sensitive summaries only.

Workflow: prospect → negotiation → review → approved scope; review may return to
negotiation, and any non-revoked scope may be revoked with a reason. Approved scopes cannot
be edited; negotiate a new scope if terms change, revoke superseded scopes. Internal admins
only; existing audit log records actor, change and decision reason. Optimistic revision checks
prevent stale writes. Approval requires documented rights, territory, dates, rights holder,
technical and commercial review and proposed delivery. Approval is not partner acceptance
or transmission authorization; a future start date is not currently eligible. Records use UTC
calendar dates inclusive; codes are two letters, with no wildcard; the rights team must verify
the actual countries and agreement scope. No content/partner is seeded.
An internal EPG preview discloses only upcoming schedule metadata for an eligible
outbound/mutual station scope with current dates and listed territory. No stream/file URLs,
keys, ingest tokens or public endpoint. Revocation/expiry or moderation blocks the preview.
Dashboard counts are workflow metrics, not distribution reach or audience measurement.

## Next milestones and release gates

| Stage | Deliverable and acceptance gate |
|---|---|
| R1 | Admin scope register and approval workflow; API authorization, stale write, date, territory, revocation tests; isolated staging browser acceptance. |
| R2 | Distinct broadcaster organizations and invitation-only partner portal, narrowly scoped roles, mandatory separation of rights approval from engineering, rights evidence store with access/retention policy; approved contract revisions; expiry notifications. No partner can approve itself. |
| R3 | Rights enforcement on all new distribution outputs, including access mode, territory and device, expiry and revocation; integration-specific signed short-lived entitlements, no source leak. Authorized link/official embed catalogue with explicit review. No server-side arbitrary URL fetching. |
| R4 | Continuous server-side master playout and clean feed; controlled incoming feeds, allowlisted partner endpoints, credential vault, encoding and redundant delivery with operator-approved activation, health checks, fail-closed expiry, revocation and monitoring. Test offline/reconnect and failover with synthetic content. |
| R5 | Programme guide exports and partner-specific schema; title-level schedule clearance, station-level rights never substitute for each programme license; rights/territory/time boundaries, metadata validation and feedback. Demonstrate DStv/SRT/IPTV delivery only to approved sandbox destinations. |
| R6 | Partner-specific delivery metrics (uptime, bitrate, starts, errors, rights alerts), privacy-preserving audience analytics, sponsorship and royalty settlement/reconciliation, verified revenue share; no automatic payments. |
| R7 | Smart TV store submissions, platform-specific testing, African original programme production pipeline, content licensing package and legal/regulatory/carriage negotiations. |

Commercial onboarding: collect technical delivery requirements and cost quotations, territory,
languages, schedule, licensing classification, written approvals, carriage fees, reporting
obligations and ad inventory rights; do not assume a DStv consumer/business subscription grants
retransmission. Partner proposals should include a sample schedule, original content catalogue,
technical stability and audience history. No commercial promises or partner outreach made in R1.

Proposed channel portfolio: start with LoNo TV and Radio; progressively validate Edu, News,
Movies, Faith, Sports, Kids and Africa formats. Existing station ownership/index constraints
allow one station per owner/kind; multi-station networks need a reviewed schema and migration
before expanding. CIU/CNTE content pipeline can supply original lectures, community health,
agricultural extension, research and documentary programmes subject to clearance and consent.

## Rollout

Use an isolated staging stack, database and test account; do not expose the admin register
to partners. Run API and frontend regression tests, verify user and admin roles in browser,
test approval/revocation and expiry with synthetic records, verify real-Mongo indexing and
audit behavior, and review rollback. For deployment, separate application/data migrations
from partner activation. Keep new destination connectors disabled until rights and
operational approvals are complete. Removing R1 code does not remove the new collection.
No deployment or changes to DNS/production are required for R1 development.
