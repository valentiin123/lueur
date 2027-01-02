import os,subprocess,re,sys,shutil
src=open('engine/Shaders/Scene.metal').read()
def top(sig,body):
    i=src.index(sig); j=src.index('{',i)+1
    return src[:j]+body+src[j:]
L='float lit = sun_on(in.world, n, u, near, far, moving, noise);'
E='float out = p.z < 1.0 ? smoothstep(0.72, 0.96, edge) : 1.0;'
assert L in src and E in src
RET=' return float4(lit, lit, lit, 1.0);'
def watervis(s):
    i=s.index('fragment float4 water_fragment('); return s[:i]+s[i:].replace(L,L+RET,1)
vis=watervis(src)
main=subprocess.check_output(['git','show','origin/main:engine/Shaders/Scene.metal'],text=True)
V={'lit':vis}
def render(exe,name,text,extra):
    open('build/%s.metal'%name,'w').write(text)
    subprocess.check_call(['xcrun','-sdk','macosx','metal','-o','build/%s.metallib'%name,'build/%s.metal'%name])
    o='build/out/'+name; os.makedirs(o,exist_ok=True)
    g=os.getcwd()+'/app/Generated/'
    p=subprocess.run([exe,'build/%s.metallib'%name,o,g+'village.nvil',g+'nature.nnat'],env=dict(os.environ,NAGE_DIAG='swim',**extra),capture_output=True,text=True)
    views=[l for l in p.stderr.splitlines() if l.startswith('VIEW ')]
    print(name,p.returncode,'\n'.join(l for l in p.stdout.splitlines() if l.startswith(('BIS','eye','nage'))))
    print('\n'.join(l for l in p.stderr.splitlines() if not l.startswith('VIEW '))[-600:])
    return views
exe=sys.argv[1]
if sys.argv[2]=='branch':
    v=render(exe,'lit',vis,{'BISECT':'1','NOOLUME_VIEWLOG':'1'})
    # last line logged by the swimming camera, before the stills of the trees
    r2=render(exe,'normal',src,{'NOOLUME_VIEWLOG':'1'})
    open('build/out/view.txt','w').write(r2[-1][5:] if r2 else '')
    s=src.replace('slope += ripple_slope(p, fx);','',1); assert s!=src
    render(exe,'sansrides',s,{})
else:
    eye=open('../build/out/view.txt').read()
    render(exe,'main-lit',watervis(src),{'NOOLUME_EYE':eye})
    render(exe,'main-normal',src,{'NOOLUME_EYE':eye})
