"""DubVision AI -- English<->Urdu video dubbing production/QC layer.

Takes a source SRT plus human/LLM-provided translated lines and makes them
dub-ready: isochrony fit scoring, compression suggestions, glossary
enforcement, SSML for TTS, lip-sync job manifests, an ffmpeg assembly
manifest, and a QC report. It does not translate with a model and does not
clone voices.
"""

__version__ = "1.0.0"
__author__ = "Ahmad Faraz Khan"

__all__ = ["__version__", "__author__"]
