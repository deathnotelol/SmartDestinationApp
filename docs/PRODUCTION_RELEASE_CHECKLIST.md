# SmartDestinationApp — Production release readiness checklist

This checklist is for preparing a controlled release from `feature/global-itinerary-hybrid-routing` to the existing production stack. It does not authorize a merge, deployment, environment change, database mutation, or image-storage change.

## Current release boundary

- Production source remains `main`.
- The feature branch and PR #5 remain isolated until the owner explicitly approves release.
- The preserved code snapshot is `backup/production-main-2026-12-11`, created from production commit `8417e4a5dddc94061974681aff02d804ff81ba67`.
- That branch is a source-code backup only. It is not a backup of the Railway SQLite database, uploaded images, Railway volume, or Vercel/Railway settings.

## Required gates before merge

- [ ] Final feature-branch commit has green App Stack CI, itinerary routing tests, clustering tests, and all applicable checks.
- [ ] Review the final PR diff and confirm no secrets, local databases, generated user uploads, or unrelated files are included.
- [ ] Confirm API changes remain backward-compatible with the currently deployed frontend and backend.
- [ ] Confirm the graph quality report is reviewed. Graph reranking must remain disabled unless a separate judged relevance evaluation supports enabling it.
- [ ] Review catalogue provenance limitations. Generated enrichment and approximate coordinates must not be represented as independently verified facts.
- [ ] Confirm the project owner has reviewed and explicitly approved merging PR #5.

## Required gates before production deployment

- [ ] Export or snapshot the current Railway SQLite database at `/data/travel_project.db` and verify the backup can be read. Store it separately from the app repository.
- [ ] Back up the persistent uploaded-image/object-storage data using the actual storage provider's supported method; verify a sample file can be restored. The Git branch backup does not include images.
- [ ] Record the current Railway deployment ID, deployed commit, service settings, volume mount, and environment-variable names (never copy secret values into GitHub or this document).
- [ ] Confirm the Railway service remains attached to the intended production repository and branch. Do not point it at the feature branch for a production test.
- [ ] Confirm Vercel's production project, domain, API base URL and deployment branch.
- [ ] Confirm the production CORS allow-list includes the real Vercel production origin.
- [ ] Decide separately whether to configure `JUSTROUTING_API_KEY` in Railway. GitHub Actions' secret does not automatically configure Railway. If absent, the planner must continue using its labelled coordinate-estimate fallback.
- [ ] Confirm the deployed backend's health endpoint and existing login, admin, destination search, image persistence and itinerary flows before enabling the new frontend.
- [ ] If a database migration is introduced in a later change, prepare and test a reversible migration against a copy of the production database before release. Do not experiment on the production volume.

## Controlled release sequence (only after approval)

1. Capture and verify the database and uploaded-image backups.
2. Confirm the production commit and settings record.
3. Merge the reviewed PR into `main` only after explicit approval.
4. Allow the configured production deployment pipeline to deploy; do not change Railway's source branch or volume configuration as a shortcut.
5. Run read-only health, login, destination search, itinerary-origin, itinerary-planning, and image-persistence smoke checks.
6. Verify route-source labels. If the routing secret is not configured, confirm the coordinate fallback is explicit and no OSM routing is claimed.
7. Monitor deployment logs and errors before declaring release complete.

## Rollback plan

- If the new deployment fails, redeploy the recorded previous successful production commit/build using the deployment platform's supported rollback flow.
- If a code rollback is required, use a reviewed revert or redeploy the preserved production commit; do not force-push or reset `main`.
- Restore the database or uploaded-image backup only if data was actually changed or corrupted and only after stopping writes and confirming the restore target. A code rollback alone does not restore volume contents.
- Re-run health, login, destination search, image persistence and itinerary smoke checks after rollback.

## Explicitly out of scope until approval

- Merging PR #5 or changing the production `main` branch.
- Deploying the feature branch to Railway or Vercel production.
- Changing Railway environment variables, service source, volume, build/start commands, or domains.
- Writing to or replacing the production SQLite database.
- Deleting, moving, or replacing production uploaded images.
