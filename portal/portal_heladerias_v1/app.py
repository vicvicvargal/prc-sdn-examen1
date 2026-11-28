import functools
import secrets
import time
from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash
import store

store.init()
cfg = store.config()
app = Flask(__name__)
app.config.update(SECRET_KEY=cfg['session_key'],SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SAMESITE='Lax',MAX_CONTENT_LENGTH=16384)


@app.before_request
def csrf():
    if request.method == 'POST':
        token = session.get('csrf','')
        if not token or not secrets.compare_digest(token,request.form.get('csrf','')):
            abort(400,'Formulario vencido; recarga la pagina.')


@app.context_processor
def context():
    if 'csrf' not in session:
        session['csrf'] = secrets.token_hex(24)
    return dict(csrf=session['csrf'],addresses=store.addresses,now=time.time())


def login_required(fn):
    @functools.wraps(fn)
    def wrapped(*args,**kwargs):
        if not session.get('logged'):
            return redirect(url_for('login'))
        return fn(*args,**kwargs)
    return wrapped


@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        if (request.form.get('username')==cfg['portal_user'] and
                check_password_hash(cfg['portal_password_hash'],request.form.get('password',''))):
            session.clear()
            session['logged']=True
            return redirect(url_for('index'))
        flash('Usuario o contrasena incorrectos.')
    return render_template('login.html')


@app.post('/logout')
@login_required
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.get('/')
@login_required
def index():
    with store.db() as c:
        sites = [dict(x) for x in c.execute('SELECT * FROM sites ORDER BY id')]
        jobs = [dict(x) for x in c.execute('SELECT * FROM jobs ORDER BY id DESC LIMIT 30')]
    return render_template('index.html',sites=sites,jobs=jobs)


@app.post('/sites')
@login_required
def create():
    try:
        job = store.create_site(request.form.get('name',''),request.form.get('wan',''),
                                request.form.get('site_id') or None,
                                request.form.get('medium')=='on')
        return redirect(url_for('job',job_id=job))
    except (ValueError,TypeError) as error:
        flash(str(error))
        return redirect(url_for('index'))


@app.post('/sites/<int:site_id>/<action>')
@login_required
def operation(site_id,action):
    try:
        if action=='delete' and request.form.get('confirm')!=f'R{site_id}':
            raise ValueError(f'Para retirar el sitio escribe R{site_id}.')
        job = store.operate(site_id,action,request.form.get('name'),
                             request.form.get('medium')=='on')
        return redirect(url_for('job',job_id=job))
    except ValueError as error:
        flash(str(error))
        return redirect(url_for('index'))


@app.get('/jobs/<int:job_id>')
@login_required
def job(job_id):
    with store.db() as c:
        row = c.execute('SELECT * FROM jobs WHERE id=?',(job_id,)).fetchone()
    if not row:
        abort(404)
    log = store.DATA / 'jobs' / str(job_id) / 'ansible.log'
    content = log.read_text(errors='replace')[-120000:] if log.exists() else 'Pendiente de ejecucion...'
    return render_template('job.html',job=dict(row),log=content)
