#!/usr/bin/env bash
# Runs EnhanceX on ONE Ubuntu server for testing with made-up data. Not for real customer data.
# The code must be in /opt/enhancex. See docs/install/README_TEST_SERVER.md.
#
#   sudo infra/test-server.sh setup [--domain NAME] [--admin EMAIL]   install or repair. Safe to run again
#   sudo infra/test-server.sh mail                                    connect a mail server
#   sudo infra/test-server.sh inbox                                   without a mail server: read what would have been sent
#   sudo infra/test-server.sh update                                  back up, then get and install the newest code
#   sudo infra/test-server.sh backup                                  back up to /var/backups/enhancex
#   sudo infra/test-server.sh admin bootstrap|reset --email EMAIL     create the first admin, or give the admin a new password
#   sudo infra/test-server.sh status                                  show what is running
set -euo pipefail
umask 022
root=/opt/enhancex home=/srv/enhancex conf=/etc/enhancex/enhancex.env
bin=$root/backend/.venv/bin

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
fail() { echo "Stopped: $*" >&2; exit 1; }

get_env() { [ ! -f $conf ] || sed -n "s/^$1=//p" $conf | tail -1; }
set_env() { # NAME VALUE. Quoted the way systemd reads it
  local new; new=$(mktemp $conf.XXXX) # only root can read what mktemp makes
  [ ! -f $conf ] || grep -v "^$1=" $conf > "$new" || true
  printf '%s="%s"\n' "$1" "$(printf %s "$2" | sed 's/[\\"$`]/\\&/g')" >> "$new"
  mv "$new" $conf
}
as_app() { # runs a command with the same user and settings as the service
  systemd-run --quiet --wait --collect --pipe -p User=enhancex -p Group=enhancex -p UMask=0077 -p WorkingDirectory=$root/backend -p EnvironmentFile=$conf "$@"
}
wait_for() { # SECONDS COMMAND...
  local end=$((SECONDS + $1)); shift
  until "$@" >/dev/null 2>&1; do [ $SECONDS -lt $end ] || return 1; sleep 1; done
}
block() { curl -sf -X POST -H 'content-type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"eth_blockNumber","params":[]}' http://127.0.0.1:8545 | grep -E '"0x[1-9a-f]' >/dev/null; }
ready() { curl -sf http://127.0.0.1:8000/api/v1/health/ready; }
restart_app() {
  systemctl restart enhancex enhancex-worker
  wait_for 60 ready || { journalctl -u enhancex -n 30 --no-pager; fail "the app did not start. Its log is above"; }
}

start_https() { # tries again, because Caddy sometimes fails on its first start
  local try
  for try in 1 2 3; do
    systemctl restart caddy && return
    echo "The HTTPS server did not start (try $try of 3)"
    journalctl -u caddy -n 20 --no-pager -o cat | grep -E '"level":"(error|warn)"|^Error|rror:' || true
    ss -ltnp "( sport = :80 or sport = :443 or sport = :2019 )"
    sleep 5
  done
  return 1
}

check_server() {
  local memory disk
  [ "$(cd "$(dirname "$0")/.." && pwd)" = $root ] || fail "put the code in $root first"
  command -v apt-get >/dev/null && [ -d /run/systemd/system ] || fail "this needs an Ubuntu server with systemd"
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null || fail "this needs Ubuntu 24.04 or newer"
  memory=$(awk '/MemTotal/ {print int($2 / 1048576 + 0.5)}' /proc/meminfo) disk=$(df --output=avail -BG $root | tail -1 | tr -dc 0-9)
  [ "$memory" -ge 7 ] || fail "this server has $memory GB of memory. Use at least 8 GB, or 16 GB for several testers"
  [ -f $conf ] || [ "$disk" -ge 12 ] || fail "only $disk GB of disk is free. Use at least 12 GB"
  notebooks=$(((memory - 5) / 2)) # each notebook may use 2 GB
  [ "$notebooks" -ge 1 ] || notebooks=1
}

setup() {
  local domain="" admin="" password notebooks
  while [ $# -gt 0 ]; do
    case "$1" in
    --domain) domain=${2:?--domain needs a name}; shift 2 ;;
    --admin) admin=${2:?--admin needs an email address}; shift 2 ;;
    *) fail "unknown option $1" ;;
    esac
  done
  [[ -z $domain || $domain =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ ]] || fail "give the domain without https://, such as test.example.com"
  check_server

  say "1/6 Installing system packages"
  export DEBIAN_FRONTEND=noninteractive
  local packages=(python3-venv curl git ca-certificates)
  command -v docker >/dev/null || packages+=(docker.io)
  [ -z "$domain" ] || command -v caddy >/dev/null || packages+=(caddy)
  apt-get update -qq && apt-get install -y -qq "${packages[@]}" >/dev/null
  systemctl enable --quiet --now docker
  id enhancex >/dev/null 2>&1 || useradd --system --create-home --home-dir $home --shell /usr/sbin/nologin enhancex
  usermod -aG docker enhancex
  install -d -o enhancex -g enhancex -m 700 $home $home/data $home/vault $home/keys $home/mail $home/besu
  install -d -m 755 /etc/enhancex

  say "2/6 Building EnhanceX (a few minutes the first time)"
  [ -x $bin/python ] || python3 -m venv $root/backend/.venv
  $bin/pip install -q --disable-pip-version-check -e $root/backend
  docker run --rm -v $root/frontend:/src -w /src node:22-slim sh -c "npm ci --silent && npm run build" >/dev/null
  docker build -q -t enhancex-notebook:latest $root/infra/notebook >/dev/null

  say "3/6 Writing the settings"
  if [ ! -f $conf ]; then
    ! docker volume inspect enhancex-server-postgres >/dev/null 2>&1 || fail "a database from an earlier install exists, but its settings file $conf is gone. Restore that file"
    password=$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')
    set_env EX_DATABASE_URL "postgresql+psycopg://enhancex:$password@127.0.0.1:5433/enhancex"
    set_env EX_DATA_DIR $home/data; set_env EX_VAULT_DIR $home/vault; set_env EX_MAIL_DIR $home/mail
    set_env EX_MASTER_KEY_FILE $home/keys/master.key; set_env EX_CHAIN_WRITER_KEY_FILE $home/keys/chain-writer.key
    set_env EX_PUBLIC_URL http://localhost:8000; set_env EX_COOKIE_SECURE false
  fi
  set_env EX_NOTEBOOK_MAX_SESSIONS "$notebooks"
  if [ -n "$domain" ]; then set_env EX_PUBLIC_URL "https://$domain"; set_env EX_COOKIE_SECURE true; fi

  say "4/6 Starting the database and the blockchain"
  if ! docker start enhancex-server-postgres >/dev/null 2>&1; then
    password=$(get_env EX_DATABASE_URL | sed 's|.*//enhancex:\([^@]*\)@.*|\1|')
    # The password goes through the environment, so it does not show up in the process list.
    POSTGRES_PASSWORD=$password docker run -d --name enhancex-server-postgres --restart unless-stopped -p 127.0.0.1:5433:5432 -e POSTGRES_USER=enhancex -e POSTGRES_PASSWORD \
      -v enhancex-server-postgres:/var/lib/postgresql/data postgres:16 >/dev/null
  fi
  block || runuser -u enhancex -- env HOME=$home BESU_DIR=$home/besu BESU_RESTART=unless-stopped $root/infra/besu/dev-network.sh up
  wait_for 90 docker exec enhancex-server-postgres pg_isready -h 127.0.0.1 -U enhancex || fail "the database did not start. See: docker logs enhancex-server-postgres"
  wait_for 120 block || fail "the blockchain did not start. See: docker logs besu1"
  as_app $bin/enhancex-admin init-keys
  as_app $bin/enhancex-admin migrate
  if [ -z "$(get_env EX_CHAIN_FACTORY_ADDRESS)" ]; then
    local line; line=$(as_app $bin/enhancex-admin deploy-factory | grep '^EX_CHAIN_FACTORY_ADDRESS=')
    set_env EX_CHAIN_FACTORY_ADDRESS "${line#*=}"
  fi

  say "5/6 Starting the app"
  cp $root/infra/systemd/enhancex.service $root/infra/systemd/enhancex-worker.service /etc/systemd/system/
  systemctl daemon-reload
  systemctl enable --quiet enhancex enhancex-worker
  restart_app
  as_app $bin/enhancex-admin check

  say "6/6 Opening it"
  if [ -n "$domain" ]; then
    if [ -f /etc/caddy/Caddyfile ] && ! grep -q "EnhanceX test server" /etc/caddy/Caddyfile; then cp /etc/caddy/Caddyfile "/etc/caddy/Caddyfile.before-enhancex"; fi
    printf '# EnhanceX test server. Written by infra/test-server.sh\n%s {\n\treverse_proxy 127.0.0.1:8000\n}\n' "$domain" > /etc/caddy/Caddyfile
    systemctl enable --quiet caddy
    start_https || fail "the HTTPS server did not start. Its log is above. Nothing else may use ports 80 and 443"
    if command -v ufw >/dev/null && ufw status | grep "Status: active" >/dev/null; then ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null; fi
    if wait_for 90 curl -sf "https://$domain/api/v1/health/live" || { [ "$domain" = localhost ] && curl -skf https://localhost/api/v1/health/live >/dev/null; }; then
      echo "HTTPS works: https://$domain"
    else
      echo "HTTPS does not answer yet. Check that $domain points to this server, and that your provider's firewall allows ports 80 and 443. Caddy keeps trying: journalctl -u caddy"
    fi
  else
    local url; url=$(get_env EX_PUBLIC_URL | tr -d '"')
    if [ "$url" = http://localhost:8000 ]; then
      echo "The app is only reachable from this server. On your own computer run:  ssh -N -L 8000:localhost:8000 YOUR_LOGIN@SERVER_ADDRESS"
      echo "Leave that open, then open http://localhost:8000"
    else echo "Open $url"; fi
  fi
  [ "$(get_env EX_MAIL_BACKEND)" = '"smtp"' ] || echo "No mail server is connected, so emails are kept here. Read them with: sudo $0 inbox"
  [ -z "$admin" ] || as_app $bin/enhancex-admin bootstrap --email "$admin" || true
  echo; echo "Done. Use made-up data only: this server has no KMS, no gVisor and no second machine."
}

mail() {
  local host port user password from
  [ -f $conf ] || fail "run setup first"
  read -rp "Mail server (such as smtp.example.com): " host
  read -rp "Port [587]: " port
  read -rp "User name: " user
  read -rsp "Password (not shown): " password; echo
  read -rp "Send from (such as no-reply@example.com): " from
  [ -n "$host" ] && [ -n "$from" ] || fail "the mail server and the sender are needed"
  # Signs in without sending anything. The password goes through standard input, not the command line.
  printf '%s\n%s\n%s\n%s\n' "$host" "${port:-587}" "$user" "$password" | $bin/python -c '
import smtplib, ssl, sys
host, port, user, password = sys.stdin.read().split("\n")[:4]
try:
    with smtplib.SMTP(host, int(port), timeout=20) as s:
        s.starttls(context=ssl.create_default_context())
        if user: s.login(user, password)
except Exception as e:
    sys.exit(f"The mail server refused: {type(e).__name__}: {e}")' || fail "nothing was changed"
  set_env EX_SMTP_HOST "$host"; set_env EX_SMTP_PORT "${port:-587}"; set_env EX_SMTP_USER "$user"; set_env EX_SMTP_PASSWORD "$password"
  set_env EX_MAIL_FROM "EnhanceX <$from>"; set_env EX_MAIL_BACKEND smtp
  restart_app
  echo "The mail server accepted the sign-in. New emails are sent from now on."
}

inbox() {
  # Key files are copied to the home folder of the person running this, so they can download them.
  local who=${SUDO_USER:-root} folder
  folder=$(getent passwd "$who" | cut -d: -f6)/enhancex-inbox
  install -d -o "$who" -m 700 "$folder"
  python3 -I - $home/mail "$folder" <<'P'
import email, email.policy, pathlib, re, sys
mail, folder = map(pathlib.Path, sys.argv[1:])
files = sorted(mail.glob("*.eml"))
for f in files[-30:]:
    m = email.message_from_bytes(f.read_bytes(), policy=email.policy.default)
    text = m.get_body(("plain",)).get_content()
    print(f"\nTo:      {m['To']}\nSubject: {m['Subject']}")
    for link in re.findall(r"https?://\S+", text):
        print("Link:   ", link)
    for a in m.iter_attachments():
        to = folder / re.sub(r"[^\w.@-]", "_", m["To"])
        to.mkdir(mode=0o700, exist_ok=True)
        name = to / re.sub(r"[^\w.-]", "_", a.get_filename())
        name.write_text(a.get_content().decode() if isinstance(a.get_content(), bytes) else str(a.get_content()))
        print("Key file:", name)
print("\nNo emails yet" if not files else f"\n{len(files)} emails, newest last")
P
  chown -R "$who" "$folder"
}

backup() {
  install -d -m 700 /var/backups/enhancex
  PG_DUMP="docker exec enhancex-server-postgres pg_dump -Fc -U enhancex enhancex" DATA_DIR=$home/data VAULT_DIR=$home/vault $root/infra/backup.sh /var/backups/enhancex
  echo "Copy it off this server. Keep $home/keys/master.key somewhere else: the backup cannot be read without it."
}

update() {
  [ -f $conf ] || fail "run setup first"
  backup
  git -C $root pull --ff-only
  exec "$root/infra/test-server.sh" setup # the new version of this script
}

status() {
  systemctl --no-pager --lines=0 status enhancex enhancex-worker | grep -E "●|Active:" || true
  docker ps --format '{{.Names}}: {{.Status}}' | grep -E "^(besu|enhancex-server)" || true
  as_app $bin/enhancex-admin status
}

admin() { as_app $bin/enhancex-admin "$@"; }

main() {
  case "${1:-}" in
  setup | mail | inbox | update | backup | admin | status) [ "$(id -u)" = 0 ] || fail "run this with sudo"; "$@" ;;
  *) sed -n '2,12p' "$0"; exit 1 ;;
  esac
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then main "$@"; exit; fi # stops here, because an update replaces this file
