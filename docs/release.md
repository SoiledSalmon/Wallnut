# Wallnut release runbook

[Wallnut](../README.md) · [Acceptance criteria](public-demo.md)

## Budget and accounts

The combined ceiling is ₹500 per month including taxes, compute, databases, storage, bandwidth, builds, domains and AI. Target ₹0. The configuration assumes dedicated free resources. A configuration file cannot enforce account billing. Do not launch on a paid workspace, enable paid overages or attach a payment method for this demo. If a free allowance is unavailable, pause the launch. Recheck terms and the account dashboards at deployment and monthly.

| Resource | Configuration | Stop condition |
| --- | --- | --- |
| [Render](https://render.com/docs/free) | One free web service, provider HTTPS address, no payment method | Allow sleep and suspension when hours, builds or transfer are exhausted |
| [Neon](https://neon.com/pricing) | Free project, direct PostgreSQL connection, autosuspend | Pause traffic at 80% of storage, compute or egress |
| [MongoDB Atlas](https://www.mongodb.com/docs/atlas/reference/free-shared-limitations/) | Dedicated free cluster, nearby region | Pause traffic at 80% storage or transfer usage |
| CI, AI and domain | Included GitHub Actions minutes only, hosted Gemini disabled, no purchased domain | Disable paid Actions usage and paid upgrades |

## Separate Linux server option

Use this option only on a dedicated remote server with Docker Compose v2 and an existing DNS hostname. Keep the development computer private. The server must already fit the ₹500 combined monthly ceiling, including the public IP, storage, DNS, backups, traffic, tax and any build minutes. This package does not buy or provision a server.

1. Copy the release archive to the remote server and extract it in a private directory. Point the chosen hostname at that server. Permit inbound TCP 443 for the gateway and keep administration access restricted. No database port or application port needs public access.
2. In the extracted directory on that server, create a private environment file once. Replace the example hostname with the actual DNS name. Keep the file outside version control and back it up securely with the persistent volumes. Do not regenerate the secrets on upgrade.

```sh
umask 077
(
  set -euC
  {
    printf 'DEMO_HOST=%s\n' 'demo.example.org'
    for key in PG_ADMIN PG_APP MONGO_ADMIN MONGO_APP; do
      secret=$(openssl rand -hex 32)
      printf '%s=%s\n' "$key" "$secret"
    done
  } > .env
)
```

3. Validate and start on that server. Use quiet configuration validation because unredacted configuration includes credentials.

```sh
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 240
docker compose ps
```

4. Caddy obtains HTTPS certificates through [TLS-ALPN](https://caddyserver.com/docs/automatic-https#tls-alpn-challenge). The containers share a [private network namespace](https://docs.docker.com/compose/how-tos/networking/). Both databases listen on its loopback interface. Runtime database users are created during first initialization. Dedicate the MongoDB instance to this project because its application role creates and removes session databases.
5. Check the HTTPS readiness route and run the public browser verification below. Test restart continuity during a live demo. To roll back, redeploy the previous release using the same Compose project name, volumes and secret file. Use `docker compose stop` to suspend the service. Preserve the data volumes.

## Managed hosting option

1. Use a dedicated Neon database and role with schema creation rights. Supply the direct TLS URI as POSTGRES_URL. Session locks and search paths require session affinity. Avoid transaction poolers. Prefer sslmode=verify-full with the system certificate store.
2. Use a dedicated Atlas project and free cluster. Restrict access to the web service's outbound addresses. Use a dedicated database user with read and write, collection creation, GridFS and database cleanup rights across this demo's generated wn_ databases. Never grant access to unrelated databases. Store its TLS connection URI in MONGO_URL.
3. Review the release files in a repository accessible to the deployment service. Use the [Render Blueprint](https://render.com/docs/blueprint-spec) in render.yaml. Confirm the free plan, Singapore region or a closer shared region, no paid overages and the two secrets in the provider dashboard. Never place keys in Git, a screenshot, a URL shared with visitors or a support log.
4. The GitHub workflow runs the suite on disposable databases, builds the image, runs the full Chrome journey against the container and audits dependencies. Subsequent deploys require successful checks. Review the initial build separately. Confirm the actual running revision and the service's HTTPS address.
5. Verify /healthz and /readyz. The first is process liveness. The second checks both databases and may wake them. Render uses liveness only. Do not keep free services awake with scheduled pings.
6. Run the public verification below. Confirm both visitor sessions, repeat after a restart, inspect usage and logs, and record the revision, observed address, test outcomes and billing settings before announcing the demo.

## Optional Gemini verification

Keep the Blueprint defaults until a dedicated project with billing disabled is confirmed. Store GEMINI_API_KEY as a secret. Set EXTRACTOR=gemini, AI_SESSION_LIMIT=1, AI_DAILY_LIMIT=3 and WALLNUT_FREE_GEMINI=1 together. The flag records operator confirmation only. PostgreSQL counts attempts across visitors by UTC day. The server rejects limits above 5 per session or 25 per day. No call count guarantees a monetary ceiling.

In a fresh demo request an explanation, then verify another AI request is limited. In another session explicitly submit "Paid INR 275 at Fictional Cafe on 19-11-2026" for Gemini extraction. Check the provider usage and review the amount, sign and date before confirmation. Verify the fourth attempt across fresh sessions falls back or is limited. Remove the flag and key and restore Blueprint defaults to disable AI.

## Verification

Run `.\Wallnut.cmd test` for the disposable database suite. Run `.\Wallnut.cmd browser` on Windows for the local release profile and Chrome dependencies. From a checkout with these dependencies and installed Chrome, run the same visitor journeys against the deployed HTTPS origin in PowerShell.

```powershell
$env:WALLNUT_TEST_URL = 'https://REPLACE-WITH-THE-DEPLOYED-HOST'
try { node tests/browser.cjs } finally { Remove-Item Env:WALLNUT_TEST_URL }
```

Chrome is the default. For Microsoft Edge, set WALLNUT_BROWSER=msedge in the test shell.

The suite uses temporary fictional visitors, closes them after successful checks, and writes screenshots to ignored .wallnut storage. It covers desktop widths 1440 and 1024, touch widths 390 and 320, automated accessibility rules, keyboard focus, mock slow and failed starts, receipts, duplicate resolution, decision comparisons, audit edits, restoration and visitor isolation. The simulations do not measure a provider cold start. Check that separately after idle time. Verify physical touch and screen reader behavior before claiming device or accessibility conformance.

## Operation and rollback

Run one worker per deployment. New sessions last 30 minutes. The public profile allows up to 16 temporary workspaces, 24 session-start or reset requests and 1,200 other API calls per process per minute, and 100 POST actions per visitor excluding reset and end. Counts include explanations. Normalized receipt storage is capped at 8 MiB per demo. Uploads are limited to 5 MiB and 12 megapixels each. One image is decoded at a time. Local Tesseract runs in the container. Windows uses Windows OCR. Failed OCR leaves manual review available.

Monitor health, 429 capacity responses, 503 storage failures, slow responses, database size, active sessions, build minutes and outbound transfer. The service logs status and latency for slow or limited requests without application access logs. Cleanup runs on public startup and every minute while awake. Sleeping instances resume cleanup on wake. Do not log evidence or connection strings. After a failed submission, inspect the ledger before retrying. Repeating the same manual form submission uses the same operation ID.

For an incident, suspend new traffic, retain the last known working image revision and restore that revision using the hosting dashboard. Do not run reset scripts or destructive test fixtures on hosted storage. If the preceding version cannot read a migrated demo schema, allow temporary sessions to expire and clean up before reverting. Check readiness, a fresh session, one purchase, audit verification and isolation again. Pause the service immediately if account settings could produce unexpected charges.
