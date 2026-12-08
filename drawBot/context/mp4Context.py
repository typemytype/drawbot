import io

try:
    from PIL import Image

    hasPIL = True
except ImportError:
    hasPIL = False

try:
    import av

    hasAV = True
except ImportError:
    hasAV = False


from fractions import Fraction

from drawBot.misc import warnings, DrawBotError

from .imageContext import PNGContext


class MP4Context(PNGContext):
    fileExtensions = ["mp4"]

    saveImageOptions = [
        (
            "ffmpegCodec",
            "The codec to be used by ffmpeg. By default it is 'libx264' (for H.264). The 'mpeg4' codec gives better results when importing the movie into After Effects, at the expense of a larger file size.",
        ),
    ]
    saveImageOptions.extend((key, doc) for key, doc in PNGContext.saveImageOptions if key != "multipage")

    _defaultFrameDuration = 1 / 10

    ensureEvenPixelDimensions = True

    def __init__(self):
        if not hasPIL or not hasAV:
            raise DrawBotError("The packages 'PIL' and 'av' are required.")
        super(MP4Context, self).__init__()
        self._frameDurations = []

    def _frameDuration(self, seconds):
        self._frameDurations[-1] = seconds

    def _newPage(self, width, height):
        super(MP4Context, self)._newPage(width, height)
        self._frameDurations.append(self._defaultFrameDuration)
        # https://github.com/typemytype/drawbot/issues/391
        # draw a solid white background by default
        # ffmpeg converts transparency to a black background color
        self.save()
        self.fill(1)
        self.rect(0, 0, width, height)
        self.restore()

    def _writeDataToFile(self, data, path, options):
        # https://github.com/typemytype/drawbot/issues/250
        if self.width % 2 or self.height % 2:
            raise DrawBotError("Exporting to mp4 doesn't support odd pixel dimensions for width and height.")
        frameRate = round(1.0 / self._frameDurations[0], 3)
        frameDurations = set(self._frameDurations)
        if len(frameDurations) > 1:
            warnings.warn("Exporting to mp4 doesn't support varying frame durations, only the first value was used.")
        options["multipage"] = True

        self.video = av.open(path, "w")
        self.stream = self.video.add_stream(
            options.get("ffmpegCodec", "libx264"),
            # https://github.com/PyAV-Org/PyAV/issues/242
            Fraction(frameRate).limit_denominator(65535)
        )
        self.stream.height = self.width
        self.stream.width = self.height
        self.stream.options = {'crf': '20'}
        self.stream.pix_fmt = 'yuv420p'

        try:
            super(MP4Context, self)._writeDataToFile(data, "frame.png", options)
        finally:
            packet = self.stream.encode(None)
            self.video.mux(packet)
            self.video.close()

    def _storeImageData(self, imageData, imagePath):
        file = io.BytesIO(imageData.bytes())
        image = Image.open(file)

        frame = av.VideoFrame.from_image(image)
        packet = self.stream.encode(frame)
        self.video.mux(packet)
