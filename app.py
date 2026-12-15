"""Superior Group of Colleges - Exam Office (server).
Run:  pip install -r requirements.txt   then   python app.py
Data is stored in exam_office.db (SQLite). Passwords are stored hashed.
"""
import os, json, sqlite3, secrets, time, datetime, functools
from flask import Flask, request, jsonify, session, send_from_directory, g
from werkzeug.security import generate_password_hash as GH, check_password_hash as CH

BASE = os.path.dirname(os.path.abspath(__file__))
DBP = os.environ.get('DB_PATH', os.path.join(BASE, 'exam_office.db'))
app = Flask(__name__, static_folder=os.path.join(BASE, 'static'), static_url_path='/static')
KF = os.path.join(os.path.dirname(DBP), '.secret_key')
if os.environ.get('SECRET_KEY'):
    app.secret_key = os.environ['SECRET_KEY']
else:
    if not os.path.exists(KF):
        open(KF, 'w').write(secrets.token_hex(32))
    app.secret_key = open(KF).read().strip()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  PERMANENT_SESSION_LIFETIME=datetime.timedelta(hours=12), MAX_CONTENT_LENGTH=50 * 2**20)

COLS = {
    'classes': ['name'],
    'students': ['roll', 'name', 'father', 'cls', 'phone', 'dob', 'address', 'photo'],
    'subjects': ['code', 'name', 'total', 'cls'],
    'attendance': ['roll', 'date', 'status'],
    'marks': ['roll', 'code', 'exam', 'obt'],
    'exams': ['exam', 'cls', 'date', 'code', 'time', 'room', 'invig'],
    'notices': ['id', 'title', 'body', 'date'],
    'users': ['u', 'role', 'name', 'phone', 'email', 'photo', 'subjects'],
}
PK = {'students': 'roll', 'users': 'u', 'classes': 'name', 'subjects': 'code', 'notices': 'id'}
NUM = {'total', 'obt', 'id'}
SETK = ['office', 'set', 'examTypes', 'locks']
DEFAULTS = {
    'office': {'name': 'Superior Group of Colleges', 'controller': 'Prof. Muhammad Aslam', 'phone': '0300-1234567',
               'email': 'exams@superior.edu.pk', 'timing': 'Mon–Sat, 8:00 AM – 2:00 PM', 'room': 'Admin Block, Room 4',
               'session': '2026–2027'},
    'set': {'pass': 40, 'att': 75, 'g': {'A+': 80, 'A': 70, 'B': 60, 'C': 50, 'D': 40}},
    'examTypes': ['Mid Term', 'Annual Exam', 'Monthly Test', 'Pre-Board'],
    'locks': {},
}


class Bad(Exception):
    def __init__(self, m, c=400):
        self.m, self.c = m, c


@app.errorhandler(Bad)
def bad(e):
    try:
        db().rollback()
    except Exception:
        pass
    return jsonify(error=e.m), e.c


def db():
    if 'db' not in g:
        g.db = sqlite3.connect(DBP)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close(_):
    d = g.pop('db', None)
    if d:
        d.close()


def init():
    c = sqlite3.connect(DBP)
    for t, cols in COLS.items():
        defs = [f'{x} {"REAL" if x in NUM else "TEXT"}' + (' PRIMARY KEY' if PK.get(t) == x else '') for x in cols]
        if t == 'students': defs.append("pw TEXT DEFAULT ''")
        if t == 'users': defs.append("p TEXT DEFAULT ''")
        c.execute(f'CREATE TABLE IF NOT EXISTS {t}({",".join(defs)})')
    c.execute('CREATE TABLE IF NOT EXISTS log(id INTEGER PRIMARY KEY AUTOINCREMENT, t TEXT, u TEXT, a TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS ver(k TEXT PRIMARY KEY, v INTEGER)')
    c.execute('CREATE INDEX IF NOT EXISTS ix_marks ON marks(roll,code,exam)')
    c.execute('CREATE INDEX IF NOT EXISTS ix_att ON attendance(roll)')
    first = c.execute('SELECT count(*) FROM users').fetchone()[0] == 0
    c.commit(); c.close()
    if first:
        with app.app_context():
            seed(True, True)


def getver():
    v = {k: 0 for k in [*COLS, *SETK]}
    v.update({r['k']: r['v'] for r in db().execute('SELECT k,v FROM ver')})
    return v


def bump(k):
    db().execute('INSERT INTO ver(k,v) VALUES(?,1) ON CONFLICT(k) DO UPDATE SET v=v+1', (k,))


def conv(c, v):
    if c in NUM: return float(v)
    if c == 'subjects': return json.dumps([str(x) for x in (v or [])])
    return '' if v is None else str(v)


def outv(c, v):
    if c in NUM and v is not None and float(v).is_integer(): return int(v)
    if c == 'subjects': return json.loads(v or '[]')
    return v


def rows(t, where='', args=()):
    cols = COLS[t]
    return [{c: outv(c, r[c]) for c in cols} for r in db().execute(f'SELECT {",".join(cols)} FROM {t} {where}', args)]


def setting(k):
    r = db().execute('SELECT v FROM settings WHERE k=?', (k,)).fetchone()
    return json.loads(r['v']) if r else DEFAULTS[k]


def put_setting(k, v):
    db().execute('INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v', (k, json.dumps(v)))


def log(a, u=None):
    if a:
        d = db()
        d.execute('INSERT INTO log(t,u,a) VALUES(?,?,?)',
                  (datetime.datetime.now().strftime('%d/%m/%Y, %H:%M'), u or session.get('u', '-'), str(a)[:200]))
        d.execute('DELETE FROM log WHERE id NOT IN (SELECT id FROM log ORDER BY id DESC LIMIT 500)')


def replace(t, data, temp=False):
    """Replace a whole table. Password hashes are kept unless a new plain password is sent."""
    if not isinstance(data, list): raise Bad('Invalid data')
    cols, d = COLS[t], db()
    hk = {'students': ('roll', 'pw'), 'users': ('u', 'p')}.get(t)
    keep = {r[0]: r[1] for r in d.execute(f'SELECT {hk[0]},{hk[1]} FROM {t}')} if hk else {}
    try:
        d.execute(f'DELETE FROM {t}')
        for r in data:
            if not isinstance(r, dict): raise Bad('Invalid row')
            vals = [conv(c, r.get(c)) for c in cols]
            if t == 'users' and r.get('role') not in ('Admin', 'Teacher'): raise Bad('Role must be Admin or Teacher')
            if hk:
                h = GH(str(r[hk[1]])) if r.get(hk[1]) else keep.get(str(r.get(hk[0])), '')
                if t == 'users' and not h:
                    if temp: h = GH('changeme123')
                    else: raise Bad('Every staff account needs a password')
                d.execute(f'INSERT INTO {t}({",".join(cols)},{hk[1]}) VALUES({",".join("?" * (len(cols) + 1))})', vals + [h])
            else:
                d.execute(f'INSERT INTO {t}({",".join(cols)}) VALUES({",".join("?" * len(cols))})', vals)
        if t == 'users' and d.execute("SELECT count(*) FROM users WHERE role='Admin'").fetchone()[0] == 0:
            raise Bad('At least one admin account is required')
    except (sqlite3.IntegrityError, ValueError, TypeError, KeyError) as e:
        raise Bad('Invalid or duplicate data: ' + str(e))


def need(*roles):
    def w(f):
        @functools.wraps(f)
        def h(*a, **k):
            r = session.get('role')
            if r not in roles:
                return (jsonify(error='Please sign in again'), 401) if not r else (jsonify(error='Not allowed'), 403)
            return f(*a, **k)
        return h
    return w


FAILS = {}


@app.post('/api/login')
def login():
    b = request.get_json(silent=True) or {}
    u, p = str(b.get('u', '')).strip(), str(b.get('p', ''))
    key = (request.remote_addr, u.lower())
    f = FAILS.get(key, (0, 0))
    if f[0] >= 5 and time.time() < f[1]:
        return jsonify(error='Too many wrong attempts. Wait a minute and try again.'), 429
    d = db()
    r = d.execute('SELECT u,role,p FROM users WHERE u=?', (u,)).fetchone()
    sess = None
    if r and r['p'] and CH(r['p'], p):
        sess = {'u': r['u'], 'role': r['role']}
    else:
        s = d.execute('SELECT roll,pw FROM students WHERE roll=?', (u,)).fetchone()
        if s and ((s['pw'] and CH(s['pw'], p)) or (not s['pw'] and p == s['roll'])):
            sess = {'u': s['roll'], 'role': 'Student', 'roll': s['roll']}
    if not sess:
        FAILS[key] = (f[0] + 1, time.time() + 60)
        return jsonify(error='Wrong username or password'), 401
    FAILS.pop(key, None)
    session.clear(); session.permanent = True; session.update(sess)
    log('Signed in', sess['u']); d.commit()
    return jsonify(sess)


@app.post('/api/logout')
def logout():
    session.clear()
    return jsonify(ok=1)


@app.get('/api/session')
def sess():
    return (jsonify({k: session[k] for k in ('u', 'role', 'roll') if k in session})) if session.get('role') else (jsonify(error='No session'), 401)


def positions(roll, cls, exams):
    subs = {r['code']: r['total'] for r in db().execute('SELECT code,total FROM subjects WHERE cls=?', (cls,))}
    mates = {r['roll'] for r in db().execute('SELECT roll FROM students WHERE cls=?', (cls,))}
    out = {}
    for e in exams:
        tot = {}
        for m in db().execute('SELECT roll,code,obt FROM marks WHERE exam=?', (e,)):
            if m['roll'] in mates and m['code'] in subs:
                o, t = tot.get(m['roll'], (0, 0)); tot[m['roll']] = (o + m['obt'], t + subs[m['code']])
        pct = {r: (o / t * 100 if t else 0) for r, (o, t) in tot.items()}
        if roll in pct: out[e] = 1 + sum(1 for v in pct.values() if v > pct[roll])
    return out


@app.get('/api/data')
@need('Admin', 'Teacher', 'Student')
def data():
    role, sets = session['role'], {k: setting(k) for k in SETK}
    if role == 'Student':
        roll = session['roll']
        s = rows('students', 'WHERE roll=?', (roll,))
        if not s:
            session.clear(); raise Bad('Your account was removed', 401)
        c = s[0]['cls']
        D = dict(classes=rows('classes', 'WHERE name=?', (c,)), students=s, subjects=rows('subjects', 'WHERE cls=?', (c,)),
                 attendance=rows('attendance', 'WHERE roll=?', (roll,)), marks=rows('marks', 'WHERE roll=?', (roll,)),
                 exams=rows('exams', 'WHERE cls=?', (c,)), notices=rows('notices'), users=[], log=[],
                 pos=positions(roll, c, sets['examTypes']))
    else:
        D = {t: rows(t) for t in COLS}
        if role == 'Teacher':
            D['users'] = [u for u in D['users'] if u['u'] == session['u']]; D['log'] = []
        else:
            D['log'] = [dict(r) for r in db().execute('SELECT t,u,a FROM log ORDER BY id DESC LIMIT 150')]
    D.update(sets)
    return jsonify(db=D, ver=getver())


@app.put('/api/c/<name>')
@need('Admin')
def put_c(name):
    if name not in COLS and name not in SETK: raise Bad('Unknown data set', 404)
    b = request.get_json(silent=True) or {}
    cur = getver()[name]
    try:
        same = int(b.get('ver', -1)) == cur
    except (TypeError, ValueError):
        same = False
    if not same: return jsonify(error='Data changed elsewhere', ver=cur), 409
    if name in COLS: replace(name, b.get('rows'))
    else: put_setting(name, b.get('rows'))
    bump(name); log(b.get('a')); db().commit()
    return jsonify(rows=rows(name) if name in COLS else setting(name), ver=getver()[name])


@app.post('/api/marks')
@need('Admin', 'Teacher')
def teacher_marks():
    """Teachers save marks only for their assigned subjects and only for unlocked exams."""
    b, d = request.get_json(silent=True) or {}, db()
    inc = b.get('rows')
    if not isinstance(inc, list): raise Bad('Invalid data')
    me = d.execute('SELECT subjects FROM users WHERE u=?', (session['u'],)).fetchone()
    mine = json.loads(me['subjects'] or '[]') if me else []
    totals = {r['code']: r['total'] for r in d.execute('SELECT code,total FROM subjects')}
    rolls = {r['roll'] for r in d.execute('SELECT roll FROM students')}
    locks = setting('locks')
    ok = lambda code, ex: code in totals and (session['role'] == 'Admin' or ((not mine or code in mine) and not locks.get(ex)))
    for m in list(d.execute('SELECT DISTINCT code,exam FROM marks')):
        if ok(m['code'], m['exam']): d.execute('DELETE FROM marks WHERE code=? AND exam=?', (m['code'], m['exam']))
    n = 0
    for m in inc:
        try:
            code, ex, roll, v = str(m['code']), str(m['exam']), str(m['roll']), float(m['obt'])
        except (KeyError, TypeError, ValueError):
            continue
        if ok(code, ex) and roll in rolls and 0 <= v <= totals[code]:
            d.execute('INSERT INTO marks(roll,code,exam,obt) VALUES(?,?,?,?)', (roll, code, ex, v)); n += 1
    bump('marks'); log(b.get('a')); d.commit()
    return jsonify(rows=rows('marks'), ver=getver()['marks'])


@app.post('/api/me')
@need('Admin', 'Teacher')
def me_update():
    b, d = request.get_json(silent=True) or {}, db()
    r = d.execute('SELECT p FROM users WHERE u=?', (session['u'],)).fetchone()
    if not r: raise Bad('Account not found', 404)
    if b.get('np'):
        if not CH(r['p'], str(b.get('op', ''))): raise Bad('Current password is wrong')
        d.execute('UPDATE users SET p=? WHERE u=?', (GH(str(b['np'])), session['u']))
    d.execute('UPDATE users SET name=?,phone=?,email=?,photo=? WHERE u=?',
              (str(b.get('name', ''))[:80], str(b.get('phone', ''))[:40], str(b.get('email', ''))[:80], str(b.get('photo', ''))[:60000], session['u']))
    bump('users'); log('Updated own profile'); d.commit()
    return jsonify(user=rows('users', 'WHERE u=?', (session['u'],))[0], ver=getver()['users'])


@app.get('/api/backup')
@need('Admin')
def backup():
    out = {t: rows(t) for t in COLS}
    out.update({k: setting(k) for k in SETK})
    return jsonify(out)


@app.post('/api/restore')
@need('Admin')
def restore():
    b = request.get_json(silent=True) or {}
    if not all(t in b for t in ('students', 'classes', 'subjects')): raise Bad('That is not a valid backup')
    for t in COLS:
        if t in b: replace(t, b[t], temp=True); bump(t)
    for k in SETK:
        if k in b: put_setting(k, b[k]); bump(k)
    log('Restored backup'); db().commit()
    return jsonify(ok=1)


@app.post('/api/reset')
@need('Admin')
def reset():
    sample = bool((request.get_json(silent=True) or {}).get('sample'))
    for t in COLS:
        if t != 'users': db().execute(f'DELETE FROM {t}'); bump(t)
    for k in SETK: db().execute('DELETE FROM settings WHERE k=?', (k,)); bump(k)
    if sample: seed(False, False)
    log('Reset data (sample)' if sample else 'Cleared all data'); db().commit()
    return jsonify(ok=1)


def seed(with_users, sample):
    d = db()
    if with_users:
        pw = os.environ.get('ADMIN_PASSWORD', 'admin123')
        d.execute("INSERT INTO users(u,role,name,phone,email,photo,subjects,p) VALUES('admin','Admin','Administrator','','','','[]',?)", (GH(pw),))
        d.execute("INSERT INTO users(u,role,name,phone,email,photo,subjects,p) VALUES('teacher','Teacher','Sir Saeed Ahmad','0301-1112223','saeed@superior.edu.pk','','[]',?)", (GH('teacher123'),))
    cls = ['FSc Pre-Medical', 'FSc Pre-Engineering', 'ICS']
    base = {cls[0]: [('PHY', 'Physics', 100), ('CHM', 'Chemistry', 100), ('BIO', 'Biology', 100), ('ENG', 'English', 50)],
            cls[1]: [('PHY', 'Physics', 100), ('CHM', 'Chemistry', 100), ('MTH', 'Mathematics', 100), ('ENG', 'English', 50)],
            cls[2]: [('CS', 'Computer Science', 100), ('MTH', 'Mathematics', 100), ('PHY', 'Physics', 100), ('ENG', 'English', 50)]}
    for c in cls: d.execute('INSERT INTO classes(name) VALUES(?)', (c,))
    subs = []
    for k, c in enumerate(cls):
        for code, n, t in base[c]:
            subs.append((f'{code}-{"MEI"[k]}', n, t, c)); d.execute('INSERT INTO subjects(code,name,total,cls) VALUES(?,?,?,?)', subs[-1])
    names = ['Ali Raza', 'Ayesha Khan', 'Bilal Ahmad', 'Fatima Noor', 'Hamza Iqbal', 'Hira Malik', 'Usman Tariq', 'Sana Yousaf']
    today = datetime.date.today()
    for i, n in enumerate(names):
        roll, c = str(101 + i), cls[i % 3]
        d.execute("INSERT INTO students(roll,name,father,cls,phone,dob,address,photo) VALUES(?,?,?,?,?,?,?,'')",
                  (roll, n, 'Mr. ' + n.split()[1], c, f'0300-12345{10 + i}', f'2008-0{1 + i % 9}-1{i}', 'Mailsi, Punjab'))
        for dd in range(1, 7):
            st = 'Present' if (i * 7 + dd * 3) % 10 < 8 else ('Absent' if (i + dd) % 3 else 'Leave')
            d.execute('INSERT INTO attendance(roll,date,status) VALUES(?,?,?)', (roll, str(today - datetime.timedelta(days=dd)), st))
        for j, s in enumerate([s for s in subs if s[3] == c]):
            d.execute('INSERT INTO marks(roll,code,exam,obt) VALUES(?,?,?,?)', (roll, s[0], 'Mid Term', round(s[2] * (0.35 + ((i * 13 + j * 17) % 60) / 100))))
    for i, c in enumerate(cls):
        code = [s for s in subs if s[3] == c][0][0]
        d.execute('INSERT INTO exams(exam,cls,date,code,time,room,invig) VALUES(?,?,?,?,?,?,?)', ('Annual Exam', c, f'2026-12-2{1 + i}', code, '09:00 AM', 'Hall ' + 'ABC'[i], 'Mr. Saeed'))
    d.execute('INSERT INTO notices(id,title,body,date) VALUES(?,?,?,?)', (time.time() * 1000 // 1, 'Welcome', 'Mid Term results are now available. Check your result card.', str(today)))
    for k in [*COLS, *SETK]: bump(k)
    d.commit()


init()


@app.get('/')
def home():
    return send_from_directory(app.static_folder, 'index.html')


if __name__ == '__main__':
    print('\n  Exam Office is running.  Open http://localhost:5000')
    print('  Other devices on the same Wi-Fi: http://<this-computer-IP>:5000\n')
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))
