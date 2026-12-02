"""Preserve-original MP3 concat when compatible; opt-in AAC fallback."""
import os
import hashlib
import shutil
import json
import random
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from media import AUDIO_EXT, VIDEO_EXT, locate_tool, probe, hhmmss
from timecode import build_tracklist, build_sequence_tracklist

class Renderer:
    def __init__(self, log, progress, finished):
        self.log, self.progress, self.finished = log, progress, finished
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.process = None
        self.cache_dir = None

    def cancel(self):
        self.stop.set()
        with self.lock:
            proc = self.process
        if proc and proc.poll() is None:
            try:
                if os.name == 'nt':
                    subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)],
                                   capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=10)
                else:
                    proc.terminate()
            except (OSError, subprocess.TimeoutExpired):
                pass

    def run_ffmpeg(self, ffmpeg, args, label, expected=None, base=0, span=0):
        if self.stop.is_set():
            raise InterruptedError('Rendering dibatalkan')
        self.log('INFO', label)
        cmd = [ffmpeg, '-hide_banner', '-nostdin', '-y', '-loglevel', 'error',
               '-progress', 'pipe:1', '-stats_period', '2'] + args
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        if os.name == 'nt':
            flags |= getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0x00004000)
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding='utf-8', errors='replace', creationflags=flags)
        with self.lock:
            self.process = proc
        errors = []
        def read_errors():
            for line in proc.stderr:
                errors.append(line)
                if len(errors) > 60:
                    del errors[:10]
        drain = threading.Thread(target=read_errors, daemon=True)
        drain.start()
        last = 0
        try:
            for line in proc.stdout:
                if self.stop.is_set():
                    self.cancel()
                    break
                if expected and line.startswith('out_time='):
                    try:
                        parts = line.partition('=')[2].strip().split(':')
                        seconds = int(parts[0])*3600 + int(parts[1])*60 + float(parts[2])
                        now = time.monotonic()
                        if now-last >= 2.0:
                            self.progress(base+span*min(1, seconds/expected),
                                          f'{label} {hhmmss(seconds)} / {hhmmss(expected)}')
                            last = now
                    except (ValueError, IndexError):
                        pass
            code = proc.wait()
            drain.join(timeout=2)
        finally:
            with self.lock:
                self.process = None
        if self.stop.is_set():
            raise InterruptedError('Rendering dibatalkan')
        if code:
            raise RuntimeError(f'FFmpeg gagal ({code}): '+''.join(errors)[-1500:])

    def execute(self, cfg):
        try:
            self._execute(cfg)
        except Exception as exc:
            self.log('CANCEL' if isinstance(exc, InterruptedError) else 'ERROR', str(exc))
            self.finished(False, str(exc))

    def _execute(self, cfg):
        ffmpeg = locate_tool()
        if not ffmpeg:
            raise RuntimeError('ffmpeg.exe tidak ditemukan. Letakkan di folder yang sama dengan FajarLoopStudio.exe.')
        folder = Path(cfg['audio']).resolve()
        if not folder.is_dir():
            raise ValueError('Folder audio tidak valid')
        tracks = [Path(x).resolve() for x in cfg['playlist']]
        if not tracks or len(set(tracks)) != len(tracks):
            raise ValueError('Playlist kosong atau berisi duplikat')
        if any(not p.is_file() or p.suffix.lower() not in AUDIO_EXT for p in tracks):
            raise ValueError('Playlist tidak valid; scan ulang folder audio')
        loops = int(cfg['audio_loops'])
        if not 1 <= loops <= 1000:
            raise ValueError('Loop audio harus 1 sampai 1000')
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', cfg['name']).strip(' .')
        if not name:
            raise ValueError('Isi nama output')
        outdir = Path(cfg['output']).resolve()
        outdir.mkdir(parents=True, exist_ok=True)
        fmt = cfg.get('format', 'MP3' if cfg['audio_only'] else 'MP4').lower()
        audio_only = fmt in ('mp3','wav')
        fade_in, fade_out, cross = [float(cfg.get(k,0)) for k in ('fade_in','fade_out','crossfade')]
        requested = sum(float(cfg.get(k,0))*m for k,m in [('hours',3600),('minutes',60),('seconds',1)])
        if not all(0 <= x <= 3600 for x in (fade_in,fade_out,cross)) or not 0 <= requested <= 86400*7:
            raise ValueError('Durasi atau fade tidak valid')
        final = outdir / (name + ('.'+fmt))
        txt = outdir / (name + '_Tracklist.txt')
        if final.exists() or txt.exists():
            raise ValueError('File output atau TXT sudah ada. Gunakan nama baru agar tidak menimpa file.')
        if final in tracks:
            raise ValueError('Output tidak boleh menimpa audio sumber')
        video = None
        if not audio_only:
            video = Path(cfg['video']).resolve()
            if not video.is_file() or video.suffix.lower() not in VIDEO_EXT:
                raise ValueError('Video master tidak valid')
            if video == final:
                raise ValueError('Output tidak boleh menimpa video sumber')
            video_meta = probe(ffmpeg, video)
            if not video_meta['video_codec']:
                raise ValueError('Tidak ada video stream')
            if cfg['mode'] == 'Smart Copy' and video_meta['video_codec'] not in ('h264','hevc','mpeg4','av1'):
                raise ValueError('Codec video tidak cocok dengan Smart Copy; gunakan CPU Encode')
            self.log('INFO', f'Video {video_meta["video_codec"]}; Smart Copy={cfg["mode"] == "Smart Copy"}')
        shuffle_mode = cfg.get('shuffle_mode', 'Manual')
        if shuffle_mode not in ('Manual', 'Random sekali', 'Random setiap loop'):
            raise ValueError('Mode urutan tidak valid')
        rng = random.Random(int(cfg.get('shuffle_seed', 0)))
        loop_orders = []
        previous = None
        for _ in range(loops):
            if shuffle_mode == 'Manual':
                order = list(tracks)
            elif shuffle_mode == 'Random sekali' and previous is not None:
                order = list(previous)
            else:
                order = list(tracks)
                rng.shuffle(order)
                if shuffle_mode == 'Random setiap loop' and len(order) > 1 and previous and order == previous:
                    order = order[1:] + order[:1]
            loop_orders.append(order)
            previous = order
        self.log('INFO', f'{len(tracks)} lagu, loop {loops}x, mode {shuffle_mode}')
        durations, infos = [], []
        for path in tracks:
            info = probe(ffmpeg, path)
            if not info['has_audio'] or info['duration'] <= 0:
                raise ValueError(f'Audio tidak valid: {path.name}')
            durations.append(info['duration'])
            infos.append(info)
        duration_map = dict(zip(tracks,durations))
        if cross and cross >= min(durations):
            raise ValueError('X-Fade harus lebih pendek dari setiap lagu')
        if requested:
            import math
            loops = max(1, math.ceil((requested+cross)/(sum(durations)-cross*len(tracks))))
            if loops > 1000: raise ValueError('Target membutuhkan lebih dari 1000 loop')
            while len(loop_orders)<loops:
                order=list(loop_orders[0])
                if shuffle_mode=='Random setiap loop': rng.shuffle(order)
                loop_orders.append(order)
            loop_orders=loop_orders[:loops]
        expanded=[p for order in loop_orders for p in order]
        compatible=all(i['audio_codec']=='mp3' and i['sample_rate']==infos[0]['sample_rate'] and i['channels']==infos[0]['channels'] for i in infos)
        direct=compatible and not (fade_in or fade_out or cross) and fmt!='wav'
        if not direct and not (cfg.get('allow_aac') or fade_in or fade_out or cross or fmt=='wav'):
            raise ValueError('Audio perlu encoding; aktifkan izin encoding audio.')
        free = shutil.disk_usage(outdir).free
        if free < 100*1024**2:
            raise RuntimeError('Ruang penyimpanan kurang dari 100 MB.')
        if free < 1024**3: self.log('WARNING', 'Ruang penyimpanan kurang dari 1 GB.')
        cache_file = None
        if self.cache_dir and compatible and not cross:
            key = hashlib.sha256(json.dumps([(str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in expanded]).encode()).hexdigest()
            cache_file = self.cache_dir / (key+'.mp3')
        with tempfile.TemporaryDirectory(prefix='.looprender_',dir=outdir) as temp:
            temp=Path(temp); partial=temp/('output.'+fmt)
            if cache_file and cache_file.exists():
                playlist = cache_file
                self.log('OK', 'Audio cache digunakan')
            elif cross:
                if len(expanded)>150: raise ValueError('X-Fade maksimal 150 segmen per pekerjaan')
                args=[]; filters=[]
                for i,path in enumerate(expanded):
                    args+=['-i',str(path)]
                    filters.append(f'[{i}:a:0]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS[a{i}]')
                last='a0'
                for i in range(1,len(expanded)):
                    filters.append(f'[{last}][a{i}]acrossfade=d={cross}[x{i}]');last=f'x{i}'
                playlist=temp/'playlist.flac'
                script=temp/'filters.txt';script.write_text(';'.join(filters))
                self.run_ffmpeg(ffmpeg,args+['-filter_complex_script',str(script),'-map',f'[{last}]','-c:a','flac',str(playlist)],'X-Fade',sum(duration_map[p] for p in expanded),0,35)
            else:
                concat=temp/'concat.txt'
                def quote(p): return str(p).replace(chr(92),'/').replace("'", "'"+chr(92)+"''")
                if compatible:
                    concat.write_text(''.join("file '"+quote(p)+"'\n" for p in expanded),encoding='utf-8')
                    playlist=temp/'playlist.mp3'
                    self.run_ffmpeg(ffmpeg,['-f','concat','-safe','0','-i',str(concat),'-map','0:a:0','-c:a','copy',str(playlist)],'Gabung audio',sum(duration_map[p] for p in expanded),0,35)
                else:
                    converted={}
                    for i,path in enumerate(tracks):
                        dest=temp/f'a{i}.flac'; self.run_ffmpeg(ffmpeg,['-i',str(path),'-vn','-ar','44100','-ac','2','-c:a','flac',str(dest)],'Siapkan audio');converted[path]=dest
                    concat.write_text(''.join("file '"+quote(converted[p])+"'\n" for p in expanded),encoding='utf-8')
                    playlist=temp/'playlist.flac'
                    self.run_ffmpeg(ffmpeg,['-f','concat','-safe','0','-i',str(concat),'-c:a','copy',str(playlist)],'Gabung audio',sum(duration_map[p] for p in expanded),0,35)
            if cache_file and not cache_file.exists() and shutil.disk_usage(self.cache_dir).free > playlist.stat().st_size + 1024**3:
                try:
                    # Keep only the latest playlist to bound temporary disk use.
                    for old in self.cache_dir.glob('*.mp3'): old.unlink()
                    shutil.copyfile(playlist, cache_file)
                except OSError:
                    cache_file.unlink(missing_ok=True)
            actual=probe(ffmpeg,playlist)['duration']; target=requested or actual
            args=[]
            if not audio_only: args+=['-stream_loop','-1','-i',str(video)]
            args+=['-stream_loop','-1','-i',str(playlist)]
            if audio_only: args+=['-map','0:a:0','-vn']
            else:
                args+=['-map','0:v:0','-map','1:a:0']
                if cfg['mode']=='Smart Copy':
                    if cfg['resolution']!='Original': raise ValueError('Smart Copy memerlukan resolusi Original')
                    args+=['-c:v','copy']
                else:
                    if cfg['resolution']!='Original': args+=['-vf',f"scale=-2:{ {'720p':720,'1080p':1080,'1440p':1440,'4K':2160}[cfg['resolution']] }"]
                    if cfg['mode']=='Intel Quick Sync': args+=['-c:v','h264_qsv','-global_quality','23']
                    else: args+=['-c:v','libx264','-preset',cfg['preset'],'-crf','22','-pix_fmt','yuv420p','-threads','2']
            af=[]
            if fade_in: af.append(f'afade=t=in:d={min(fade_in,target)}')
            if fade_out: af.append(f'afade=t=out:st={max(0,target-fade_out)}:d={min(fade_out,target)}')
            if af: args+=['-af',','.join(af)]
            if fmt=='wav': args+=['-c:a','pcm_s16le']
            elif direct: args+=['-c:a','copy']
            elif fmt=='mp3': args+=['-c:a','libmp3lame','-b:a','320k']
            else: args+=['-c:a','aac','-b:a','256k']
            args+=['-t',str(target)]
            if not audio_only: args+=['-movflags','+faststart']
            self.run_ffmpeg(ffmpeg,args+[str(partial)],'Render akhir',target,35,64)
            if not partial.is_file() or partial.stat().st_size == 0:
                raise RuntimeError('Output akhir kosong')
            if final.exists() or txt.exists():
                raise FileExistsError('Output sudah ada saat rendering; tidak ditimpa')
            lines=[f'TRACKLIST - {name}','Timecode perkiraan; X-Fade dihitung sebagai overlap.','']
            elapsed=0
            for path in expanded:
                if elapsed>=target: break
                lines.append(f'{hhmmss(elapsed)} {path.stem}')
                elapsed+=duration_map[path]-cross
            chapters='\n'.join(lines)
            temp_txt = temp/'tracklist.txt'
            temp_txt.write_text(chapters,encoding='utf-8-sig')
            partial.replace(final)
            try:
                temp_txt.replace(txt)
            except OSError:
                final.unlink(missing_ok=True)
                raise
        self.progress(100,'Selesai')
        self.log('OK',f'Video/audio: {final}')
        self.log('OK',f'Timecode: {txt}')
        self.finished(True,str(final))
