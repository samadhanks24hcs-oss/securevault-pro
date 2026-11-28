"""Frontend mutation check: breaks one UI security property at a time in a throw-away copy and confirms the tests fail.
Usage (from frontend/):  python3 tools/mutation_check.py   (needs node_modules installed)"""
import shutil, subprocess, sys, tempfile, os
SRC=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M=[
 ("Role guard removed (admin pages open to all)","src/routes/guards.tsx","if (role && user.role !== role) return <AccessDenied />",""),
 ("CSRF token never sent","src/services/api.ts","if (method !== 'GET' && csrfToken)","if (false)"),
 ("CSRF token sent on GET too","src/services/api.ts","if (method !== 'GET' && csrfToken)","if (csrfToken)"),
 ("CSRF token also saved to localStorage","src/services/api.ts","export const setCsrfToken = (t: string | null) => { csrfToken = t }","export const setCsrfToken = (t: string | null) => { csrfToken = t; localStorage.setItem('csrf', String(t)) }"),
 ("Open redirect allowed after login","src/pages/Login.tsx","/^\\/(?![/\\\\])/.test(p)","/^\\//.test(p)"),
 ("Reset token left in the URL","src/pages/ResetPassword.tsx","useEffect(() => { if (params.has('token')) navigate('/reset-password', { replace: true }) }, [params, navigate])","useEffect(() => {}, [])"),
 ("Expired sessions treated as plain logout","src/context/AuthContext.tsx","setStatus(e.code === 'SESSION_EXPIRED' ? 'expired' : 'anonymous')","setStatus('anonymous')"),
 ("Register sends a role","src/pages/Register.tsx","await api.auth.register({ ...f,","await api.auth.register({ role: 'ADMIN', ...f,"),
 ("Password minimum lowered client-side","src/utils/validation.ts","export const PASSWORD_MIN = 12","export const PASSWORD_MIN = 6"),
 ("Audit metadata rendered as HTML","src/pages/admin/AdminSecurity.tsx","<pre className=\"mt-1 overflow-x-auto rounded-md border border-line bg-bg p-3 font-mono text-xs\">{e.metadata && Object.keys(e.metadata).length ? JSON.stringify(e.metadata, null, 2) : 'No additional details'}</pre>","<pre className=\"mt-1 overflow-x-auto rounded-md border border-line bg-bg p-3 font-mono text-xs\" dangerouslySetInnerHTML={{ __html: JSON.stringify(e.metadata) }} />"),
 ("Confirmation dialog skipped for revoking sessions","src/pages/admin/AdminUsers.tsx","<ConfirmDialog open={!!action}","<ConfirmDialog open={false}"),
]
caught=0
for name,rel,old,new in M:
    with tempfile.TemporaryDirectory() as t:
        d=os.path.join(t,"fe"); shutil.copytree(SRC,d,ignore=shutil.ignore_patterns("node_modules","dist","coverage"))
        os.symlink(SRC+"/node_modules",d+"/node_modules")
        os.makedirs(os.path.join(t,"docs"),exist_ok=True); shutil.copy(SRC+"/../docs/openapi.json",t+"/docs/openapi.json")
        p=os.path.join(d,rel); s=open(p).read()
        if old not in s: print("BAD MUTATION  ",name); continue
        open(p,"w").write(s.replace(old,new,1))
        r=subprocess.run(["npx","vitest","run","--bail","1"],cwd=d,capture_output=True,text=True)
        out=r.stdout+r.stderr
        status="caught" if r.returncode!=0 else "SURVIVED"
        caught+= r.returncode!=0
        first=next((l.strip() for l in out.splitlines() if "FAIL" in l),"")[:110]
        print(f"{status:9} {name:48} {first}")
print(f"\n{caught}/{len(M)} frontend mutations caught")
