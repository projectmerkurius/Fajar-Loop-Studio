"""FFmpeg-only discovery and metadata helpers (no ffprobe)."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

AUDIO_EXT = {'.mp3', '.wav', '.ogg', '.m4a', '.flac', '.aac'}
VIDEO_EXT = {'.mp4', '.mov', '.mkv', '.avi', '.webm'}

def locate_tool(name='ffmpeg'):
    filename = name + ('.exe' if os.name == 'nt' else '')
    roots = [Path(sys.executable).resolve().parent, Path(__file__).resolve().parent,
             Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))]
    for root in roots:
        for p in (root/filename, root/'ffmpeg'/'bin'/filename, root/'bin'/filename):
            if p.is_file():
                return str(p)
    return shutil.which(name)

def probe(ffmpeg, path):
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    try:
        result = subprocess.run([ffmpeg, '-hide_banner', '-i', str(path)],
                                capture_output=True, text=True, encoding='utf-8',
                                errors='replace', timeout=45, creationflags=flags)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f'Timeout membaca metadata: {path}') from exc
    output = result.stderr + '\n' + result.stdout
    match = re.search(r'Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)', output)
    if not match:
        raise RuntimeError(f'Durasi tidak terbaca: {path}\n{output[-450:]}')
    duration = int(match[1])*3600 + int(match[2])*60 + float(match[3])
    video = re.search(r'Stream #\d+[:.]\d+[^\n]*Video:\s*([\w]+)', output)
    audio = re.search(r'Stream #\d+[:.]\d+[^\n]*Audio:', output)
    audio_line = re.search(r'Stream #\d+[:.]\d+[^\n]*Audio:\s*([^\n]+)', output)
    detail = audio_line.group(1) if audio_line else ''
    codec = re.match(r'([\w]+)', detail)
    sample = re.search(r'(\d+)\s*Hz', detail)
    channels = ('stereo' if 'stereo' in detail else 'mono' if 'mono' in detail else None)
    return {'duration':duration, 'video_codec':video[1] if video else None,
            'has_audio':bool(audio), 'audio_codec':codec.group(1) if codec else None,
            'sample_rate':int(sample.group(1)) if sample else None, 'channels':channels}

def hhmmss(seconds):
    s = int(max(0, seconds))
    return f'{s//3600:02}:{(s//60)%60:02}:{s%60:02}'
