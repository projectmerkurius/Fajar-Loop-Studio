"""Pure batch job preparation and sequential execution, independent of Tkinter."""
from copy import deepcopy
from pathlib import Path
import threading
import tempfile
import time
from renderer import Renderer


def job_from_config(cfg):
    job = deepcopy(cfg)
    if not job.get('name', '').strip():
        raise ValueError('Isi nama output.')
    tracks = job.get('playlist', [])
    folder = Path(job.get('audio', '')).resolve()
    if not tracks or not folder.is_dir():
        raise ValueError('Pilih folder audio dan tunggu playlist selesai dipindai.')
    if any(not Path(t).is_file() for t in tracks):
        raise ValueError('Playlist berisi file yang tidak valid.')
    if not job.get('audio_only') and not Path(job.get('video', '')).is_file():
        raise ValueError('Video master tidak ditemukan.')
    try:
        loops = int(job.get('audio_loops', ''))
    except (ValueError, TypeError):
        raise ValueError('Jumlah loop harus angka 1–1000.') from None
    if not 1 <= loops <= 1000:
        raise ValueError('Jumlah loop harus 1–1000.')
    return job


def output_key(cfg):
    import re
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', cfg['name']).strip(' .')
    return str((Path(cfg['output']).resolve() / (name + ('.'+cfg.get('format','MP3' if cfg['audio_only'] else 'MP4').lower())))).casefold()


def add_job(queue, cfg):
    job = job_from_config(cfg)
    key = output_key(job)
    if any(output_key(other) == key for other in queue):
        raise ValueError('Nama output ini sudah ada di antrean batch.')
    target = Path(key)
    if target.exists() or target.with_name(target.stem + '_Tracklist.txt').exists():
        raise ValueError('Output atau tracklist sudah ada. Gunakan nama berbeda.')
    queue.append(job)
    return job

def rename_job(queue, index, new_name):
    """Rename an existing queued job, rejecting collisions and invalid Windows names."""
    if not 0 <= index < len(queue):
        raise ValueError('Pekerjaan tidak ditemukan.')
    name = new_name.strip()
    if not name or name in ('.', '..'):
        raise ValueError('Nama output tidak boleh kosong.')
    if any(c in name for c in '<>:"/\\\\|?*') or any(ord(c) < 32 for c in name):
        raise ValueError('Nama output mengandung karakter tidak valid.')
    if name.endswith('.'):
        raise ValueError('Nama output tidak boleh diakhiri titik.')
    stem = name.split('.')[0].upper()
    if stem in ('CON', 'PRN', 'AUX', 'NUL') or (len(stem)==4 and stem[:3] in ('COM','LPT') and stem[3] in '123456789'):
        raise ValueError('Nama output khusus Windows tidak boleh digunakan.')
    candidate = dict(queue[index], name=name)
    key = output_key(candidate)
    if any(output_key(other) == key for i, other in enumerate(queue) if i != index):
        raise ValueError('Nama output sudah ada di antrean.')
    target = Path(candidate['output']).resolve() / (name + ('.'+candidate.get('format','MP3' if candidate['audio_only'] else 'MP4').lower()))
    tracklist = target.with_name(name + '_Tracklist.txt')
    if target.exists() or tracklist.exists():
        raise ValueError('File output atau tracklist sudah ada.')
    queue[index]['name'] = name
    return queue[index]


class BatchRunner:
    """Run jobs in order, never concurrently. Continue after individual failures."""
    def __init__(self, log, progress, status, done):
        self.log, self.progress, self.status, self.done = log, progress, status, done
        self.cancelled = threading.Event()
        self.active = None

    def cancel(self):
        self.cancelled.set()
        if self.active:
            self.active.cancel()

    def run(self, jobs):
        total = len(jobs)
        completed = 0
        started = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(prefix='fajar_audio_cache_') as cache:
                for i, cfg in enumerate(jobs, 1):
                    if self.cancelled.is_set(): break
                    self.status(i-1, 'running')
                    self.log('BATCH', f'[{i}/{total}] Mulai: {cfg["name"]}')
                    result = []
                    try:
                        self.active = Renderer(self.log, lambda pct,msg,idx=i: self.progress(idx,total,pct,msg), lambda ok,msg: result.append((ok,msg)))
                        self.active.cache_dir = Path(cache)
                        if self.cancelled.is_set(): self.active.cancel()
                        self.active.execute(cfg)
                    except Exception as exc:
                        self.log('ERROR', str(exc))
                    finally:
                        self.active = None
                    if not result or not result[0][0]:
                        self.status(i-1, 'cancelled' if self.cancelled.is_set() else 'failed')
                        if self.cancelled.is_set(): break
                        continue
                    completed += 1
                    self.status(i-1, 'done')
        finally:
            self.log('OK', f'Waktu batch: {time.monotonic()-started:.0f} detik')
            self.done(completed,total,self.cancelled.is_set())
