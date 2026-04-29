"""
iFlytek "Recording File Transcription" and other async HTTP / long audio solutions require separate product activation and API keys.

Current version does not include built-in HTTP file transcription client; long audio defaults to VAD + multi-segment streaming transcription (see vad_segment + xfyun_iat).

If integrating later, can implement upload + order_id polling here, and call via factory when configured with `stt_long_audio_strategy=file`.
"""

from __future__ import annotations


class XfyunFileTranscribeNotConfiguredError(RuntimeError):
    pass


async def transcribe_long_audio_via_file_api(*_args, **_kwargs) -> None:
    raise XfyunFileTranscribeNotConfiguredError(
        "XFYUN file-based transcription is not implemented. "
        "Use STT VAD segmentation (default) or implement this module per 讯飞开放平台「录音文件转写」文档."
    )
