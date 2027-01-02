import subprocess
m=subprocess.check_output(['git','show','HEAD:engine/Sources/noolume-render/main.swift'],text=True)
a=m.index('if ProcessInfo.processInfo.environment["NAGE_DIAG"] != nil');b=m.index('exit(0)\n}\n',a)+10
blk=m[a:b]; s=blk.index('if ProcessInfo.processInfo.environment["NAGE_DIAG"] == "swim"'); e=blk.index('do {\n    let r = try renderer',blk.index('try play(420'))
blk=blk[:s]+blk[e:]
p='main/engine/Sources/noolume-render/main.swift'
t=open(p).read(); k=t.index('func renderer'); k=t.index('\n}\n',k)+3
j=t.index('\n}\n',t.index('func shot'))+3; k=max(j,k)
open(p,'w').write(t[:k]+blk+t[k:])
