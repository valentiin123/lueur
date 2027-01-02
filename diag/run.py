import os,subprocess,re,sys,shutil
src=open('engine/Shaders/Scene.metal').read()
def top(sig,body):
    i=src.index(sig); j=src.index('{',i)+1
    return src[:j]+body+src[j:]
V={'base':src,
 'noshadow':top('static float shadow_at(','return 1.0;'),
 'nomobile':top('static float mobile_box(','return 1.0;'),
 'nowater':top('fragment float4 water_fragment(','discard_fragment();'),
 'nowaterlit':src.replace('float lit = sun_on(in.world, n, u, near, far, moving, noise);','float lit = 1.0;'),
 'nocloud':top('static float cloud_shade(','return 1.0;'),
 'mainshaders':subprocess.check_output(['git','show','origin/main:engine/Shaders/Scene.metal'],text=True)}
def render(exe,name,text,mode):
    open('build/%s.metal'%name,'w').write(text)
    subprocess.check_call(['xcrun','-sdk','macosx','metal','-o','build/%s.metallib'%name,'build/%s.metal'%name])
    d='build/out/'+name; os.makedirs(d,exist_ok=True)
    g=os.getcwd()+'/app/Generated/'
    subprocess.call([exe,'build/%s.metallib'%name,d,g+'village.nvil',g+'nature.nnat'],env=dict(os.environ,NAGE_DIAG=mode))
exe=sys.argv[1]
if sys.argv[2]=='branch':
    for n,t in V.items(): render(exe,n,t,'swim')
else: render(exe,'maincore',V['mainshaders'],'still')
