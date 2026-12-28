"""Versi 3D: python tiga_d.py siapkan ID OUT [no]   -> OUT/garis.json + OUT/suara.wav
           python tiga_d.py rakit OUT FRAMES video.mp4  -> tempel kartu teks, ikon, dan suara di atas gambar Blender"""
import sys,os,json,math,subprocess
import engine as e
FPS=24
def siapkan(ep,out,no=0):
    import soundfile as sf
    e.FPS=FPS;os.makedirs(out,exist_ok=True);L,a,T=e.susun(ep,no);sf.write(out+'/suara.wav',a,e.SR)
    json.dump(dict(id=ep['id'],seri=ep['seri'],ikon=ep['ikon'],no=no,latar='kota' if ep['seri']=='Sehari di Jerman' else 'kelas',fps=FPS,durasi=T,frame=int(T*FPS),baris=L),open(out+'/garis.json','w'),ensure_ascii=False,default=float);return T
def ikon3d(n):
    p=os.path.join(e.HERE,'ikon3d',n+'.png')
    if os.path.exists(p): e._f[n]=e.cairo.ImageSurface.create_from_png(p)
def rakit(out,frames,video,langkah=1,teks=True):
    import cv2,numpy as np
    G=json.load(open(out+'/garis.json'));L=G['baris'];w=e.SERI.get(G['seri'],e.SERI['Fakta Jerman']);ak=e.rgb(w[0]);ep=dict(seri=G['seri'],ikon=G['ikon']);e.fon()
    for n in G['ikon']+['microphone','cross-mark','check-mark-button']: ikon3d(n)
    P=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','bgr0','-s',f'{e.W}x{e.H}','-r',str(FPS/langkah),'-i','-','-i',out+'/suara.wav','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:v','libx264','-preset','veryfast','-crf','19','-af','loudnorm=I=-15:TP=-1.5','-ar','44100','-c:a','aac','-b:a','160k','-shortest','-movflags','+faststart',video],stdin=subprocess.PIPE)
    for f in range(0,G['frame'],langkah):
        g=cv2.imread(f'{frames}/{f:04d}.png');g=cv2.resize(g,(e.W,e.H),interpolation=cv2.INTER_LANCZOS4) if g.shape[1]!=e.W else g
        B=cv2.cvtColor(g,cv2.COLOR_BGR2BGRA);B=np.ascontiguousarray(B);S=e.cairo.ImageSurface.create_for_data(memoryview(B).cast('B'),e.cairo.FORMAT_RGB24,e.W,e.H,e.W*4);c=e.cairo.Context(S);t=f/FPS;i=max([n for n,l in enumerate(L) if l['a']<=t] or [0]);l=L[i]
        if teks:
            for q,(nm,x,y) in enumerate(zip(ep['ikon'],(165,160),(1000,1330))):
                m=t-.25-q*(L[1]['a'] if len(L)>1 else 2);e.tempel(c,nm,x+6*math.sin(t*1.7+q),y+14*math.sin(t*2+q*2),(210,170)[q]*e.pegas(m/.5) if m>0 else 0,.1*math.sin(t*1.5+q))
            e.kepala_layar(c,ep,ak);e.kartu(c,l,t,ak)
        S.flush();P.stdin.write(B.tobytes())
    P.stdin.close();assert P.wait()==0
if __name__=='__main__':
    if sys.argv[1]=='siapkan': ep=next(p for p in e.baca_bank() if p['id']==sys.argv[2]);print(siapkan(ep,sys.argv[3],int(sys.argv[4]) if len(sys.argv)>4 else 0))
    else: rakit(*sys.argv[2:5])
