"""One-time job: small phone copies (720p, H.264) of the portfolio's public Drive videos."""
import json, os, subprocess as sp, concurrent.futures as cf
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36'
def run(*a,t=1500):
    try: return sp.run(a,capture_output=True,text=True,timeout=t)
    except sp.TimeoutExpired: return sp.CompletedProcess(a,1,'','timeout')
def probe(f):
    r=run('ffprobe','-v','error','-show_streams','-show_format','-of','json',f)
    try: j=json.loads(r.stdout)
    except Exception: return None
    v=[s for s in j.get('streams',[]) if s['codec_type']=='video' and not s.get('disposition',{}).get('attached_pic')]
    if not v: return None
    v=v[0]; rot=0
    for d in v.get('side_data_list',[]): rot=int(float(d.get('rotation',rot)))
    w,h=v['width'],v['height']
    sar=v.get('sample_aspect_ratio','1:1'); a,b=(int(x) for x in sar.split(':')) if ':' in sar else (1,1)
    if a and b and a!=b: w=round(w*a/b)
    if abs(rot)%180==90: w,h=h,w
    n,d=(int(x) for x in v['avg_frame_rate'].split('/')); fps=n/d if d else 30
    return dict(codec=v['codec_name'],w=w,h=h,rot=rot,sar=sar,fps=round(fps,3),pix=v.get('pix_fmt'),transfer=v.get('color_transfer'),audio=any(s['codec_type']=='audio' for s in j['streams']),
        seconds=round(float(j['format'].get('duration') or v.get('duration') or 0),2),bytes=int(j['format']['size']),place='location' in json.dumps(j['format'].get('tags',{})).lower())
def get(id,out):
    tried=[]
    for how in (['curl','-sSL','--retry','3','-A',UA,'-o',out,f'https://drive.usercontent.google.com/download?id={id}&export=download&confirm=t'],['gdown',id,'-O',out],['yt-dlp','-q','-f','bv*[height<=1080]+ba/b[height<=1080]/b','--merge-output-format','mp4','-o',out,f'https://drive.google.com/file/d/{id}/view']):
        if os.path.exists(out): os.remove(out)
        r=run(*how); i=os.path.exists(out) and probe(out)
        if i: return i,how[0],tried
        head=open(out,'rb').read(300).decode('utf-8','replace') if os.path.exists(out) else ''
        tried.append([how[0],r.returncode,r.stderr[-300:],head])
    return None,None,tried
def one(x):
    name,id=x; src=f'/tmp/{name}.src.mp4'; out=f'videos/{name}.mp4'; i,how,tried=get(id,src); r=dict(name=name,id=id,how=how,tried=tried,source=i)
    if not i: return r
    k=min(1,(1280 if i['w']>=i['h'] else 720)/i['w'],(720 if i['w']>=i['h'] else 1280)/i['h']); w,h=(max(2,round(z*k/2)*2) for z in (i['w'],i['h'])); fps=30 if i['fps']>28 else max(10,round(i['fps']))
    rate=int(min(2000,max(700,24*8000/max(i['seconds'],1))))
    vf=(f"zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv," if i['transfer'] in('smpte2084','arib-std-b67') else '')+f'fps={fps},scale={w}:{h}:flags=lanczos,setsar=1,format=yuv420p'
    e=run('ffmpeg','-v','error','-y','-i',src,'-map','0:v:0','-map','0:a:0?','-map_metadata','-1','-map_chapters','-1','-vf',vf,'-c:v','libx264','-preset','slow','-crf','26','-maxrate',f'{rate}k','-bufsize',f'{2*rate}k','-profile:v','high','-level','4.0','-g',str(2*fps),'-c:a','aac','-b:a','112k','-ac','2','-ar','48000','-movflags','+faststart',out,t=3000)
    r.update(copy=probe(out) if os.path.exists(out) else None,error=e.stderr[-400:],maxrate=rate)
    if r['copy']:
        for n,p in enumerate((.12,.37,.62,.87)):
            t=f"{r['copy']['seconds']*p:.2f}"
            run('ffmpeg','-v','error','-y','-ss',t,'-i',src,'-ss',t,'-i',out,'-filter_complex',f'[0:v]{vf},format=rgb24[a];[1:v]format=rgb24[b];[a][b]hstack','-frames:v','1','-q:v','3',f'job/look/{name}_{n}.jpg')
    os.remove(src); print(name,how,i and (i['w'],i['h'],i['seconds'],i['bytes']),r['copy'] and r['copy']['bytes'],flush=True); return r
os.makedirs('videos',exist_ok=True); os.makedirs('job/look',exist_ok=True); L=json.load(open('job/list.json'))
with cf.ThreadPoolExecutor(2) as ex: R=list(ex.map(one,L))
json.dump(R,open('job/info.json','w'),indent=1); print('made',sum(bool(r.get('copy')) for r in R),'of',len(R))
