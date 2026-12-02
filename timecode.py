"""Generate chapter timestamps in the user's manual playlist order."""
from pathlib import Path
from media import hhmmss

def build_tracklist(name, tracks, durations, loops, playlist_duration):
    if len(tracks) != len(durations) or not tracks or loops < 1 or playlist_duration <= 0:
        raise ValueError('Data tracklist tidak valid')
    offsets = []
    elapsed = 0.0
    for duration in durations:
        offsets.append(elapsed)
        elapsed += duration
    # FFmpeg concat output duration is authoritative for repeat boundaries.
    factor = playlist_duration / elapsed
    lines = [f'TRACKLIST - {name}', f'Lagu: {len(tracks)} | Loop: {loops}x',
             'Perkiraan timecode (dibulatkan ke detik; metadata dan codec dapat menimbulkan selisih kecil).', '']
    for loop in range(loops):
        lines.append(f'--- LOOP {loop + 1} ---')
        for path, offset in zip(tracks, offsets):
            lines.append(f'{hhmmss(loop * playlist_duration + offset * factor)} {Path(path).stem}')
        lines.append('')
    return '\n'.join(lines)


def build_sequence_tracklist(name, loop_orders, duration_map, encoded_duration, full_sequence=False, mode='Manual'):
    """Timeline follows the exact ordered file sequence; encoded duration sets loop boundaries."""
    if not loop_orders or not all(loop_orders) or encoded_duration <= 0:
        raise ValueError('Tracklist tidak valid')
    raw_per_loop = sum(duration_map[p] for p in loop_orders[0])
    if raw_per_loop <= 0:
        raise ValueError('Durasi audio tidak valid')
    per_loop_duration = encoded_duration / len(loop_orders) if full_sequence else encoded_duration
    factor = per_loop_duration / raw_per_loop
    lines = [f'TRACKLIST - {name}', f'Mode: {mode} | Lagu: {len(loop_orders[0])} | Loop: {len(loop_orders)}x',
             'Perkiraan timecode; sambungan codec dapat menyebabkan selisih kecil.', '']
    for loop_idx, order in enumerate(loop_orders):
        lines.append(f'--- LOOP {loop_idx+1} ---')
        elapsed = loop_idx * per_loop_duration
        for path in order:
            lines.append(f'{hhmmss(elapsed)} {Path(path).stem}')
            elapsed += duration_map[path] * factor
        lines.append('')
    return '\n'.join(lines)
