import getpass
import json
import secrets
import shutil
from werkzeug.security import generate_password_hash
import store


def password(label):
    while True:
        value = getpass.getpass(label+': ')
        if len(value)>=8:
            return value
        print('Usa al menos 8 caracteres.')


store.DATA.mkdir(mode=0o700,parents=True,exist_ok=True)
store.DATA.chmod(0o700)
path = store.DATA/'secrets.json'
if path.exists():
    print('Se conservan las credenciales existentes.')
else:
    print('Introduce las credenciales actuales del laboratorio. No se guardan en el codigo.')
    cfg = dict(router_password=password('Contrasena SSH del usuario ansible'),
               vpn_key=password('Clave compartida IKEv2'),
               zabbix_password=getpass.getpass('Contrasena del portal Zabbix para Admin: '),
               snmp_auth=password('Clave SNMPv3 de autenticacion'),
               snmp_priv=password('Clave SNMPv3 de cifrado'),
               portal_user=input('Usuario para este portal [victor]: ').strip() or 'victor',
               portal_password_hash=generate_password_hash(password('Nueva contrasena del portal SDN')),
               session_key=secrets.token_hex(32),ansible_playbook=shutil.which('ansible-playbook'))
    if not cfg['ansible_playbook'] or not cfg['zabbix_password']:
        raise SystemExit('Falta Ansible o la contrasena de Zabbix.')
    path.write_text(json.dumps(cfg,indent=2))
    path.chmod(0o600)
store.init(seed=True)
print('IPAM inicializado. Se conservan los datos de instalaciones anteriores.')
