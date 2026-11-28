"""IPAM transaccional y cola persistente; no ejecuta comandos de red."""
import ipaddress
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('SDN_DATA', ROOT / 'runtime'))


@contextmanager
def db():
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    connection = sqlite3.connect(DATA / 'ipam.sqlite3', timeout=30)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute('PRAGMA foreign_keys=ON')
        connection.execute('BEGIN IMMEDIATE')
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init(seed=False):
    with db() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS sites (
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, wan TEXT NOT NULL,
          medium INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL,
          wanted TEXT NOT NULL DEFAULT 'present', quarantine REAL NOT NULL DEFAULT 0,
          updated REAL NOT NULL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS jobs (
          id INTEGER PRIMARY KEY AUTOINCREMENT, site_id INTEGER NOT NULL,
          action TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL,
          created REAL NOT NULL, finished REAL, error TEXT NOT NULL DEFAULT '')''')
        if seed:
            for n, name in ((3,'Mazate'),(4,'Suchi'),(5,'Zacapa'),(6,'Reu')):
                c.execute('INSERT OR IGNORE INTO sites '
                          '(id,name,wan,status,updated) VALUES (?,?,?,?,?)',
                          (n,name,f'192.168.150.{n+10}','activo',time.time()))


def config():
    return json.loads((DATA / 'secrets.json').read_text())


def addresses(site):
    n = int(site['id'])
    return dict(hostname=f'R{n}', loopback=f'10.254.0.{n}',
                lan=f'10.{14+n}.0.0/24', gateway=f'10.{14+n}.0.1',
                lan6=f'2001:414:{n}::/64', gateway6=f'2001:414:{n}::1',
                lan2=f'10.{14+n}.1.0/24', gateway2=f'10.{14+n}.1.1',
                lan26=f'2001:414:{n}:1::/64', gateway26=f'2001:414:{n}:1::1',
                tunnel100=f'10.253.1.{n}', tunnel200=f'10.253.2.{n}')


def enqueue(c, site, action, previous_medium=False):
    payload = dict(site)
    payload['previous_medium'] = bool(previous_medium)
    cur = c.execute('INSERT INTO jobs(site_id,action,payload,status,created) '
                    'VALUES (?,?,?,?,?)',
                    (site['id'],action,json.dumps(payload),'pendiente',time.time()))
    c.execute('UPDATE sites SET status=?,wanted=?,updated=? WHERE id=?',
              ('retirando' if action == 'delete' else 'aprovisionando',
               'absent' if action == 'delete' else 'present',time.time(),site['id']))
    return cur.lastrowid


def create_site(name, wan, site_id=None, medium=False):
    name = name.strip()
    if not 1 <= len(name) <= 80 or any(ord(x)<32 for x in name):
        raise ValueError('Nombre requerido, de 1 a 80 caracteres y sin saltos de linea.')
    address = ipaddress.IPv4Address(wan.strip())
    if address not in ipaddress.IPv4Network('192.168.150.0/24'):
        raise ValueError('La WAN debe pertenecer a 192.168.150.0/24.')
    if int(str(address).split('.')[-1]) in (0,1,2,12,128,140,142,143,254,255):
        raise ValueError('Direccion reservada para infraestructura.')
    # Las WAN nuevas quedan fuera del DHCP VMware .150-.254.
    if int(str(address).split('.')[-1]) >= 150:
        raise ValueError('Usa una WAN fija inferior a .150, fuera del DHCP de VMware.')
    now = time.time()
    with db() as c:
        held = [dict(x) for x in c.execute('SELECT * FROM sites')]
        reserved = [x for x in held if x['status']!='retirado' or x['quarantine']>now]
        if any(x['wan']==str(address) for x in reserved):
            raise ValueError('La WAN ya esta reservada o en cuarentena.')
        if site_id is None:
            used = {x['id'] for x in reserved}
            site_id = next((n for n in range(7,100) if n not in used),None)
            if site_id is None:
                raise ValueError('No quedan IDs disponibles.')
        site_id = int(site_id)
        if not 3 <= site_id <= 99:
            raise ValueError('El ID de sucursal debe estar entre 3 y 99.')
        if any(x['id']==site_id for x in reserved):
            raise ValueError('El ID ya esta reservado o en cuarentena.')
        site = dict(id=site_id,name=name,wan=str(address),medium=int(medium))
        c.execute('''INSERT INTO sites(id,name,wan,medium,status,updated)
          VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
          name=excluded.name,wan=excluded.wan,medium=excluded.medium,
          status=excluded.status,updated=excluded.updated,quarantine=0''',
          (site_id,name,str(address),int(medium),'aprovisionando',now))
        return enqueue(c,site,'create')


def operate(site_id, action, name=None, medium=None):
    with db() as c:
        row = c.execute('SELECT * FROM sites WHERE id=?',(site_id,)).fetchone()
        if not row:
            raise ValueError('Sitio inexistente.')
        site = dict(row)
        if site['status'] not in ('activo','error'):
            raise ValueError('El sitio ya tiene una operacion en curso o esta retirado.')
        previous = bool(site['medium'])
        if action == 'retry':
            action = 'delete' if site['wanted']=='absent' else 'apply'
            last = c.execute('SELECT payload FROM jobs WHERE site_id=? '
                             'ORDER BY id DESC LIMIT 1',(site_id,)).fetchone()
            if last:
                previous = json.loads(last['payload']).get('previous_medium',previous)
        if action not in ('delete','apply','update'):
            raise ValueError('Operacion no permitida.')
        if action == 'update':
            if name is None or not 1 <= len(name.strip()) <= 80:
                raise ValueError('Nombre requerido de 1 a 80 caracteres.')
            if any(ord(x)<32 for x in name):
                raise ValueError('Nombre invalido.')
            site.update(name=name.strip(),medium=int(bool(medium)))
            c.execute('UPDATE sites SET name=?,medium=? WHERE id=?',
                      (site['name'],site['medium'],site_id))
        return enqueue(c,site,action,previous)


def finish(job_id, success, message=''):
    with db() as c:
        job = c.execute('SELECT * FROM jobs WHERE id=?',(job_id,)).fetchone()
        status = ('retirado' if job['action']=='delete' else 'activo') if success else 'error'
        quarantine = time.time()+3600 if success and job['action']=='delete' else 0
        c.execute('UPDATE jobs SET status=?,finished=?,error=? WHERE id=?',
                  ('completado' if success else 'error',time.time(),message,job_id))
        c.execute('UPDATE sites SET status=?,quarantine=?,updated=? WHERE id=?',
                  (status,quarantine,time.time(),job['site_id']))
