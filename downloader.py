import yt_dlp
import asyncio
import os
import logging
from typing import Callable, Any

logger = logging.getLogger(__name__)

DOWNLOADS_DIR = os.path.join(os.path.dirname(__file__), 'downloads')
os.makedirs(DOWNLOADS_DIR, exist_ok=True)

def _format_size(bytes_val: int) -> str:
    if not bytes_val:
        return "0 MB"
    mb = bytes_val / (1024 * 1024)
    return f"{mb:.2f} MB"

def _format_time(seconds: int) -> str:
    if seconds is None:
        return "00:00"
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"

def _format_speed(speed_bytes: float) -> str:
    if not speed_bytes:
        return "0.00 MB/s"
    mb_s = speed_bytes / (1024 * 1024)
    return f"{mb_s:.2f} MB/s"

async def fetch_metadata(url: str) -> dict:
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'extract_flat': False,
        'skip_download': True,
    }
    
    def extract_info():
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            return ydl.extract_info(url, download=False)
            
    try:
        loop = asyncio.get_running_loop()
        info = await loop.run_in_executor(None, extract_info)
        if not info:
            raise ValueError("Failed to fetch metadata")
            
        formats = []
        for f in info.get('formats', []):
            has_audio = f.get('acodec') != 'none' and f.get('acodec') is not None
            has_video = f.get('vcodec') != 'none' and f.get('vcodec') is not None
            
            if has_audio or has_video:
                formats.append({
                    'id': f.get('format_id', ''),
                    'ext': f.get('ext', ''),
                    'resolution': f.get('format_note') or f.get('resolution') or ('audio only' if not has_video else 'unknown'),
                    'filesize': f.get('filesize') or f.get('filesize_approx'),
                    'has_audio': has_audio,
                    'has_video': has_video,
                    'format_note': f.get('format_note', '')
                })
                
        duration = info.get('duration', 0)
        return {
            'title': info.get('title', 'Unknown Title'),
            'thumbnail': info.get('thumbnail'),
            'channel': info.get('uploader'),
            'duration': duration,
            'duration_formatted': _format_time(duration),
            'formats': formats,
            'url': info.get('webpage_url', url)
        }
    except Exception as e:
        logger.error(f"Error fetching metadata for {url}: {e}")
        raise ValueError(f"Failed to fetch video info: {str(e)}")

async def download_video(url: str, format_id: str, client_id: str, progress_callback: Callable[[str, dict], Any]) -> str:
    loop = asyncio.get_running_loop()
    
    def progress_hook(d: dict):
        status = d.get('status', 'downloading')
        
        if status == 'downloading':
            total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
            downloaded = d.get('downloaded_bytes', 0)
            speed = d.get('speed', 0)
            eta = d.get('eta', 0)
            
            percentage = (downloaded / total * 100) if total > 0 else 0
            
            progress_dict = {
                'status': 'downloading',
                'percentage': round(percentage, 2),
                'speed': _format_speed(speed),
                'eta': _format_time(eta) if eta is not None else "00:00",
                'downloaded': _format_size(downloaded),
                'total_size': _format_size(total),
                'filename': os.path.basename(d.get('filename', ''))
            }
        elif status == 'finished':
            progress_dict = {
                'status': 'merging',
                'percentage': 100.0,
                'filename': os.path.basename(d.get('filename', ''))
            }
        elif status == 'error':
            progress_dict = {
                'status': 'error',
                'error': d.get('error', 'Unknown error during download')
            }
        else:
            return
            
        asyncio.run_coroutine_threadsafe(progress_callback(client_id, progress_dict), loop)

    ydl_opts = {
        'format': format_id,
        'outtmpl': os.path.join(DOWNLOADS_DIR, '%(title)s_%(id)s.%(ext)s'),
        'progress_hooks': [progress_hook],
        'quiet': True,
        'no_warnings': True,
        'merge_output_format': 'mp4',
    }
    
    if format_id == 'bestaudio':
        ydl_opts['postprocessors'] = [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }]

    def run_download():
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            return ydl.prepare_filename(info)
            
    try:
        final_filepath = await loop.run_in_executor(None, run_download)
        if format_id == 'bestaudio' and not final_filepath.endswith('.mp3'):
            base, _ = os.path.splitext(final_filepath)
            final_filepath = base + '.mp3'
            
        filename = os.path.basename(final_filepath)
        return filename
    except Exception as e:
        logger.error(f"Download error: {e}")
        asyncio.run_coroutine_threadsafe(
            progress_callback(client_id, {'status': 'error', 'error': str(e)}), loop
        )
        raise
