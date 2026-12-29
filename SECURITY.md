# Security and data handling

Wallnut is intended for fictional sample data. The web app isolates temporary demos by browser cookie. Treat that cookie as private. Tabs in one browser profile share a demo. The audit demonstration changes records within that demo only. Legacy CLI resets and the test fixture remain destructive. Public deployment still requires operational limits and privacy checks.

**Data at risk.** Messages, receipt images, extracted details, financial records, audit history, prompts, credentials and connection strings must stay out of public reports, screenshots, logs and example fixtures. Synthetic examples are appropriate. The public demo must make temporary retention, reset and any external AI processing clear.

**Reporting.** Please report suspected cross-session disclosure, unexpected data loss, exposed credentials or similar concerns privately to the maintainers. Use [GitHub private vulnerability reporting](https://github.com/SoiledSalmon/Wallnut/security/advisories/new) when enabled. No dedicated reporting address or response deadline has been published. Avoid posting sensitive reproduction details in public issues.

A useful private report identifies the affected version, expected boundary, observed impact and a minimal example using fictional data. The [public demo requirements](docs/public-demo.md) describe the intended security boundaries.

## Release dependencies

The release image uses pinned packages and excludes the development database downloader. The audit reported [CVE-2026-137940](https://advisories.gitlab.io/pypi/pillow/CVE-2026-137940/) against Pillow 13.0.0. The affected ImageMath arithmetic is absent from Wallnut. Receipt decoding accepts PNG and JPEG only, limits pixels and frames, and transcodes to RGB. The CI exception applies only to this advisory. Recheck on every dependency update, remove the exception when a fixed build is available, and reassess before adding image arithmetic or formats.
