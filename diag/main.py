import subprocess,re
b=open('engine/Sources/noolume-render/main.swift').read()
a=b.index('if ProcessInfo.processInfo.environment["NAGE_DIAG"] != nil')
s=b.index('    if ProcessInfo.processInfo.environment["BISECT"]',a); e=b.index('    }\n',b.index('arbre-',s)+200)
end=b.index('exit(0)\n}\n',a)+10
blk=b[a:s]+'}\n}\nexit(0)\n}\n'
blk=blk.replace('                input.dive = dive\n','').replace(': swim \\(info.swim)','').replace('                    print(info.debug)\n','')
p='main/engine/Sources/noolume-render/main.swift'
t=open(p).read(); k=t.index('\n}\n',t.index('func shot'))+3
open(p,'w').write(t[:k]+blk+t[k:])
g='main/core/src/game.rs'
n=open(g).read(); o=open('core/src/game.rs').read()
x=o[o.index('let mut view = self.player'):o.index('let aspect',o.index('let mut view = self.player'))]
assert 'let view = self.player.view(&self.world);' in n
open(g,'w').write(n.replace('let view = self.player.view(&self.world);',x.rstrip(),1))
