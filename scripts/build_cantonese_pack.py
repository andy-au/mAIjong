"""Build the fixed call pack on macOS with the Sinji Cantonese system voice.

Requires say and ffmpeg. Runtime playback does not use either tool or system TTS.
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import array
import json
import subprocess
import tempfile
import wave

ROOT = Path(__file__).resolve().parents[1]
RATE = 24000
NUMBERS = '一二三四五六七八九'
PHRASES = {str(i): NUMBERS[i % 9] + ['萬', '索', '同'][i // 9] for i in range(27)}
PHRASES.update({str(i + 27): text for i, text in enumerate(['東風', '南風', '西風', '北風', '紅中', '發財', '白板'])})
PHRASES.update(PON='碰', CHI='鞝', KONG='槓', HU='食滸', TSUMO='自摸', FLOWER='補花', TING='聽牌')


def build():
    with tempfile.TemporaryDirectory(prefix='quelong-voice-') as tmp:
        folder = Path(tmp)

        def render(item):
            key, text = item
            source, wav = folder / f'{key}.aiff', folder / f'{key}.wav'
            subprocess.run(['say', '-v', 'Sinji', '-r', '220', '-o', str(source), text], check=True)
            subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(source),
                            '-af', 'silenceremove=start_periods=1:start_duration=0.015:start_threshold=-46dB:stop_periods=1:stop_duration=0.1:stop_threshold=-46dB',
                            '-ar', str(RATE), '-ac', '1', '-c:a', 'pcm_s16le', str(wav)], check=True)
            with wave.open(str(wav)) as reader:
                samples = array.array('h', reader.readframes(reader.getnframes()))
            peak = max(abs(s) for s in samples)
            if not peak or len(samples) < RATE * .1:
                raise ValueError(f'Empty recording {key}')
            gain, fade = 27000 / peak, int(RATE * .004)
            samples = array.array('h', (int(s * gain * min(1, i / fade, (len(samples)-1-i)/fade)) for i,s in enumerate(samples)))
            return key, array.array('h', [0] * int(RATE * .025)) + samples + array.array('h', [0] * int(RATE * .055))

        parts = list(ThreadPoolExecutor(max_workers=4).map(render, PHRASES.items()))
        combined, offsets = array.array('h'), {}
        for key, samples in parts:
            offsets[key] = [round(len(combined)/RATE, 6), round(len(samples)/RATE, 6)]
            combined.extend(samples)
            combined.extend([0] * int(RATE * .08))
        wav = folder / 'pack.wav'
        with wave.open(str(wav), 'wb') as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(RATE)
            writer.writeframes(combined.tobytes())
        target = ROOT / 'frontend/public/cantonese-fixed-v1.mp3'
        subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(wav),
                        '-c:a', 'libmp3lame', '-b:a', '64k', str(target)], check=True)
        manifest = {'src': '/cantonese-fixed-v1.mp3', 'voice': 'Sinji', 'phrases': PHRASES, 'clips': offsets}
        (ROOT / 'frontend/lib/cantonese-pack.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
        print(f'{len(parts)} clips, {len(combined)/RATE:.2f}s, {target.stat().st_size} bytes')


if __name__ == '__main__':
    build()
