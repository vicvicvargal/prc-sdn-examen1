"""Una operacion a la vez. Ansible es el unico motor de configuracion."""
import fcntl
import json
import os
import signal
import subprocess
import time
import store


def inventory(site):
    def router(ip,**values):
        return dict(ansible_host=ip,ansible_connection='ansible.netcommon.network_cli',
                    ansible_network_os='cisco.ios.ios',ansible_network_cli_ssh_type='paramiko',
                    **values)
    return {'all':{'children':{
        'branch':{'hosts':{f"R{site['id']}":router(site['wan'],site=site,**store.addresses(site))}},
        'hubs':{'hosts':{'R1':router('192.168.150.143',cloud=1),
                          'R2':router('192.168.150.12',cloud=2)}},
        'zabbix_api':{'hosts':{'Zabbix':dict(ansible_host='192.168.150.142',
            ansible_connection='ansible.netcommon.httpapi',
            ansible_network_os='community.zabbix.zabbix',ansible_httpapi_port=80,
            ansible_httpapi_use_ssl=False,ansible_zabbix_url_path='zabbix',
            ansible_user='Admin')}}}}}


def execute(job):
    cfg = store.config()
    site = json.loads(job['payload'])
    directory = store.DATA / 'jobs' / str(job['id'])
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    inv = directory / 'inventory.json'
    inv.write_text(json.dumps(inventory(site),indent=2))
    values = {k:cfg[k] for k in ('router_password','vpn_key','snmp_auth','snmp_priv','zabbix_password')}
    values.update(operation=job['action'],target_name=f"R{site['id']}",
                  target_wan=site['wan'],target_id=site['id'],
                  site=site,**store.addresses(site))
    extra = directory / 'private.json'
    extra.write_text(json.dumps(values))
    extra.chmod(0o600)
    env = dict(os.environ,ANSIBLE_CONFIG=str(store.ROOT/'ansible'/'ansible.cfg'),
               ANSIBLE_NOCOLOR='1',ANSIBLE_HOST_KEY_CHECKING='False',
               ANSIBLE_DISPLAY_ARGS_TO_STDOUT='False')
    playbook = 'retirar.yml' if job['action']=='delete' else 'alta.yml'
    command = [cfg['ansible_playbook'],'-i',str(inv),str(store.ROOT/'ansible'/playbook),
               '-e',f'@{extra}']
    try:
        with (directory/'ansible.log').open('w') as log:
            log.write(f"Operacion {job['action']} para R{site['id']}\n")
            log.flush()
            process = subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                       cwd=store.ROOT/'ansible',env=env,start_new_session=True)
            try:
                output,_ = process.communicate(timeout=900)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGTERM)
                try:
                    output,_ = process.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid,signal.SIGKILL)
                    output,_ = process.communicate()
                raise RuntimeError('Ansible supero el limite de 15 minutos; verifica el router antes de reintentar.')
            text = output.decode(errors='replace')
            for secret in values.values():
                if isinstance(secret,str) and len(secret)>=8 and secret in (cfg['router_password'],cfg['vpn_key'],cfg['snmp_auth'],cfg['snmp_priv'],cfg['zabbix_password']):
                    text = text.replace(secret,'[OCULTO]')
            log.write(text)
            if process.returncode:
                raise RuntimeError('Ansible reporto un error. Revisa la primera tarea FAILED en la bitacora.')
    finally:
        extra.unlink(missing_ok=True)


def main():
    store.init()
    lock = (store.DATA/'worker.lock').open('w')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    with store.db() as c:
        interrupted = [dict(x) for x in c.execute("SELECT * FROM jobs WHERE status='ejecutando'")]
    for job in interrupted:
        (store.DATA/'jobs'/str(job['id'])/'private.json').unlink(missing_ok=True)
        store.finish(job['id'],False,'El worker se reinicio; reintenta para reconciliar la configuracion.')
    while True:
        with store.db() as c:
            row = c.execute("SELECT * FROM jobs WHERE status='pendiente' ORDER BY id LIMIT 1").fetchone()
            job = dict(row) if row else None
            if job:
                c.execute("UPDATE jobs SET status='ejecutando' WHERE id=?",(job['id'],))
        if not job:
            time.sleep(2)
            continue
        try:
            execute(job)
        except Exception as error:
            store.finish(job['id'],False,str(error))
        else:
            store.finish(job['id'],True)


if __name__=='__main__':
    main()
