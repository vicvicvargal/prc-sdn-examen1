import concurrent.futures
import json
import time
import pytest
import store
from worker import inventory


@pytest.fixture(autouse=True)
def database(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    store.init(seed=True)


def test_addresses():
    a=store.addresses({'id':7})
    assert a['lan']=='10.21.0.0/24'
    assert a['lan6']=='2001:414:7::/64'
    assert a['tunnel100']=='10.253.1.7'


def test_fresh_router_snmp_is_queried_only_after_configuration():
    import yaml
    tasks=yaml.safe_load((store.ROOT/'ansible/roles/sucursal/tasks/main.yml').read_text())
    initial=tasks[0]['cisco.ios.ios_command']['commands']
    assert 'show snmp user' not in initial
    assert initial[2]=='show ip interface brief'
    apply=next(i for i,t in enumerate(tasks) if 'content' in t.get('cisco.ios.ios_config',{}))
    query=next(i for i,t in enumerate(tasks) if t.get('register')=='snmp_users')
    create=next(i for i,t in enumerate(tasks) if t['name']=='Crear usuario de monitoreo si no existe')
    assert apply<query<create
    assert 'snmp_users.stdout[0]' in tasks[create]['when']


def test_ios_observed_canonical_parameters_and_prf_check():
    import yaml
    import jinja2
    path=store.ROOT/'ansible/roles/sucursal'
    template=(path/'templates/spoke.j2').read_text()
    site=dict(id=7,medium=False)
    rendered=jinja2.Environment(undefined=jinja2.StrictUndefined).from_string(template).render(
        site=site,target_name='R7',**store.addresses(site))
    assert 'prf sha256' not in rendered
    for line in ('ip nhrp map 10.253.1.1 192.168.150.143 preference 255',
                 'ipv6 nhrp map FE80::2/128 192.168.150.12 preference 255',
                 'ipv6 nhrp nhs 2001:DB8:100::1 priority 0 cluster 0',
                 'timers bgp 5 15 0',
                 'snmp-server group ZABBIX-GRUPO v3 priv match exact read ZABBIX-LECTURA access ZABBIX-SNMP'):
        assert line in rendered
    tasks=yaml.safe_load((path/'tasks/main.yml').read_text())
    check=next(t for t in tasks if t['name']=='Verificar que PRF sigue siendo SHA256')
    assert 'sdn_proposal.stdout[0]' in check['ansible.builtin.assert']['that'][0]


def test_duplicate_id_and_ip_are_reserved():
    store.create_site('Escuintla','192.168.150.17',7)
    with pytest.raises(ValueError):
        store.create_site('Duplicado','192.168.150.18',7)
    with pytest.raises(ValueError):
        store.create_site('Duplicado','192.168.150.17',8)


@pytest.mark.parametrize('address',['192.168.150.142','192.168.150.143',
                                  '192.168.150.154','10.0.0.7','not-an-ip'])
def test_invalid_wan(address):
    with pytest.raises(ValueError):
        store.create_site('Invalido',address,7)


def test_concurrent_reservation_is_atomic():
    def reserve(n):
        try:
            store.create_site('Concurrente',f'192.168.150.{n}',7)
            return True
        except ValueError:
            return False
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(reserve,[17,18]))==1


def test_failure_retains_addresses_and_retry():
    job=store.create_site('Escuintla','192.168.150.17',7)
    store.finish(job,False,'SSH caido')
    with pytest.raises(ValueError):
        store.create_site('Otra','192.168.150.17',8)
    new=store.operate(7,'retry')
    with store.db() as c:
        assert c.execute('SELECT action FROM jobs WHERE id=?',(new,)).fetchone()[0]=='apply'


def test_delete_quarantine_and_release():
    job=store.create_site('Escuintla','192.168.150.17',7)
    store.finish(job,True)
    removal=store.operate(7,'delete')
    store.finish(removal,True)
    with pytest.raises(ValueError):
        store.create_site('Otra','192.168.150.17',7)
    with store.db() as c:
        c.execute('UPDATE sites SET quarantine=? WHERE id=7',(time.time()-1,))
    store.create_site('Nueva','192.168.150.17',7)


def test_cannot_queue_two_operations_on_one_site():
    store.create_site('Escuintla','192.168.150.17',7)
    with pytest.raises(ValueError):
        store.operate(7,'delete')


def test_update_medium_and_retry_keeps_cleanup_flag():
    job=store.create_site('Escuintla','192.168.150.17',7,True)
    store.finish(job,True)
    job=store.operate(7,'update','Escuintla',False)
    store.finish(job,False,'Prueba')
    retry=store.operate(7,'retry')
    with store.db() as c:
        payload=json.loads(c.execute('SELECT payload FROM jobs WHERE id=?',(retry,)).fetchone()[0])
    assert payload['previous_medium'] is True
    assert payload['medium']==0


def test_inventory_contains_only_target_and_hubs():
    inv=inventory({'id':7,'name':'Escuintla','wan':'192.168.150.17','medium':0})
    groups=inv['all']['children']
    assert list(groups['branch']['hosts'])==['R7']
    assert set(groups['hubs']['hosts'])=={'R1','R2'}
    assert 'password' not in json.dumps(inv)


@pytest.mark.parametrize('returncode',[0,2])
def test_worker_passes_private_vars_as_file_and_cleans(monkeypatch,returncode):
    import worker
    cfg=dict(router_password='test-router-secret',vpn_key='test-vpn-secret',
             snmp_auth='test-auth-secret',snmp_priv='test-priv-secret',
             zabbix_password='test-api-secret',ansible_playbook='/usr/bin/ansible-playbook')
    monkeypatch.setattr(store,'config',lambda:cfg)
    site=dict(id=7,name='Escuintla',wan='192.168.150.17',medium=0)
    job=dict(id=1,action='create',payload=json.dumps(site))
    seen=[]
    class Process:
        def __init__(self,command,**kwargs):
            seen.append(command)
            assert not kwargs.get('shell',False)
            assert (store.DATA/'jobs/1/private.json').exists()
            self.returncode=returncode
        def communicate(self,timeout):
            return b'test-vpn-secret: resultado de prueba',None
    monkeypatch.setattr(worker.subprocess,'Popen',Process)
    if returncode:
        with pytest.raises(RuntimeError):
            worker.execute(job)
    else:
        worker.execute(job)
    assert seen
    assert not (store.DATA/'jobs/1/private.json').exists()
    assert 'test-vpn-secret' not in (store.DATA/'jobs/1/ansible.log').read_text()
    assert 'test-router-secret' not in str(seen)


def test_web_auth_csrf_and_escaping(monkeypatch):
    import sys
    from werkzeug.security import generate_password_hash
    monkeypatch.setattr(store,'config',lambda:dict(session_key='test-key',portal_user='victor',
                       portal_password_hash=generate_password_hash('test-password')))
    sys.modules.pop('app',None)
    import app
    app.app.config['TESTING']=True
    client=app.app.test_client()
    assert client.get('/').status_code==302
    assert client.post('/sites',data={}).status_code==400
    client.get('/login')
    with client.session_transaction() as session:
        token=session['csrf']
    assert client.post('/login',data={'csrf':token,'username':'victor','password':'test-password'}).status_code==302
    response=client.get('/')
    assert response.status_code==200
    with client.session_transaction() as session:
        token=session['csrf']
    response=client.post('/sites',data={'csrf':token,'site_id':7,'name':'<script>x</script>','wan':'192.168.150.17'})
    assert response.status_code==302
    html=client.get('/').get_data(as_text=True)
    assert '&lt;script&gt;' in html
    assert '<script>x</script>' not in html
    assert client.get('/sites/7/delete').status_code==405
