# AgriMart commerce rehearsal

The existing React and Django paths feed one image. PostgreSQL runs separately.
This is a staging candidate for the store. The image excludes Harvestify, live
market data credentials, payment processing and durable media storage.

## Run from the AgriMart root

Use a local Linux Docker daemon with BuildKit, Bash, OpenSSL, curl, Python
with Playwright and a Chromium executable. Set CHROMIUM if the executable
is outside /usr/bin/chromium. Use synthetic fixtures only.

```sh
docker build -f Dockerfile.render -t agrimart:review .
bash scripts/asef_local.sh agrimart:review
```

The harness creates a private disposable PostgreSQL instance, publishes the
web port on loopback, seeds six test products and runs the migrations, Django
tests, browser journey, process restart and database restore. It destroys its
containers on exit. Only this loopback run relaxes secure session cookies.
The deploy check runs with the HTTPS flags enabled. Inspect all warnings.
An app restart does not establish a successful release rollback.

To reproduce the ASEF workflow on a fresh checkout use Node 24, check out
ASEF revision fc8298a394c3e10dea1e9da706874e1b3f817b2e separately and run
`node /path/to/asef/bin/asef.js init . --editor`. Follow AI_ENTRYPOINT.md.
Local .asef state stays outside Git. At implementation, set ASEF_OBSERVE=1
to capture the Django test command. Use Vite's --outDir ../dist with
npm --prefix frontend run build -- for the ASEF build-files report at dist.
The ordinary Docker build uses frontend/dist. Preserve the development-only
decision until an independent verifier covers every required service.

## Render staging only

Use an isolated staging database and environment. Select a reviewed revision
containing Dockerfile.render, leave Root Directory blank, select Docker,
enter ./Dockerfile.render and set health check /api/v1/ready/. Disable
automatic deployment while evaluating. Render provides PORT. The public
hostname is read from RENDER_EXTERNAL_HOSTNAME.

Generate DJANGO_SECRET_KEY in Render. Set DATABASE_HOST, DATABASE_PORT,
DATABASE_NAME, DATABASE_USER and DATABASE_PASSWORD using protected settings.
Use a restricted database role and provider-verified TLS. For public
PostgreSQL endpoints configure PGSSLMODE=verify-full and PGSSLROOTCERT to
the provider's CA bundle path. Set DJANGO_ALLOWED_HOSTS to the exact staging
host and CSRF_TRUSTED_ORIGINS to its HTTPS origin. Enable
DJANGO_SECURE_SSL_REDIRECT=True behind a trusted TLS proxy setting
X-Forwarded-Proto. Leave secure cookies enabled and ML_SERVICE_ENABLED=False.
Never add secret values to VITE variables, Git, images or evidence.

Back up before migration. Apply migrations once with a migration role.
For an empty single-instance staging database RUN_MIGRATIONS=1 enables startup
migration. Remove it after the initial run. Normal starts fail on pending
migrations. Existing products start at zero units. Reconcile real quantities
in admin before making them available. Never run seed_catalog on real data.
Deploy UI and API together. Clients must send the reviewed cart item IDs,
quantities and unit prices in lines. Guest and signed-in carts are separate.

## Release blockers

Require hosted HTTPS checks on the exact image, independent acceptance, a
previous working image and a rehearsed data-compatible rollback before DNS
cutover. Stop writes and reconcile stock before any database restore.
Validate restricted-role access, backups, monitoring, performance, abuse
controls and generated API schemas. Verify the real Harvestify model files,
market provider, and all other requested journeys separately. The free web
tier has ephemeral storage and may sleep. Keep customer data out of this trial.

## Trial observations

This checkout's Harvestify health response reported degraded even with HTTP
200. Inspect the feature map. Crop and disease inference were unavailable.
Farmer-facing crop recommendations require regional validation. Keep ML
disabled in the web service until independently reviewed. The trial used
Python 3.12 with the CPU torch and torchvision builds, and pytest 9.0.3
for the final ML suite. The original requirements-dev.txt pins pytest
8.3.5 with known advisories. Avoid that pin pending a new task approval.
Use an isolated test environment with requirements.txt and pytest==9.0.3.

The framework exhausted three plan revisions while adding inventory,
cache and dependency tasks. It declined the fourth revision for the dev
pin. Preserve this limit. Host observations cannot independently approve
a deployment. Django emitted API schema warnings under deploy checks.
