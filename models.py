from pydantic import BaseModel
from typing import List, Optional

class VideoFormat(BaseModel):
    id: str
    ext: str
    resolution: Optional[str] = None
    filesize: Optional[int] = None
    has_audio: bool
    has_video: bool
    format_note: Optional[str] = None

class VideoInfo(BaseModel):
    title: str
    thumbnail: Optional[str] = None
    channel: Optional[str] = None
    duration: Optional[int] = None
    duration_formatted: Optional[str] = None
    formats: List[VideoFormat]
    url: str

class DownloadRequest(BaseModel):
    url: str
    format_id: str

class ProgressUpdate(BaseModel):
    status: str
    percentage: Optional[float] = None
    speed: Optional[str] = None
    eta: Optional[str] = None
    downloaded: Optional[str] = None
    total_size: Optional[str] = None
    filename: Optional[str] = None

class ErrorResponse(BaseModel):
    error: str
    detail: Optional[str] = None
