from __future__ import annotations
from pathlib import Path
from .speech import RATE, MAX_SECONDS

MAX_FILE_BYTES = 100 * 1024 * 1024
AUDIO_FORMATS = {'.wav': 'wav', '.mp3': 'mp3', '.m4a': 'mov', '.flac': 'flac', '.ogg': 'ogg', '.opus': 'ogg', '.aac': 'aac'}


def read_audio(path):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError('Use a regular local audio file under 100 MB.')
    demuxer = AUDIO_FORMATS.get(path.suffix.lower())
    if demuxer is None:
        raise ValueError('Unsupported audio file extension.')
    import av
    import numpy as np
    resampler=av.AudioResampler(format='flt',layout='mono',rate=RATE)
    chunks=[]; size=0
    with path.open('rb') as source, av.open(source, mode='r', format=demuxer, options={'protocol_whitelist': 'pipe'}) as container:
        if not container.streams.audio: raise ValueError('No audio stream.')
        for frame in container.decode(audio=0):
            for resampled in resampler.resample(frame):
                data=resampled.to_ndarray().reshape(-1)
                size+=len(data)
                if size>RATE*MAX_SECONDS: raise ValueError(f'Audio exceeds {MAX_SECONDS} seconds.')
                chunks.append(data)
        for resampled in resampler.resample(None):
            data=resampled.to_ndarray().reshape(-1); size+=len(data)
            if size>RATE*MAX_SECONDS: raise ValueError(f'Audio exceeds {MAX_SECONDS} seconds.')
            chunks.append(data)
    return np.concatenate(chunks).astype(np.float32,copy=False) if chunks else np.empty(0,dtype=np.float32)


def resample_array(data,source_rate):
    import av
    import numpy as np
    if source_rate==RATE: return data
    resampler=av.AudioResampler(format='flt',layout='mono',rate=RATE)
    # Process bounded chunks so a long native-rate recording cannot inflate a frame.
    chunks=[]
    for start in range(0,len(data),source_rate):
        frame=av.AudioFrame.from_ndarray(data[start:start+source_rate].reshape(1,-1),format='flt',layout='mono')
        frame.sample_rate=source_rate
        chunks.extend(f.to_ndarray().reshape(-1) for f in resampler.resample(frame))
    chunks.extend(f.to_ndarray().reshape(-1) for f in resampler.resample(None))
    return np.concatenate(chunks).astype(np.float32,copy=False)[:RATE*MAX_SECONDS] if chunks else np.empty(0,dtype=np.float32)
