# Launch readiness checklist

Status as of 2026-12-06, measured against the [delivery plan](06-delivery-plan.md). "Done" means code and automated tests exist in this repository; nothing here has run against a hosted Supabase project, real email delivery, a real store, or real devices yet.

Legend: **[x]** done · **[~]** partial · **[ ]** not started · **(owner)** needs the founder's accounts, money, or decisions

## Already working

- [x] Signed-in desktop web app: profile onboarding, gym selection and suggestions, reciprocal discovery, swipes, matching, chat, unmatch, block, report
- [x] Email signup with a six-digit confirmation code
- [x] Password recovery with a six-digit reset code, global sign-out after reset
- [x] PostgreSQL schema, least-privilege roles, discovery and messaging transactions, moderation queue table
- [x] Premium: Stripe (desktop), Google Play (Android), Apple (server side) entitlement sync with sandbox isolation
- [x] Android purchase slice (sign-in, checkout, restore, Premium gym search)
- [x] Offline Elo ranking evaluator
- [x] Public landing page on GitHub Pages
- [x] CI running all automated tests on pull requests

## Blocking a beta launch

### Infrastructure (owner)
- [ ] (owner) Create isolated Supabase dev, staging, and production projects; apply migrations; create the dedicated database logins
- [ ] (owner) Configure SMTP / email delivery and the confirm-signup and reset-password templates
- [ ] (owner) Choose a host for the member API with HTTPS at `app.spotmedating.com` (or similar) and set `SPOTME_WEB_ORIGIN`
- [ ] Durable browser session storage (sessions are in one process's memory today; a restart signs everyone out)
- [ ] Sign-in / signup / recovery rate limiting shared across instances (today: one counter per process)
- [ ] Error logging and uptime alerts; backups and a tested restore

### Accounts and profiles (Milestone 1)
- [ ] Profile photos: upload, six slots, reorder, EXIF stripping and re-encoding, quarantine until approved, signed delivery (discovery shows initials today)
- [ ] Account deletion (self-service), with tombstones and vendor deletion
- [ ] Data export for the member
- [ ] Profile pause
- [ ] Session management (see and revoke devices)

### Safety operations (Milestone 5)
- [~] Reports reach a private queue — there is no staff UI to read or act on them
- [ ] Staff roles with MFA, audit log, sanctions and appeals
- [ ] Photo approval queue
- [ ] Moderation staffing plan and incident runbook (owner)

### Gym directory (Milestone 2)
- [~] Batch preparation tool exists — no licensed source data imported
- [ ] (owner) Pick and license a gym data source for the launch region
- [ ] Deduplication / merge tooling and the suggestion review queue UI

### Chat and notifications (Milestone 4)
- [~] Chat works by polling — no realtime updates or unread counts
- [ ] Push notifications (token lifecycle, privacy-safe lock-screen text)
- [ ] Transactional emails (new match, new message), with preferences

### Mobile apps
- [~] Android: purchase slice only — onboarding, discovery, and chat are missing
- [ ] iOS app (only the Apple billing server side exists)
- [ ] (owner) Play Console and App Store Connect accounts, listings, review credentials

### Legal and public site (Milestone 6)
- [ ] (owner) Terms of service, privacy policy, community guidelines, age requirement — reviewed by a lawyer for Ontario/Canada (PIPEDA)
- [ ] Help, safety, and account-deletion pages on the public site
- [ ] Sitemap, robots rules, and keeping the members area out of search

## After beta

- [ ] Load, accessibility, and security reviews from the delivery plan's adversarial test matrix
- [ ] Ranking experiment with real cohorts
- [ ] Expand beyond the first local cohort

## Suggested order

1. Infrastructure (owner) + durable sessions — nothing can be tested end to end without a hosted project.
2. Photos with approval, plus account deletion — required by app stores and for a believable dating product.
3. Staff moderation UI — required before letting real strangers message each other.
4. Legal pages and the gym data source.
5. Mobile parity (Android first, then iOS), push notifications.
