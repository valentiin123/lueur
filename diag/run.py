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
V={'lit':vis,'litnear':vis.replace(E,'float out = 0.0;'),'litfar':vis.replace(E,'float out = 1.0;'),
 'litmain':watervis(main)}
def render(exe,name,text,mode):
    open('build/%s.metal'%name,'w').write(text)
    subprocess.check_call(['xcrun','-sdk','macosx','metal','-o','build/%s.metallib'%name,'build/%s.metal'%name])
    d='build/out/'+name; os.makedirs(d,exist_ok=True)
    g=os.getcwd()+'/app/Generated/'
    subprocess.call([exe,'build/%s.metallib'%name,d,g+'village.nvil',g+'nature.nnat'],env=dict(os.environ,NAGE_DIAG=mode))
exe=sys.argv[1]
if sys.argv[2]=='branch':
    for n,t in V.items(): render(exe,n,t,'swim')
else: render(exe,'maincore',main,'still')
