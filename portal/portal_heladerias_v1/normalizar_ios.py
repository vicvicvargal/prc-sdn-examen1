"""Normaliza a la salida observada en IOS IOL 15.7(3)M2 del laboratorio."""
from pathlib import Path
import shutil
import yaml

root = Path(__file__).resolve().parent
role = root / 'ansible/roles/sucursal/tasks/main.yml'
template = root / 'ansible/roles/sucursal/templates/spoke.j2'

for path in (role, template):
    backup = path.with_name(path.name + '.antes_normalizar_ios')
    if not backup.exists():
        shutil.copy2(path, backup)

text = template.read_text()
text = text.replace('match identity remote address 0.0.0.0 0.0.0.0',
                    'match identity remote address 0.0.0.0')
text = text.replace('permit host 192.168.150.142', 'permit 192.168.150.142')
output = []
for line in text.splitlines():
    command = line.strip()
    if command == 'prf sha256':
        continue
    if (command.startswith(('ip nhrp map ', 'ipv6 nhrp map '))
            and ' map multicast ' not in command and ' preference ' not in command):
        line += ' preference 255'
    elif command.startswith(('ip nhrp nhs ', 'ipv6 nhrp nhs ')) and ' priority ' not in command:
        line += ' priority 0 cluster 0'
    elif command == 'timers bgp 5 15':
        line += ' 0'
    elif command.startswith('snmp-server group ZABBIX-GRUPO v3 priv read '):
        line = line.replace('v3 priv read ', 'v3 priv match exact read ')
    output.append(line)
template.write_text('\n'.join(output) + '\n')

tasks = yaml.safe_load(role.read_text())
position = next(i for i, t in enumerate(tasks)
                if t['name'] == 'Aplicar configuracion completa desde plantilla')
tasks[position]['cisco.ios.ios_config']['defaults'] = True
tasks[position]['register'] = 'sdn_config_result'
name = 'Consultar PRF efectivo de la propuesta IKEv2'
if not any(t['name'] == name for t in tasks):
    tasks[position + 1:position + 1] = [
        {'name': name, 'cisco.ios.ios_command': {
            'commands': ['show crypto ikev2 proposal SDN-PROPUESTA']},
         'register': 'sdn_proposal'},
        {'name': 'Verificar que PRF sigue siendo SHA256',
         'ansible.builtin.assert': {
             'that': [r"sdn_proposal.stdout[0] is search('(?im)^\s*PRF\s*:\s*SHA256\s*$')"],
             'fail_msg': 'La propuesta no muestra PRF SHA256. Revisa show crypto ikev2 proposal SDN-PROPUESTA.'}}
    ]
debug = 'Mostrar comandos que Ansible reporta como cambios'
if not any(t['name'] == debug for t in tasks):
    tasks.insert(position + 1, {
        'name': debug,
        'ansible.builtin.debug': {
            'msg': '{{ sdn_config_result.commands | default(sdn_config_result.updates | default([])) }}'},
        'when': 'sdn_config_result.changed'})
role.write_text('---\n' + yaml.safe_dump(tasks,sort_keys=False,allow_unicode=True,width=120))
print('Plantilla adaptada a IOS 15.7(3)M2; verificacion efectiva de PRF SHA256 incluida.')
