#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ "$(id -u)" -eq 0 ]; then
  echo 'Ejecuta bash install.sh como control, sin sudo delante.'
  exit 1
fi
sudo apt-get update
sudo apt-get install -y python3-flask python3-yaml python3-paramiko gunicorn
if ! command -v ansible-playbook >/dev/null; then
  sudo apt-get install -y ansible-core
fi
ansible-galaxy collection install -r ansible/requirements.yml
/usr/bin/python3 setup_local.py
sdn_dir=$(pwd)
sdn_user=$(id -un)
if [[ "$sdn_dir" == *' '* ]]; then
  echo 'Instala en una ruta sin espacios, por ejemplo ~/sdn-heladerias/portal_heladerias_v1.'
  exit 1
fi
sudo tee /etc/systemd/system/sdn-portal.service >/dev/null <<EOF
[Unit]
Description=Portal SDN Heladerias
After=network-online.target
Wants=network-online.target
[Service]
User=$sdn_user
WorkingDirectory=$sdn_dir
Environment=SDN_DATA=$sdn_dir/runtime
ExecStart=/usr/bin/gunicorn --workers 1 --threads 4 --bind 0.0.0.0:8080 --access-logfile - app:app
Restart=on-failure
UMask=0077
[Install]
WantedBy=multi-user.target
EOF
sudo tee /etc/systemd/system/sdn-portal-worker.service >/dev/null <<EOF
[Unit]
Description=Motor Ansible del portal SDN
After=network-online.target
Wants=network-online.target
[Service]
User=$sdn_user
WorkingDirectory=$sdn_dir
Environment=SDN_DATA=$sdn_dir/runtime
ExecStart=/usr/bin/python3 worker.py
Restart=on-failure
KillMode=control-group
TimeoutStopSec=20
UMask=0077
[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable sdn-portal sdn-portal-worker
sudo systemctl restart sdn-portal sdn-portal-worker
sudo systemctl --no-pager --full status sdn-portal sdn-portal-worker
echo 'Abre http://192.168.150.140:8080'
