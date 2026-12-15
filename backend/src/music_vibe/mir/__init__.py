"""Local Python MIR runners and signal-processing stages."""

from music_vibe.mir.arrangement import (
    extract_arrangement_from_stems,
    extract_arrangement_from_tracks,
    merge_hybrid_arrangement,
)
from music_vibe.mir.base import LocalFoundationMIRRunner, MIRRunner, ProgressCallback
from music_vibe.mir.local_runner import LocalPythonMIRRunner
from music_vibe.mir.stems import is_demucs_available
from music_vibe.mir.symbolic import SYMBOLIC_EXTENSIONS, extract_symbolic_ir, is_symbolic_file
from music_vibe.mir.transcription import is_basic_pitch_available, is_muscriptor_available

__all__ = [
    "SYMBOLIC_EXTENSIONS",
    "LocalFoundationMIRRunner",
    "LocalPythonMIRRunner",
    "MIRRunner",
    "ProgressCallback",
    "extract_arrangement_from_stems",
    "extract_arrangement_from_tracks",
    "extract_symbolic_ir",
    "is_basic_pitch_available",
    "is_demucs_available",
    "is_muscriptor_available",
    "is_symbolic_file",
    "merge_hybrid_arrangement",
]
