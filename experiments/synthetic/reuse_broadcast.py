"""Put a new field picture into an existing broadcast without touching the rest of it (finish.py --reuse-broadcast).

The base broadcast is decoded as YUV. A black and a white field through broadcast.compose show which samples depend on
the field, and only those are replaced, so the bar and the alliance cameras keep the base video's values. The result
is encoded again, which costs those windows a little (42.5 to 46.6 dB over twelve matches).
"""
import av
import broadcast as bc
import cv2 as cv
import numpy as np
from av.video.reformatter import Colorspace, VideoReformatter


def planes(data):
    return data[:1080], data[1080:1350].reshape(540, 960), data[1350:].reshape(540, 960)


class Field:
    def __init__(self, job, ontario):
        self.job = job
        self.height = bc.LAYOUTS[job['layout']]['field']['rows'][1] if job.get('layout') else 540
        self.zero = np.zeros((self.height, 1920, 3), np.uint8)
        self.white = np.full_like(self.zero, 255)
        self.space = Colorspace.ITU709 if ontario else Colorspace.ITU601
        self.convert = VideoReformatter()
        self.last = None

    def masks(self, source):
        """Samples that change with the field, for this state of the score bar."""
        state = bc.state(self.job, source)
        if state != self.last:
            if len(bc._CACHE) > 2:
                bc._CACHE.clear()
            low = bc.compose(self.zero, {}, self.job, source)
            high = bc.compose(self.white, {}, self.job, source)
            active = cv.compare(cv.cvtColor(cv.absdiff(high, low), cv.COLOR_BGR2GRAY), 0, cv.CMP_GT)
            if cv.countNonZero(active[self.height:]):
                raise ValueError('The field reaches below its own rows')
            self.luma = active
            self.chroma = cv.compare(cv.resize(active, (960, 540), interpolation=cv.INTER_AREA), 0, cv.CMP_GT)
            self.last = state
        return self.luma, self.chroma

    def apply(self, field, source, base):
        if field.shape != self.zero.shape:
            raise ValueError(f'Expected a field of {self.zero.shape}, got {field.shape}')
        luma, chroma = self.masks(source)
        frame = av.VideoFrame.from_ndarray(bc.compose(field, {}, self.job, source), format='bgr24')
        new = self.convert.reformat(frame, format='yuv420p', dst_colorspace=self.space).to_ndarray()
        for src, mask, dst in zip(planes(new), (luma, chroma, chroma), planes(base)):
            cv.copyTo(src, mask, dst)
        return base


def timeline(path, indices):
    """The base video's frames at these indices, in order. Seeks only over long gaps."""
    with av.open(str(path)) as stream:
        video = stream.streams.video[0]
        video.thread_count = 2
        if video.average_rate != 30 or video.format.name != 'yuv420p':
            raise ValueError('Expected a 30 fps yuv420p broadcast')
        decoder, prev = None, -1000
        for i in indices:
            if decoder is None or i - prev > 250:
                if i:
                    stream.seek(int(i / 30 / video.time_base), stream=video)
                decoder = stream.decode(video)
            for f in decoder:
                pos = float(f.pts * f.time_base * 30)
                if pos >= i - .01:
                    break
            else:
                raise ValueError(f'Missing broadcast frame {i}')
            if abs(pos - i) >= .01:
                raise ValueError(f'Wanted broadcast frame {i}, got {pos}')
            prev = i
            yield f


class Reuse:
    def __init__(self, path, indices, job, ontario):
        self.indices = iter(indices)
        self.frames = timeline(path, indices)
        self.layer = Field(job, ontario)

    def frame(self, i, img, source):
        if next(self.indices) != i:
            raise ValueError(f'Frame {i} is out of order')
        return self.layer.apply(img, source, next(self.frames).to_ndarray().copy())

    def close(self):
        if next(self.frames, None) is not None:
            raise ValueError('Base broadcast frames left over')
