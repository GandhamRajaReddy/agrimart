#!/usr/bin/env bash
# Run from the repository root on a local Docker daemon. Only disposable data is used.
set -euo pipefail
umask 077
image=$(docker image inspect --format '{{.Id}}' "${1:?Pass the built Docker image}")
echo "$image"
dir=$(mktemp -d)
db=
app=
net=agrimart-$(openssl rand -hex 6)
docker network create "$net" >/dev/null
cleanup(){
  set +e
  if [[ -n $app ]]; then docker rm -fv "$app" >/dev/null; fi
  if [[ -n $db ]]; then docker rm -fv "$db" >/dev/null; fi
  docker network rm "$net" >/dev/null
  rm -f "$dir"/{password,config}; rmdir "$dir"
}
trap cleanup EXIT
openssl rand -hex 24 >"$dir/password"
db=$(docker run -d --network "$net" --network-alias db -v "$dir/password:/password:ro" -e POSTGRES_PASSWORD_FILE=/password -e POSTGRES_DB=agrimart postgres:16-alpine@sha256:38fc304aa5b136f221507ef048367b45c83eb46f171b72bb944de128966a79d6)
for i in {1..40};do docker exec "$db" pg_isready -h 127.0.0.1 -U postgres >/dev/null && break; sleep 1; done
cat >"$dir/config" <<VARS
DJANGO_SECRET_KEY=$(openssl rand -hex 40)
DJANGO_SETTINGS_MODULE=config.settings.production
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost
RUN_MIGRATIONS=1
DJANGO_SESSION_COOKIE_SECURE=False
DATABASE_NAME=agrimart
DATABASE_USER=postgres
DATABASE_HOST=db
DATABASE_PASSWORD=$(cat "$dir/password")
ML_SERVICE_ENABLED=False
VARS
export TEST_DB="$db"
app=$(docker run -d --network "$net" --env-file "$dir/config" --memory=512m -p 127.0.0.1::10000 "$image")
export DISPOSABLE_TEST=1
ready(){
  TEST_PORT=$(docker port "$app" 10000/tcp|cut -d: -f2)
  export TEST_PORT
  for i in {1..65}; do
    if curl -fs "http://127.0.0.1:$TEST_PORT/api/v1/ready/";then echo;return 0;fi
    sleep 1
  done
  echo "Readiness failed" >&2
  return 1
}
ready
docker exec "$app" id -u
docker exec "$app" python manage.py seed_catalog
docker exec "$app" python manage.py makemigrations --check --dry-run
docker exec -e DJANGO_SESSION_COOKIE_SECURE=True -e DJANGO_SECURE_SSL_REDIRECT=True "$app" python manage.py check --deploy
if [[ ${ASEF_OBSERVE:-0} == 1 ]]; then
  node .asef/framework/bin/asef.js editor check --host-observation --kind test -- docker exec "$app" python manage.py test apps --noinput
else
  docker exec "$app" python manage.py test apps --noinput
fi
python -u scripts/asef_smoke.py
docker restart "$app" >/dev/null
ready
test "$(docker exec "$db" psql -U postgres -d agrimart -Atc "SELECT count(*) FROM orders_order WHERE status='CONFIRMED'")" = 1
echo 'App restart persistence passed'
docker exec "$db" createdb -U postgres recovery
docker exec "$db" pg_dump -U postgres -Fc agrimart | docker exec -i "$db" pg_restore -U postgres --exit-on-error -d recovery
test "$(docker exec "$db" psql -U postgres -d recovery -Atc "SELECT count(*) FROM orders_order WHERE status='CONFIRMED'")" = 1
test "$(docker exec "$db" psql -U postgres -d recovery -Atc "SELECT sum(stock_quantity) FROM products_product")" = 59
echo 'Database restore passed'
